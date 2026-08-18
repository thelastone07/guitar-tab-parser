"""Coordinate-based reconstruction of a Guitar-Pro-style vector PDF export
(plan section 4.2a).

Two things confirmed by direct inspection of the real sample fixture, which
the original plan got wrong:

- Tab-staff lines are drawn as many short segments interrupted at each fret
  digit, not one continuous line per string (see detection.py).
- Measure barlines are thin filled rectangles (pdfplumber `page.rects`),
  not vertical `page.lines` entries.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass
from statistics import mean, median
from typing import Callable, TypeVar

from guitar_tabs.schema import Measure, NoteEvent, Technique

# A barline rect's top/bottom must match the staff's line span within this
# many points to count as a barline for that staff (excludes taller rects,
# like a system-start bracket spanning both the notation and tab staves).
BARLINE_HEIGHT_MATCH_TOLERANCE = 2.0
# A barline is a thin vertical rect; wider rects are shaded regions, not bars.
MAX_BARLINE_WIDTH = 5.0

# Notes within this fraction of the median inter-note gap in a system are
# considered simultaneous (one chord), per the adaptive-tolerance decision
# from the eng review -- a fixed pixel constant breaks across passages of
# different note density.
CHORD_TOLERANCE_FRACTION_OF_MEDIAN_GAP = 0.3

# Adjacent digit characters closer together than this (in points) are part
# of the same multi-digit fret number (e.g. "12"), not two separate notes.
# Calibrated from real measure-number digits in the fixture, which are 4.81pt
# apart when part of the same number; comfortably below any real gap between
# distinct notes/chords.
DIGIT_MERGE_MAX_GAP = 8.0

NOTE_CHARACTERS = frozenset("0123456789X")

# How far past the '=' character's right edge a digit may start and still
# count as part of the same tempo marking (there's a space glyph in
# between in the real fixture, so this is looser than DIGIT_MERGE_MAX_GAP).
TEMPO_DIGIT_LOOKAHEAD = 20.0

TAB_STAFF_LINE_COUNT = 6
# How much the gaps between 6 candidate staff lines may vary and still count
# as one evenly-spaced run, as a fraction of the mean gap.
MAX_GAP_RELATIVE_VARIANCE = 0.15

T = TypeVar("T")


def assign_string_index(char_top: float, staff_line_tops: tuple[float, ...]) -> int:
    """Return the 1-based string index (1 = top line) whose line is nearest
    to a character's top y-coordinate. Works without knowing the exact
    baseline offset between a character and its line, as long as that offset
    is less than half the gap between adjacent strings."""
    distances = [abs(char_top - line_top) for line_top in staff_line_tops]
    nearest = distances.index(min(distances))
    return nearest + 1


def find_measure_boundaries(
    rects: list[dict], staff_top: float, staff_bottom: float
) -> list[float]:
    """Return the x0 of every barline rect for the given staff, sorted
    left-to-right. A barline is a thin rect whose vertical span matches the
    staff's own line span (top-of-first-line to bottom-of-last-line)."""
    boundaries = [
        rect["x0"]
        for rect in rects
        if rect["width"] <= MAX_BARLINE_WIDTH
        and abs(rect["top"] - staff_top) <= BARLINE_HEIGHT_MATCH_TOLERANCE
        and abs(rect["bottom"] - staff_bottom) <= BARLINE_HEIGHT_MATCH_TOLERANCE
    ]
    return sorted(boundaries)


def compute_adaptive_chord_tolerance(x_positions: list[float]) -> float:
    """Derive the chord-clustering tolerance from local note density: a
    fraction of the median gap between distinct x-positions in this system."""
    distinct_xs = sorted(set(x_positions))
    if len(distinct_xs) < 2:
        return 0.0
    gaps = [b - a for a, b in zip(distinct_xs, distinct_xs[1:])]
    return median(gaps) * CHORD_TOLERANCE_FRACTION_OF_MEDIAN_GAP


