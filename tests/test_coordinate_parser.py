import pdfplumber

from guitar_tabs.coordinate_parser import (
    assign_string_index,
    cluster_by_x_proximity,
    compute_adaptive_chord_tolerance,
    find_measure_boundaries,
    find_tab_staff_systems,
)
from guitar_tabs.detection import extract_page_signals

FIXTURE_PATH = "tests/fixtures/hikaru_nara_easy.pdf"

# The 6-line tab staff for the first system on page 0 (confirmed by direct
# inspection of the real fixture), ordered top-to-bottom = string 1 (high e)
# to string 6 (low E).
PAGE0_SYSTEM1_STAFF_TOPS = (412.1, 422.4, 432.6, 442.8, 453.0, 463.2)


def test_assign_string_index_picks_nearest_line_even_with_no_offset_known():
    # Character 'top' sits ~5pt above its string line (font ascent), and the
    # inter-line gap is ~10.2pt, so nearest-line assignment resolves correctly
    # without the caller needing to know that offset.
    assert assign_string_index(407.19, PAGE0_SYSTEM1_STAFF_TOPS) == 1
    assert assign_string_index(417.41, PAGE0_SYSTEM1_STAFF_TOPS) == 2
    assert assign_string_index(427.62, PAGE0_SYSTEM1_STAFF_TOPS) == 3
    assert assign_string_index(437.84, PAGE0_SYSTEM1_STAFF_TOPS) == 4
    assert assign_string_index(448.06, PAGE0_SYSTEM1_STAFF_TOPS) == 5
    assert assign_string_index(458.28, PAGE0_SYSTEM1_STAFF_TOPS) == 6


def test_find_measure_boundaries_locates_real_barlines_on_page0_system1():
    # Confirmed by direct inspection: barlines are thin filled rects whose
    # top/bottom match the tab staff's line span, not page.lines entries.
    staff_top = PAGE0_SYSTEM1_STAFF_TOPS[0]
    staff_bottom = PAGE0_SYSTEM1_STAFF_TOPS[-1]

    with pdfplumber.open(FIXTURE_PATH) as pdf:
        boundaries = find_measure_boundaries(pdf.pages[0].rects, staff_top, staff_bottom)

    # Expect the double barline (312.9, 316.7) and the two single barlines
    # (624.1, 857.6) found by direct inspection. The wide system-start
    # bracket at x=121.5 spans both staves combined, taller than this single
    # staff's span, so it is correctly excluded by the height-match check.
    rounded = [round(x, 1) for x in boundaries]
    assert rounded == [312.9, 316.7, 624.1, 857.6]


def test_compute_adaptive_chord_tolerance_scales_with_note_density():
    # A sparse system (large gaps between notes) should get a larger
    # tolerance than a dense system (fast passage, small gaps) -- a single
    # fixed pixel constant can't be right for both.
    sparse_xs = [100.0, 150.0, 200.0, 250.0]  # 50pt gaps
    dense_xs = [100.0, 110.0, 120.0, 130.0]  # 10pt gaps

    sparse_tolerance = compute_adaptive_chord_tolerance(sparse_xs)
    dense_tolerance = compute_adaptive_chord_tolerance(dense_xs)

    assert sparse_tolerance > dense_tolerance


def test_compute_adaptive_chord_tolerance_matches_real_page0_system1_gaps():
    # Real x-positions extracted from page 0's first system (five notes share
    # x=346.7 -- a genuine chord -- followed by single notes at increasing
    # x). The adaptive tolerance must be small enough not to merge distinct
    # single notes 26-58pt apart, but that's automatic once it's a fraction
    # of the median ~35pt gap between real note positions.
    real_xs = [346.7, 382.2, 417.8, 444.5, 461.3, 511.6, 547.2, 582.8, 744.2]

    tolerance = compute_adaptive_chord_tolerance(real_xs)

    assert tolerance < 26.7  # smaller than the tightest real distinct-note gap


def test_cluster_by_x_proximity_groups_identical_x_into_one_chord():
    # Five notes at the exact same x (346.7) is the real chord found on
    # page 0's first system -- a genuine simultaneous strum.
    notes = [
        {"x": 346.7, "string": 1},
        {"x": 346.7, "string": 2},
        {"x": 346.7, "string": 3},
        {"x": 346.7, "string": 4},
        {"x": 346.7, "string": 5},
        {"x": 382.2, "string": 1},
    ]

    clusters = cluster_by_x_proximity(notes, x_of=lambda n: n["x"], tolerance=10.0)

    assert len(clusters) == 2
    assert len(clusters[0]) == 5
    assert len(clusters[1]) == 1


def test_cluster_by_x_proximity_keeps_distinct_notes_separate_at_zero_tolerance():
    notes = [{"x": 10.0}, {"x": 10.4}, {"x": 50.0}]

    clusters = cluster_by_x_proximity(notes, x_of=lambda n: n["x"], tolerance=0.0)

    assert len(clusters) == 3


def test_find_tab_staff_systems_locates_all_three_systems_on_page0():
    # Page 0 has a decoy: a standard-notation-adjacent 6-line group at
    # 331.9-366.0 (gap ~6.8) that is NOT a tab staff -- only the wider-gapped
    # (~10.2) groups are real 6-string tab staves. Confirmed by direct
    # inspection of the real fixture.
    with pdfplumber.open(FIXTURE_PATH) as pdf:
        signals = extract_page_signals(pdf.pages[0])

    systems = find_tab_staff_systems(signals.horizontal_line_tops)

    assert len(systems) == 3
    assert [round(s[0], 1) for s in systems] == [412.1, 671.2, 917.1]
    for system in systems:
        assert len(system) == 6


def test_find_tab_staff_systems_locates_all_four_systems_on_page4():
    with pdfplumber.open(FIXTURE_PATH) as pdf:
        signals = extract_page_signals(pdf.pages[4])

    systems = find_tab_staff_systems(signals.horizontal_line_tops)

    assert len(systems) == 4
    assert [round(s[0], 1) for s in systems] == [242.2, 500.6, 769.5, 1057.5]
