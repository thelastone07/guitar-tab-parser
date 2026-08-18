"""Chord-name and section-label extraction from the label text positioned
above each tab-staff system (plan 4.2a steps 7-8).

Chord names, section labels, and measure numbers all sit in the same text
band above a system -- position alone doesn't disambiguate them from each
other or from the song title/credits block (page 0 only). A chord-name
grammar and font weight (section labels are bold, matching the tempo/title
font; chord names are regular) are both needed, plus a bounded lookback
window calibrated from the real fixture's system spacing.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass

# Root note, optional accidental, optional quality (m/min/maj/dim/aug/sus),
# optional extension digits, optional slash bass note. Deliberately
# permissive -- covers Csus2, D, G/B, Em, Cmaj9/B, Ddim7, F#m, etc. from
# real fixture text, at the cost of also accepting a few invalid-looking
# symbols no real chord chart would contain.
CHORD_NAME_PATTERN = re.compile(r"^[A-G][#b]?(?:m|min|maj|dim|aug|sus)?[0-9]*(?:/[A-G][#b]?)?$")

BOLD_FONT_HINT = "Bold"

# How far above a system's staff_top to look for chord-name/section-label
# text. Calibrated from real system spacing in the fixture (systems start
# ~250-290pt apart), so this reliably captures the label band immediately
# preceding a system without reaching past the system before it -- or, for
# the very first system in the document, the title/credits block (over
# 280pt further up on the real fixture).
LABEL_LOOKBACK_PX = 260.0


def looks_like_chord_name(text: str) -> bool:
    return bool(CHORD_NAME_PATTERN.match(text))


def _is_section_label_word(word: dict) -> bool:
    text = word["text"]
    return (
        BOLD_FONT_HINT in word.get("fontname", "")
        and len(text) > 1
        and not text.replace(".", "").isdigit()
    )


@dataclass(frozen=True)
class LabelReading:
    top: float
    x0: float
    text: str


def extract_labels_above_system(
    words: list[dict], staff_top: float
) -> tuple[list[LabelReading], list[LabelReading]]:
    """(chord_readings, section_readings) found in the label band
    immediately above one system."""
    band_words = [w for w in words if staff_top - LABEL_LOOKBACK_PX <= w["top"] < staff_top]

    chords = [
        LabelReading(top=w["top"], x0=w["x0"], text=w["text"])
        for w in band_words
        if looks_like_chord_name(w["text"])
    ]

    section_words = [w for w in band_words if _is_section_label_word(w)]
    by_row: dict[float, list[dict]] = defaultdict(list)
    for w in section_words:
        by_row[round(w["top"], 1)].append(w)
    sections = [
        LabelReading(
            top=top,
            x0=min(w["x0"] for w in row),
            text=" ".join(w["text"] for w in sorted(row, key=lambda w: w["x0"])),
        )
        for top, row in by_row.items()
    ]

    return chords, sections
