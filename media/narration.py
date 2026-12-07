"""Narration cleanup helpers shared by every video render mode."""
from __future__ import annotations

import re

# Older prompts and hand-edited scripts sometimes contain spoken section labels.
# Strip repeated labels only at the very start; never remove a label from the story body.
_SECTION_LABEL_PREFIX = re.compile(
    r"^(?:(?:fact|chapter|section)\s*(?:number\s*)?#?\s*\d{1,3}\s*[:.)\-–—]?\s*)+",
    re.IGNORECASE,
)


def clean_spoken_narration(text: str) -> str:
    """Return narration without leading Fact/Chapter/Section numbering."""
    narration = (text or "").strip()
    previous = None
    while narration and narration != previous:
        previous = narration
        narration = _SECTION_LABEL_PREFIX.sub("", narration, count=1).lstrip()
    return narration
