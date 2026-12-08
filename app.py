"""Piano-tuning visit labels: a label round-trip through SQL and CSV, built with Pixeltable.

A piano technician records a short voice memo at each visit (`Visits.voice_memo`). A computed
column transcribes it locally with Whisper, and two UDFs pull out the condition cues and the
"N cents" figure the technician mentioned. Reviewers label each visit's condition outside
Pixeltable, in a SQL database (SQLite) or a spreadsheet (CSV): the visits are exported there,
labelled, and imported back into a staging table. `roundtrip.py` pairs the staged labels with
the live rows, applies the changed ones with `batch_update()`, logs the batch with the table
versions around it, and diffs or reverts batches.

`Pianos` holds one row per instrument with a photo of its keyboard and the box a reviewer marked
around the problem key; that is the COCO export for a vision labeling tool. The COCO, PyTorch and
FiftyOne exports run on local tables only; on a hosted table they raise a clear error.

    pxt schema update app.py tuning
    python roundtrip.py seed
    python roundtrip.py export sql
"""

from __future__ import annotations

import pixeltable as pxt
import pixeltable.functions as pxtf

from udfs import cents_mentioned, memo_cues

TableModel = pxt.model_base()


class Pianos(TableModel, name='pianos'):
    """One instrument; `marked_box` is the [x, y, w, h] box a reviewer drew around the problem key."""

    piano_id = pxt.Column(type=pxt.String, primary_key=True)
    make: pxt.String
    model: pxt.String
    venue: pxt.String
    keyboard_photo: pxt.Image
    marked_box: pxt.Json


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


class LabelBatches(TableModel, name='label_batches'):
    """One re-imported label batch (SQL or CSV) and the Visits versions around it."""

    batch_id = pxt.Column(type=pxt.String, primary_key=True)
    source: pxt.String
    rows_in: pxt.Int
    rows_changed: pxt.Int
    version_before: pxt.Int
    version_after: pxt.Int
    applied_at: pxt.Timestamp


@pxt.query
def review_queue():
    """Visits that still have no condition label, oldest first."""
    return (
        Visits.where(Visits.condition == None)  # noqa: E711
        .order_by(Visits.visited_on)
        .select(Visits.visit_id, Visits.piano_id, Visits.visited_on, Visits.transcript, Visits.cues)
    )


@pxt.query
def condition_counts():
    """How many visits carry each condition label."""
    return (
        Visits.where(Visits.condition != None)  # noqa: E711
        .group_by(Visits.condition)
        .select(Visits.condition, n=pxtf.count(Visits.visit_id))
        .order_by(Visits.condition)
    )


@pxt.query
def batch_log():
    """Every applied label batch, newest first."""
    return LabelBatches.order_by(LabelBatches.applied_at, asc=False).select(
        LabelBatches.batch_id,
        LabelBatches.source,
        LabelBatches.rows_in,
        LabelBatches.rows_changed,
        LabelBatches.version_before,
        LabelBatches.version_after,
    )
