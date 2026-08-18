import pdfplumber

from guitar_tabs.coordinate_parser import (
    assign_string_index,
    cluster_by_x_proximity,
    collapse_close_boundaries,
    compute_adaptive_chord_tolerance,
    extract_note_events_for_system,
    find_measure_boundaries,
    find_tab_staff_systems,
    find_tempo_markings,
    group_notes_into_measures,
    merge_digit_tokens,
)
from guitar_tabs.detection import extract_page_signals
from guitar_tabs.schema import Technique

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


def test_merge_digit_tokens_combines_adjacent_digits_into_one_fret_number():
    # Real measure-number digits from the fixture: '1' then '0' 4.81pt apart
    # is genuinely "10", not two separate fret-1 and fret-0 notes.
    chars = [
        {"text": "1", "x0": 82.9, "x1": 87.4},
        {"text": "0", "x0": 87.7, "x1": 92.5},
    ]

    tokens = merge_digit_tokens(chars)

    assert tokens == [(82.9, "10")]


def test_merge_digit_tokens_keeps_far_apart_digits_separate():
    chars = [
        {"text": "3", "x0": 100.0, "x1": 104.5},
        {"text": "5", "x0": 140.0, "x1": 144.5},
    ]

    tokens = merge_digit_tokens(chars)

    assert tokens == [(100.0, "3"), (140.0, "5")]


def test_merge_digit_tokens_never_merges_x_with_a_digit():
    chars = [
        {"text": "X", "x0": 50.0, "x1": 54.0},
        {"text": "3", "x0": 55.0, "x1": 59.5},
    ]

    tokens = merge_digit_tokens(chars)

    assert tokens == [(50.0, "X"), (55.0, "3")]


def test_extract_note_events_for_system_reads_real_five_note_chord():
    # Confirmed by direct inspection: page 0's first system has a genuine
    # 5-string chord at x=346.7 (strings 1-5, frets 3,3,0,0,3 top-to-bottom)
    # followed by a single fret-2 note on string 1 at x=382.2.
    staff_tops = (412.1, 422.4, 432.6, 442.8, 453.0, 463.2)
    with pdfplumber.open(FIXTURE_PATH) as pdf:
        page = pdf.pages[0]
        chars = [c for c in page.chars if 400 <= c["top"] <= 470]

        notes = extract_note_events_for_system(chars, staff_tops)

    def near(x, target, tol=0.5):
        return abs(x - target) <= tol

    chord = [n for n in notes if near(n.source_x, 346.7)]
    chord_by_string = {n.string: n.fret for n in chord}
    assert chord_by_string == {1: 3, 2: 3, 3: 0, 4: 0, 5: 3}

    single = [n for n in notes if near(n.source_x, 382.2)]
    assert len(single) == 1
    assert single[0].string == 1
    assert single[0].fret == 2

    muted = [n for n in notes if near(n.source_x, 802.9)]
    assert {n.string for n in muted} == {5, 6}
    assert all(n.fret is None for n in muted)
    assert all(Technique.DEAD_NOTE in n.techniques for n in muted)


def test_group_notes_into_measures_splits_by_barline_position():
    boundaries = [100.0, 200.0, 300.0]

    def note(x):
        return type(
            "N", (), {"source_x": x, "string": 1, "fret": 0, "duration": None}
        )()

    notes = [note(50.0), note(150.0), note(180.0), note(250.0), note(350.0)]

    measures = group_notes_into_measures(notes, boundaries)

    assert len(measures) == 4
    assert [n.source_x for n in measures[0].notes] == [50.0]
    assert [n.source_x for n in measures[1].notes] == [150.0, 180.0]
    assert [n.source_x for n in measures[2].notes] == [250.0]
    assert [n.source_x for n in measures[3].notes] == [350.0]
    assert [m.index for m in measures] == [0, 1, 2, 3]


def test_find_tempo_markings_reads_real_130_bpm_marking():
    # Confirmed by direct inspection: the tempo mark's note-symbol glyph
    # isn't extractable as text, but the "= 130" that follows it is plain
    # text -- an '=' character followed by adjacent digit characters.
    with pdfplumber.open(FIXTURE_PATH) as pdf:
        chars = pdf.pages[0].chars

    readings = find_tempo_markings(chars)

    assert len(readings) == 1
    assert readings[0].bpm == 130.0


def test_find_tempo_markings_ignores_unrelated_equals_signs():
    chars = [
        {"text": "=", "x0": 10.0, "x1": 15.0, "top": 50.0},
        {"text": "A", "x0": 20.0, "x1": 24.0, "top": 50.0},
    ]

    readings = find_tempo_markings(chars)

    assert readings == []


def test_collapse_close_boundaries_merges_the_real_double_barline():
    # The real page 0 system 1 double barline (312.9, 316.7) is 3.8pt apart
    # -- visually one boundary, not two separate measure ends.
    boundaries = [312.901, 316.716, 624.0503, 857.6205]

    collapsed = collapse_close_boundaries(boundaries, min_gap=10.0)

    assert collapsed == [316.716, 624.0503, 857.6205]


def test_collapse_close_boundaries_leaves_well_separated_boundaries_alone():
    boundaries = [100.0, 300.0, 500.0]

    collapsed = collapse_close_boundaries(boundaries, min_gap=10.0)

    assert collapsed == boundaries