def find_tab_staff_systems(staff_line_tops: tuple[float, ...]) -> list[tuple[float, ...]]:
    """Locate every 6-string tab staff on a page from its candidate staff
    line y-positions (see detection.extract_page_signals).

    Two things a naive "find 6 evenly-spaced lines" scan gets wrong on the
    real fixture:

    - A run of 7-8 consistently-gapped lines (e.g. a notation staff plus
      unrelated nearby lines) contains spurious 6-element sub-windows. Only
      an ISOLATED run of exactly 6 -- one that doesn't extend to a 7th line
      in either direction at the same gap -- is accepted.
    - Some pages also have an unrelated, genuinely isolated 6-line group
      (observed: a notation-staff-adjacent group with a much narrower gap
      than any real tab staff). Guitar Pro spaces tab-staff lines wider than
      any other 6-line grouping it draws, so when multiple isolated 6-runs
      exist, only the ones near the widest gap found are kept.
    """
    ys = sorted(set(staff_line_tops))
    n = len(ys)

    isolated_runs: list[tuple[tuple[float, ...], float]] = []
    i = 0
    while i <= n - TAB_STAFF_LINE_COUNT:
        window = tuple(ys[i : i + TAB_STAFF_LINE_COUNT])
        gaps = [b - a for a, b in zip(window, window[1:])]
        if min(gaps) <= 0:
            i += 1
            continue
        avg_gap = mean(gaps)
        spread = (max(gaps) - min(gaps)) / avg_gap
        if spread > MAX_GAP_RELATIVE_VARIANCE:
            i += 1
            continue

        extends_before = i > 0 and abs((window[0] - ys[i - 1]) - avg_gap) <= (
            MAX_GAP_RELATIVE_VARIANCE * avg_gap
        )
        extends_after = (i + TAB_STAFF_LINE_COUNT) < n and abs(
            (ys[i + TAB_STAFF_LINE_COUNT] - window[-1]) - avg_gap
        ) <= (MAX_GAP_RELATIVE_VARIANCE * avg_gap)
        if extends_before or extends_after:
            i += 1
            continue

        isolated_runs.append((window, avg_gap))
        i += TAB_STAFF_LINE_COUNT

    if not isolated_runs:
        return []

    widest_gap = max(gap for _, gap in isolated_runs)
    tab_systems = [
        window
        for window, gap in isolated_runs
        if gap >= widest_gap * (1 - MAX_GAP_RELATIVE_VARIANCE)
    ]
    return sorted(tab_systems)


def cluster_by_x_proximity(
    items: list[T], x_of: Callable[[T], float], tolerance: float
) -> list[list[T]]:
    """Group items whose x-positions are within `tolerance` of their
    neighbor into simultaneous (chord) clusters, walking left to right."""
    ordered = sorted(items, key=x_of)
    clusters: list[list[T]] = []
    current: list[T] = []
    for item in ordered:
        if current and x_of(item) - x_of(current[-1]) > tolerance:
            clusters.append(current)
            current = []
        current.append(item)
    if current:
        clusters.append(current)
    return clusters


def merge_digit_tokens(chars: list[dict]) -> list[tuple[float, str]]:
    """Merge adjacent digit characters into multi-digit fret-number tokens
    (e.g. '1' + '0' four points apart is fret 10, not frets 1 and 0). 'X'
    (muted string) is always its own token -- it never merges with a digit.
    Returns (x0_of_token, token_text) pairs sorted left to right."""
    ordered = sorted(chars, key=lambda c: c["x0"])
    tokens: list[tuple[float, str]] = []
    current_x: float | None = None
    current_text = ""
    prev_x1: float | None = None

    for c in ordered:
        if c["text"] == "X":
            if current_text:
                tokens.append((current_x, current_text))
                current_text = ""
            tokens.append((c["x0"], "X"))
            prev_x1 = c["x1"]
            continue

        adjacent_to_previous = (
            current_text and prev_x1 is not None and (c["x0"] - prev_x1) <= DIGIT_MERGE_MAX_GAP
        )
        if adjacent_to_previous:
            current_text += c["text"]
        else:
            if current_text:
                tokens.append((current_x, current_text))
            current_text = c["text"]
            current_x = c["x0"]
        prev_x1 = c["x1"]

    if current_text:
        tokens.append((current_x, current_text))
    return tokens


