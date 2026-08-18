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

from statistics import mean, median
from typing import Callable, TypeVar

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
