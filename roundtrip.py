"""Label round-trip for piano-tuning visits: export -> label in SQL/CSV -> re-import -> diff.

    python roundtrip.py seed                          # pianos + visits from data/*.csv (Whisper transcribes the memos)
    python roundtrip.py export sql|csv                # visits to label -> output/labels.sqlite | output/export-csv/visits.csv
    python roundtrip.py label sql|csv BATCH           # stand-in for a reviewer labelling the export (data/labels/BATCH.json)
    python roundtrip.py stage sql|csv BATCH           # import the labelled export into tuning/staging_BATCH
    python roundtrip.py apply BATCH                   # pair staged labels with live rows, batch_update, log the batch
    python roundtrip.py diff V1 V2                    # label changes between two Visits versions
    python roundtrip.py undo                          # revert the last applied batch
    python roundtrip.py coco                          # COCO export of the keyboard photos + marked boxes (local only)
    python roundtrip.py report                        # review queue, condition counts, batch log

Set TUNING_NS to run the same loop elsewhere, e.g. TUNING_NS=pxt://<your-org>:<your-db>/tuning for Pixeltable Cloud.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

import sqlalchemy as sa

import pixeltable as pxt

import app

ROOT = Path(__file__).parent
DATA = ROOT / 'data'
OUT = ROOT / 'output'
NS = os.environ.get('TUNING_NS', 'tuning')
SQLITE = OUT / 'labels.sqlite'
SQLITE_URL = f'sqlite:///{SQLITE}'

# What a reviewer may change on a visit; the export carries the transcript and cues as context.
LABEL_COLS = ['corrected_transcript', 'condition', 'reviewer']
CONTEXT_COLS = ['piano_id', 'visited_on', 'technician', 'transcript', 'cues']
EXPORT_COLS = ['visit_id', *CONTEXT_COLS, *LABEL_COLS]
STAGE_TYPES = {
    'visit_id': pxt.String,
    'corrected_transcript': pxt.String | None,
    'condition': pxt.String | None,
    'reviewer': pxt.String | None,
}

app.TableModel.bind_all(NS)
P, V, B = app.Pianos, app.Visits, app.LabelBatches


def version() -> int:
    return V.get_versions(n=1)[0]['version']


def read_csv(path: Path) -> list[dict]:
    with open(path, newline='') as f:
        return list(csv.DictReader(f))


def cmd_seed() -> None:
    pianos = [
        {**r, 'keyboard_photo': str(ROOT / r['keyboard_photo']), 'marked_box': json.loads(r['marked_box'])}
        for r in read_csv(DATA / 'pianos.csv')
    ]
    visits = [{**r, 'visited_on': dt.date.fromisoformat(r['visited_on']), 'voice_memo': str(ROOT / r['voice_memo']) if r['voice_memo'] else None}
              for r in read_csv(DATA / 'visits.csv')]
    s1 = P.insert(pianos, if_exists='ignore')
    try:
        s2 = V.insert(visits, if_exists='ignore')
    except pxt.Error as e:
        if 'whisper' not in str(e):
            raise
        # The hosted image has no openai-whisper: keep the rows, leave the transcript cells failed (pxt errors).
        print(f'seed: Whisper is not installed where the tables live ({str(e).splitlines()[1].strip()}); '
              'inserting with on_error=\'ignore\'')
        s2 = V.insert(visits, if_exists='ignore', on_error='ignore')
    print(f'seed: pianos {s1.row_count_stats.inserted_rows} inserted / {s1.row_count_stats.skipped_rows} skipped; '
          f'visits {s2.row_count_stats.inserted_rows} inserted / {s2.row_count_stats.skipped_rows} skipped')


def export_query():
    return V.order_by(V.visit_id).select(
        V.visit_id, V.piano_id, V.visited_on, V.technician, V.transcript, V.cues,
        V.corrected_transcript, V.condition, V.reviewer,
    )


def cmd_export(fmt: str) -> None:
    OUT.mkdir(exist_ok=True)
    if fmt == 'sql':
        pxt.io.export_sql(export_query(), 'visit_labels', db_connect_str=SQLITE_URL, if_exists='replace')
        con = sqlite3.connect(SQLITE)
        cols = [c[1] for c in con.execute('pragma table_info(visit_labels)')]
        n = con.execute('select count(*) from visit_labels').fetchone()[0]
        con.close()
        print(f'export sql: {SQLITE.name}/visit_labels {n} rows, columns {cols}')
    elif fmt == 'csv':
        dest = OUT / 'export-csv' / 'visits.csv'
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            dest.unlink()
        pxt.io.export_csv(export_query(), dest)
        rows = read_csv(dest)
        print(f'export csv: {dest.relative_to(ROOT)} {len(rows)} rows, columns {list(rows[0])}')
    else:
        sys.exit(f'unknown format {fmt}')


def cmd_label(fmt: str, batch: str) -> None:
    """Stand-in for a reviewer: apply the label edits in data/labels/BATCH.json to the exported copy."""
    edits = json.loads((DATA / 'labels' / f'{batch}.json').read_text())
    if fmt == 'sql':
        con = sqlite3.connect(SQLITE)
        for e in edits:
            sets = ', '.join(f'{c} = ?' for c in LABEL_COLS)
            con.execute(f'update visit_labels set {sets} where visit_id = ?', [e.get(c) for c in LABEL_COLS] + [e['visit_id']])
        con.commit()
        con.close()
        print(f'label sql: {len(edits)} visits labelled in {SQLITE.name}')
    elif fmt == 'csv':
        path = OUT / 'export-csv' / 'visits.csv'
        rows = read_csv(path)
        by_id = {e['visit_id']: e for e in edits}
        for r in rows:
            if r['visit_id'] in by_id:
                for c in LABEL_COLS:
                    r[c] = by_id[r['visit_id']].get(c) or ''
        with open(path, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f'label csv: {len(edits)} visits labelled in {path.relative_to(ROOT)}')
    else:
        sys.exit(f'unknown format {fmt}')


def cmd_stage(fmt: str, batch: str) -> None:
    name = f'{NS}/staging_{batch}'
    pxt.drop_table(name, if_not_exists='ignore')
    if fmt == 'sql':
        engine = sa.create_engine(SQLITE_URL)
        src = sa.Table('visit_labels', sa.MetaData(), autoload_with=engine)
        staged = pxt.io.import_sql(
            sa.select(*[src.c[c] for c in ['visit_id', *LABEL_COLS]]), engine, name,
            schema_overrides={k: STAGE_TYPES[k] for k in ['visit_id', *LABEL_COLS]}, primary_key='visit_id',
        )
    elif fmt == 'csv':
        staged = pxt.io.import_csv(
            name, str(OUT / 'export-csv' / 'visits.csv'), schema_overrides=STAGE_TYPES, primary_key='visit_id',
        )
    else:
        sys.exit(f'unknown format {fmt}')
    print(f'stage {fmt}: {staged._path()} {staged.count()} rows; columns {list(staged.columns())}')


def cmd_apply(batch: str) -> None:
    if B.where(B.batch_id == batch).count() > 0:
        print(f'apply: batch {batch} already applied')
        return
    staged = pxt.get_table(f'{NS}/staging_{batch}')
    pairs = (
        staged.join(V, on=staged.visit_id == V.visit_id)
        .order_by(staged.visit_id)
        .select(staged.visit_id, *[getattr(staged, c) for c in LABEL_COLS],
                **{f'live_{c}': getattr(V, c) for c in LABEL_COLS})
        .collect()
    )
    changes = []
    for r in pairs:
        if any(r[c] != r[f'live_{c}'] for c in LABEL_COLS):
            changes.append({'visit_id': r['visit_id'], **{c: r[c] for c in LABEL_COLS}})
    before = version()
    if changes:
        V.batch_update(changes)
    after = version()
    staged_cols = set(staged.columns())
    source = 'csv' if 'transcript' in staged_cols else 'sql'  # the CSV staging keeps every exported column
    B.insert(batch_id=batch, source=source,
             rows_in=len(pairs), rows_changed=len(changes), version_before=before, version_after=after,
             applied_at=dt.datetime.now(dt.timezone.utc))
    print(f'apply: {batch}: {len(pairs)} rows in, {len(changes)} changed, Visits v{before} -> v{after}')
    for c in changes:
        print('   ', c)


def rows_at(v: int) -> dict[str, dict]:
    t = pxt.get_table(f'{NS}/visits:{v}')
    return {r['visit_id']: r for r in t.select(t.visit_id, *[getattr(t, c) for c in LABEL_COLS]).collect()}


def cmd_diff(va: int, vb: int) -> None:
    a, b = rows_at(va), rows_at(vb)
    n = 0
    for vid in sorted(set(a) | set(b)):
        ra, rb = a.get(vid), b.get(vid)
        if ra is None or rb is None:
            print(f'{vid}: {"added" if ra is None else "removed"}')
            n += 1
            continue
        for c in LABEL_COLS:
            if ra[c] != rb[c]:
                print(f'{vid}: {c}: {ra[c]!r} -> {rb[c]!r}')
                n += 1
    print(f'diff v{va} -> v{vb}: {n} changes')


def cmd_undo() -> None:
    last = B.order_by(B.applied_at, asc=False).limit(1).collect()
    if len(last) == 0:
        print('undo: nothing applied')
        return
    row = last[0]
    if version() != row['version_after'] or row['version_after'] == row['version_before']:
        sys.exit(f"undo: Visits is at v{version()}, batch {row['batch_id']} ended at v{row['version_after']}")
    pxt.get_table(f'{NS}/visits').revert()
    B.delete(where=B.batch_id == row['batch_id'])
    print(f"undo: reverted batch {row['batch_id']}; Visits back to v{version()}")


def cmd_coco() -> None:
    coco = P.order_by(P.piano_id).select({'image': P.keyboard_photo, 'annotations': [{'bbox': P.marked_box, 'category': P.make}]})
    path = coco.to_coco_dataset()
    dest = OUT / 'coco'
    shutil.copytree(path.parent, dest, dirs_exist_ok=True)
    d = json.loads((dest / 'data.json').read_text())
    print(f"coco: {len(d['images'])} images, {len(d['annotations'])} boxes, categories {[c['name'] for c in d['categories']]}")


def cmd_report() -> None:
    queue = pxt.eval_udf(app.review_queue)
    counts = pxt.eval_udf(app.condition_counts)
    log = pxt.eval_udf(app.batch_log)
    lines = ['# Piano-tuning visit labels', '', '## Condition counts', '']
    lines += [f"- {r['condition']}: {r['n']}" for r in counts]
    lines += ['', f'## Review queue ({len(queue)} visits)', '']
    lines += [f"- {r['visit_id']} {r['piano_id']} {r['visited_on']}: {(r['transcript'] or '(no memo)').strip()} cues={r['cues']}" for r in queue]
    lines += ['', '## Batches', '']
    lines += [f"- {r['batch_id']} ({r['source']}): {r['rows_in']} in, {r['rows_changed']} changed, v{r['version_before']} -> v{r['version_after']}" for r in log]
    OUT.mkdir(exist_ok=True)
    (OUT / 'labels.md').write_text('\n'.join(lines) + '\n')
    print('\n'.join(lines))


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd')
    ap.add_argument('args', nargs='*')
    a = ap.parse_args(argv)
    if a.cmd == 'seed':
        cmd_seed()
    elif a.cmd == 'export':
        cmd_export(a.args[0])
    elif a.cmd == 'label':
        cmd_label(a.args[0], a.args[1])
    elif a.cmd == 'stage':
        cmd_stage(a.args[0], a.args[1])
    elif a.cmd == 'apply':
        cmd_apply(a.args[0])
    elif a.cmd == 'diff':
        cmd_diff(int(a.args[0]), int(a.args[1]))
    elif a.cmd == 'undo':
        cmd_undo()
    elif a.cmd == 'coco':
        cmd_coco()
    elif a.cmd == 'report':
        cmd_report()
    else:
        ap.print_help()


if __name__ == '__main__':
    main(sys.argv[1:])