def extract_note_events_for_system(
    chars: list[dict], staff_line_tops: tuple[float, ...]
) -> tuple[NoteEvent, ...]:
    """Build NoteEvents for one tab-staff system from its nearby characters.

    Technique markers (hammer-on, pull-off, slide, bend) are drawn as vector
    curves in this export format, not as text characters -- and a deeper
    investigation (inspecting actual curve path data, not just bounding
    boxes) found this isn't a reliably classifiable signal: most curves
    near notes turned out to be decorative glyphs (the "TAB" clef symbol,
    drawn as filled letter-shaped paths; a repeating ornamental bracket at
    the start of each system), and the sparse handful of wider, arc-like
    candidates (~8 of ~30 systems, 1-2 each) turned out to be perfectly
    straight lines on inspection, not the curved slur shapes a hammer-on/
    pull-off arc would have. Building a classifier on this signal risks
    fabricating technique labels, which is worse than omitting them.
    Every note's techniques set is empty except DEAD_NOTE for muted ('X')
    notes, which IS a plain text character.
    """
    note_chars = [c for c in chars if c["text"] in NOTE_CHARACTERS]

    by_string: dict[int, list[dict]] = {}
    for c in note_chars:
        string_index = assign_string_index(c["top"], staff_line_tops)
        by_string.setdefault(string_index, []).append(c)

    notes: list[NoteEvent] = []
    for string_index, string_chars in by_string.items():
        for x, text in merge_digit_tokens(string_chars):
            is_muted = text == "X"
            notes.append(
                NoteEvent(
                    string=string_index,
                    fret=None if is_muted else int(text),
                    techniques=frozenset({Technique.DEAD_NOTE}) if is_muted else frozenset(),
                    tied_to_previous=False,
                    duration=None,
                    source_x=x,
                )
            )

    return tuple(sorted(notes, key=lambda n: n.source_x))


@dataclass(frozen=True)
class TempoReading:
    x0: float
    top: float
    bpm: float


def find_tempo_markings(chars: list[dict]) -> list[TempoReading]:
    """Find every tempo marking on a page.

    The tempo mark's note-symbol glyph (confirmed by inspection: rendered
    from the GPBravura font) is not extractable as plain text, but the
    "= 130" that follows it is: an '=' character followed by adjacent digit
    characters on the same line. Mapping a reading's position to a measure
    index is left to the caller, once system/measure layout is known.
    """
    equals_chars = [c for c in chars if c["text"] == "="]

    readings = []
    for eq in equals_chars:
        nearby_digits = [
            c
            for c in chars
            if abs(c["top"] - eq["top"]) < 1.0
            and c["text"].isdigit()
            and 0 < (c["x0"] - eq["x1"]) <= TEMPO_DIGIT_LOOKAHEAD
        ]
        if not nearby_digits:
            continue
        first_token_x, first_token_text = min(merge_digit_tokens(nearby_digits), key=lambda t: t[0])
        readings.append(TempoReading(x0=eq["x0"], top=eq["top"], bpm=float(first_token_text)))
    return readings


def collapse_close_boundaries(boundaries: list[float], min_gap: float) -> list[float]:
    """Merge barlines closer together than `min_gap` into one boundary,
    keeping the later of each close pair. A double barline (e.g. a repeat
    mark) is visually one boundary, not two separate measure ends -- without
    this, the tiny gap between them becomes a spurious near-empty measure."""
    ordered = sorted(boundaries)
    collapsed: list[float] = []
    for x in ordered:
        if collapsed and (x - collapsed[-1]) < min_gap:
            collapsed[-1] = x
        else:
            collapsed.append(x)
    return collapsed


def group_notes_into_measures(
    notes: list[NoteEvent], barline_xs: list[float]
) -> tuple[Measure, ...]:
    """Split notes into measures using barline x-positions. Barline k is the
    right-hand edge of measure k; a note at x falls into whichever measure
    that puts it, found by bisecting the sorted barline list. len(barline_xs)
    barlines produce len(barline_xs) + 1 measures (before the first barline
    through after the last)."""
    boundaries = sorted(barline_xs)
    buckets: list[list[NoteEvent]] = [[] for _ in range(len(boundaries) + 1)]
    for note in notes:
        measure_index = bisect.bisect_left(boundaries, note.source_x)
        buckets[measure_index].append(note)
    return tuple(Measure(index=i, notes=tuple(bucket)) for i, bucket in enumerate(buckets))
