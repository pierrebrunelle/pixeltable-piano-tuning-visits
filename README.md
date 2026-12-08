<!-- pixeltable-example-app: 20261208-piano-tuning-visits -->
# piano tuning visits labeling round-trip built with Pixeltable

![piano tuning visits labeling round-trip built with Pixeltable](.github/social-preview.png)

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/pierrebrunelle/pixeltable-piano-tuning-visits?quickstart=1)
[![Built with Pixeltable](https://img.shields.io/badge/built%20with-Pixeltable-5b4bff)](https://pixeltable.com)
[![PyPI - pixeltable](https://img.shields.io/pypi/v/pixeltable?label=pixeltable)](https://pypi.org/project/pixeltable/)
[![GitHub stars](https://img.shields.io/github/stars/pixeltable/pixeltable?style=social)](https://github.com/pixeltable/pixeltable)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

A piano technician records a short voice memo at each visit. Pixeltable stores the visits in a table whose computed columns transcribe the memo locally with Whisper (tiny.en) and pull out condition cues ('buzz', 'flat', 'held well') and any 'N cents' figure with two small UDFs. Reviewers label each visit's condition outside Pixeltable, in a SQL database (SQLite) or a spreadsheet (CSV): roundtrip.py exports the visits there with pxt.io.export_sql / export_csv, the reviewer fills in the label columns, and the labelled copy is imported back into a staging table with pxt.io.import_sql / import_csv. The staged rows are joined to the live visits by visit id, only the changed rows go through batch_update, and every batch is logged with the Visits versions before and after it, so `diff` lists the label changes between any two versions and `undo` reverts the last batch. A second table, Pianos, holds a keyboard photo and the box a reviewer marked around the problem key, exported as a COCO dataset for a vision labeling tool. The same app.py and roundtrip.py run against a local database and a Pixeltable Cloud database; the COCO, PyTorch and FiftyOne exports run on local tables only and raise a clear error on a hosted table.

[Pixeltable](https://pixeltable.com) is open-source, Python-native **multimodal AI data infrastructure**: tables, incremental computed columns, UDFs, indexes and serving in one library, running locally or on Pixeltable Cloud.

> ⭐ **Like this example?** Star [pixeltable/pixeltable](https://github.com/pixeltable/pixeltable) on GitHub. It helps other developers find it.

## What this example shows

- **Incremental computed columns** powered by plain Python UDFs (`@pxt.udf`)
- **Multimodal media columns** with configurable media destinations
- **Versioning**: table history, snapshots and revert for an auditable trail
- **Importable UDF module**: UDFs live in `udfs.py`; tables and queries live in `app.py` (Pixeltable resolves UDFs by module path)
- **`pixeltable.toml`** declares a local database and a **Pixeltable Cloud** database, so the same code deploys with `pxt db update`



## What's inside

| File | What it is |
|------|------------|
| `.devcontainer/devcontainer.json` | GitHub Codespaces / Dev Container config: Python 3.12, installs `requirements.txt` |
| `.github/social-preview.png` | Social preview image (1280x640) |
| `CITATION.cff` | Citation metadata (authors, license, release date, keywords) |
| `app.py` | Tables declared as Python classes and `@pxt.query` functions |
| `data/audio/V001.wav` | Sample data |
| `data/audio/V002.wav` | Sample data |
| `data/audio/V003.wav` | Sample data |
| `data/audio/V004.wav` | Sample data |
| `data/labels/csv_batch2.json` | Sample data |
| `data/labels/sql_batch1.json` | Sample data |
| `data/photos/P01.png` | Sample data |
| `data/photos/P02.png` | Sample data |
| `data/photos/P03.png` | Sample data |
| `data/photos/P04.png` | Sample data |
| `data/pianos.csv` | Sample data |
| `data/visits.csv` | Sample data |
| `pixeltable.toml` | Project config: the local database plus a Pixeltable Cloud database (sizing, deploy excludes) |
| `roundtrip.py` | Label round-trip for piano-tuning visits: export -> label in SQL/CSV -> re-import -> diff |
| `udfs.py` | Pixeltable UDFs (`@pxt.udf`) in their own importable module, imported by `app.py` |
| `requirements.txt` / `pyproject.toml` | Dependencies (`pixeltable>=0.7.27`) |

**Tables**

| Table | Stored columns | Computed columns |
|-------|---------|------------------|
| `pianos` | `piano_id`, `make`, `model`, `venue`, `keyboard_photo`, `marked_box` | - |
| `visits` | `visit_id`, `piano_id`, `visited_on`, `technician`, `voice_memo`, `condition`, `corrected_transcript`, `reviewer` | `transcription`, `cues`, `cents` |
| `label_batches` | `batch_id`, `source`, `rows_in`, `rows_changed`, `version_before`, `version_after`, `applied_at` | - |

## Run in your browser (GitHub Codespaces)

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/pierrebrunelle/pixeltable-piano-tuning-visits?quickstart=1)

1. Click **Open in GitHub Codespaces** above (or [this link](https://codespaces.new/pierrebrunelle/pixeltable-piano-tuning-visits?quickstart=1)). The dev container installs Python 3.12 and `pixeltable>=0.7.27` from `requirements.txt`.
2. In the codespace terminal, create the tables, seed them and run the app:

   ```bash
   pxt schema update app.py tuning
   pip install openai-whisper          # local Whisper transcription of the voice memos
   python roundtrip.py seed            # 4 pianos + 5 visits; Whisper transcribes the 4 voice memos on insert
   python roundtrip.py export sql      # visits to label -> output/labels.sqlite (table visit_labels)
   python roundtrip.py label sql sql_batch1   # stand-in for a reviewer labelling the SQLite copy
   python roundtrip.py stage sql sql_batch1   # import_sql -> tuning/staging_sql_batch1
   python roundtrip.py apply sql_batch1       # join staged labels to live rows, batch_update, log the batch
   python roundtrip.py export csv && python roundtrip.py label csv csv_batch2 && python roundtrip.py stage csv csv_batch2 && python roundtrip.py apply csv_batch2
   python roundtrip.py diff 1 4        # label changes between two Visits versions
   python roundtrip.py undo            # revert the last applied batch
   python roundtrip.py coco            # COCO export of the keyboard photos + marked boxes (local only)
   python roundtrip.py report          # condition counts, review queue, batch log -> output/labels.md
   TUNING_NS=pxt://<your-org>:<your-db>/tuning python roundtrip.py seed   # the same loop on Pixeltable Cloud, after: pxt schema update app.py pxt://<your-org>:<your-db>/tuning
   ```


## Quickstart

Requires Python 3.11+ and `pixeltable>=0.7.27`.

```bash
git clone https://github.com/pierrebrunelle/pixeltable-piano-tuning-visits.git
cd pixeltable-piano-tuning-visits
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Create the tables in a local catalog directory named `tuning`
pxt schema update app.py tuning

pip install openai-whisper          # local Whisper transcription of the voice memos
python roundtrip.py seed            # 4 pianos + 5 visits; Whisper transcribes the 4 voice memos on insert
python roundtrip.py export sql      # visits to label -> output/labels.sqlite (table visit_labels)
python roundtrip.py label sql sql_batch1   # stand-in for a reviewer labelling the SQLite copy
python roundtrip.py stage sql sql_batch1   # import_sql -> tuning/staging_sql_batch1
python roundtrip.py apply sql_batch1       # join staged labels to live rows, batch_update, log the batch
python roundtrip.py export csv && python roundtrip.py label csv csv_batch2 && python roundtrip.py stage csv csv_batch2 && python roundtrip.py apply csv_batch2
python roundtrip.py diff 1 4        # label changes between two Visits versions
python roundtrip.py undo            # revert the last applied batch
python roundtrip.py coco            # COCO export of the keyboard photos + marked boxes (local only)
python roundtrip.py report          # condition counts, review queue, batch log -> output/labels.md
TUNING_NS=pxt://<your-org>:<your-db>/tuning python roundtrip.py seed   # the same loop on Pixeltable Cloud, after: pxt schema update app.py pxt://<your-org>:<your-db>/tuning
```

## Deploy to Pixeltable Cloud

The same `app.py` runs on [Pixeltable Cloud](https://pixeltable.com). Sign in (or get a free trial database with `pxt new`), point the second database entry in `pixeltable.toml` at your own database, then deploy:

```bash
pxt login                       # or: export PIXELTABLE_API_KEY=<your-api-key>
# edit pixeltable.toml: name = 'pxt://<your-org>:<your-db>'
pxt db update pxt://<your-org>:<your-db>                 # build the image and upload the project
pxt schema update app.py pxt://<your-org>:<your-db>       # create the tables at the database root (no per-app folder)
```

Keep keys in environment variables or `pxt secret set`, never in code.

## Code walkthrough

**1. Business logic is plain Python, in `udfs.py`.** A `@pxt.udf` function can be used as a column expression. Pixeltable records UDFs by module path (`udfs.memo_cues`), so they live in their own importable module rather than inline in the app: the daemon, serving workers and Pixeltable Cloud import it again by that path.

```python
# udfs.py
@pxt.udf
def memo_cues(transcript: str | None) -> list[str]:
    """Condition cues found in a transcript, as `group:word` strings (empty when there is no memo)."""
    if not transcript:
        return []
    text = transcript.lower()
    found = []
    for group, words in CUES.items():
        for w in words:
            if re.search(rf'\b{re.escape(w)}\b', text):
                found.append(f'{group}:{w}')
    return found
```

**2. Tables are Python classes (`app.py`).** Annotated attributes are stored columns; attributes assigned an expression are **computed columns** (`transcription`, `cues`, `cents`), evaluated incrementally on every insert or update and recomputed when their inputs change.

```python
# app.py
class Visits(TableModel, name='visits'):
    """One tuning visit; `condition`, `corrected_transcript` and `reviewer` come back from labeling."""

    visit_id = pxt.Column(type=pxt.String, primary_key=True)
    piano_id: pxt.String
    visited_on: pxt.Date
    technician: pxt.String
    voice_memo: pxt.Audio | None

    transcription = pxtf.whisper.transcribe(voice_memo, model='tiny.en')
    transcript = transcription.text
    cues = memo_cues(transcript)
    cents = cents_mentioned(transcript)

    condition: pxt.String | None
    corrected_transcript: pxt.String | None
    reviewer: pxt.String | None
```

**3. Queries are functions (`app.py`).** `@pxt.query` wraps a Pixeltable query so it can be called from Python or exposed as a route:

```python
# app.py
@pxt.query
def review_queue():
    """Visits that still have no condition label, oldest first."""
    return (
        Visits.where(Visits.condition == None)  # noqa: E711
        .order_by(Visits.visited_on)
        .select(Visits.visit_id, Visits.piano_id, Visits.visited_on, Visits.transcript, Visits.cues)
    )
```

## Learn more

- 🌐 Website: https://pixeltable.com
- 📚 Docs: https://docs.pixeltable.com
- 💻 Source: https://github.com/pixeltable/pixeltable (⭐ star it if Pixeltable is useful to you)
- 📦 PyPI: https://pypi.org/project/pixeltable/
- 🧩 More example apps: https://pierrebrunelle.github.io/awesome-pixeltable-apps/

**[More Pixeltable example apps →](https://pierrebrunelle.github.io/awesome-pixeltable-apps/)**

---

<sub>Built as part of a daily series of Pixeltable example apps · Pixeltable 0.7.27 · Python, incremental computed columns · Licensed under Apache-2.0.</sub>
