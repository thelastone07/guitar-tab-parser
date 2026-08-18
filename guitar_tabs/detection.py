"""Per-page PDF source-type classification (plan section 4.1).

Font-name detection (e.g. GPBravura) is unreliable on its own: inspecting the
real sample fixture shows the notation font is only embedded on pages that
contain special glyphs (like the tempo mark), not on every tab page. The
vector-drawn 6-line tab staff, by contrast, is present on every tab page
regardless of which glyphs happen to appear on it, so it is the primary
signal; font names are informational only.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from enum import Enum, auto
from statistics import mean
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import pdfplumber.page


class SourceType(Enum):
    GUITAR_PRO_PDF = auto()
    ASCII_TEXT = auto()
    SCANNED_IMAGE = auto()
    UNRECOGNIZED = auto()


@dataclass
class PageSignals:
    text: str
    font_names: frozenset[str]
    # 'top' (y-position) of every long horizontal vector line on the page.
    horizontal_line_tops: tuple[float, ...]
    has_chars: bool


TAB_STAFF_LINE_COUNT = 6
# How much the gaps between the 6 staff lines may vary and still count as one
# evenly-spaced cluster, as a fraction of the mean gap.
MAX_GAP_RELATIVE_VARIANCE = 0.15
# Staff lines are often drawn as many short segments interrupted at each
# fret-number digit, rather than one continuous line -- so segments are
# grouped by y-position first, and it's the *merged* span of each group that
# must cover at least this fraction of the page width to count as a staff
# line, not any single segment's own width.
MIN_STAFF_SPAN_FRACTION_OF_PAGE = 0.3


def classify_source_type(signals: PageSignals) -> SourceType:
    if _has_tab_staff_cluster(signals.horizontal_line_tops):
        return SourceType.GUITAR_PRO_PDF
    if not signals.has_chars:
        return SourceType.SCANNED_IMAGE
    if _looks_like_ascii_tab(signals.text):
        return SourceType.ASCII_TEXT
    return SourceType.UNRECOGNIZED


def _has_tab_staff_cluster(line_tops: tuple[float, ...]) -> bool:
    ys = sorted(set(line_tops))
    for i in range(len(ys) - TAB_STAFF_LINE_COUNT + 1):
        window = ys[i : i + TAB_STAFF_LINE_COUNT]
        gaps = [b - a for a, b in zip(window, window[1:])]
        if min(gaps) <= 0:
            continue
        spread = (max(gaps) - min(gaps)) / mean(gaps)
        if spread <= MAX_GAP_RELATIVE_VARIANCE:
            return True
    return False


def _looks_like_ascii_tab(text: str) -> bool:
    tab_like_lines = [line for line in text.splitlines() if "-" in line and "|" in line]
    return len(tab_like_lines) >= TAB_STAFF_LINE_COUNT


def extract_page_signals(page: "pdfplumber.page.Page") -> PageSignals:
    horizontal = [line for line in page.lines if abs(line["top"] - line["bottom"]) < 0.01]

    by_top: dict[float, list] = defaultdict(list)
    for line in horizontal:
        by_top[round(line["top"], 1)].append(line)

    min_span = MIN_STAFF_SPAN_FRACTION_OF_PAGE * page.width
    staff_line_tops = tuple(
        top
        for top, segments in by_top.items()
        if (max(s["x1"] for s in segments) - min(s["x0"] for s in segments)) > min_span
    )

    return PageSignals(
        text=page.extract_text() or "",
        font_names=frozenset(c["fontname"] for c in page.chars),
        horizontal_line_tops=staff_line_tops,
        has_chars=bool(page.chars),
    )
