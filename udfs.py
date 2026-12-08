"""UDFs for the piano-tuning label round-trip (pure Python, no table imports)."""

from __future__ import annotations

import re

import pixeltable as pxt

# Words a reviewer looks for in a technician's voice memo, grouped by the condition they suggest.
CUES = {
    'repair': ['buzz', 'damaged', 'loose', 'drift', 'drifts', 'broken', 'crack'],
    'adjust': ['flat', 'sharp', 'heavy', 'stiff', 'uneven'],
    'stable': ['held well', 'clean', 'fine', 'good'],
}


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


@pxt.udf
def cents_mentioned(transcript: str | None) -> int | None:
    """The first 'N cents' figure in a transcript, if the technician said one."""
    if not transcript:
        return None
    m = re.search(r'(\d+)\s*cents?\b', transcript.lower())
    return int(m.group(1)) if m else None
