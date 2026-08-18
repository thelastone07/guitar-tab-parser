from fractions import Fraction

from guitar_tabs.pdf_pipeline import parse_pdf
from guitar_tabs.schema import (
    CURRENT_SCHEMA_VERSION,
    Measure,
    NoteEvent,
    Piece,
    TempoMarker,
    TimeSignatureMarker,
)
from guitar_tabs.timing_model import (
    compute_click_times_ms,
    compute_timed_notes,
    measure_time_bounds_ms,
)

FIXTURE_PATH = "tests/fixtures/hikaru_nara_easy.pdf"


def _note(string=1, fret=0, source_x=0.0):
    return NoteEvent(
        string=string,
        fret=fret,
        techniques=frozenset(),
        tied_to_previous=False,
        duration=None,
        source_x=source_x,
    )


def _piece(measures, tempo_markers, time_sig_markers=()):
    return Piece(
        schema_version=CURRENT_SCHEMA_VERSION,
        source_parser="test",
        parser_version="0.0.0",
        title="test piece",
        measures=tuple(measures),
        tempo_markers=tuple(tempo_markers),
        time_signature_markers=tuple(time_sig_markers),
        chord_names=(),
        sections=(),
    )


def test_single_note_at_measure_zero_starts_at_time_zero():
    piece = _piece(
        measures=[Measure(index=0, notes=(_note(source_x=100.0),))],
        tempo_markers=[TempoMarker(measure_index=0, bpm=120.0)],
    )

    timed = compute_timed_notes(piece)

    assert len(timed) == 1
    assert timed[0].start_ms == 0.0


def test_4_4_measure_at_120_bpm_lasts_two_seconds():
    # 4 quarter-note beats at 120 BPM = 4 * 500ms = 2000ms per measure.
    piece = _piece(
        measures=[
            Measure(index=0, notes=(_note(source_x=0.0),)),
            Measure(index=1, notes=(_note(source_x=0.0),)),
        ],
        tempo_markers=[TempoMarker(measure_index=0, bpm=120.0)],
    )

    timed = compute_timed_notes(piece)

    measure0_note = next(t for t in timed if t.measure_index == 0)
    measure1_note = next(t for t in timed if t.measure_index == 1)
    assert measure0_note.start_ms == 0.0
    assert measure1_note.start_ms == 2000.0


def test_mid_piece_tempo_change_affects_only_later_measures():
    # Measure 0 at 120 BPM (2000ms), measure 1 switches to 60 BPM
    # (4 beats * 1000ms = 4000ms) -- the tempo change must not retroactively
    # affect measure 0's already-computed duration.
    piece = _piece(
        measures=[
            Measure(index=0, notes=(_note(source_x=0.0),)),
            Measure(index=1, notes=(_note(source_x=0.0),)),
            Measure(index=2, notes=(_note(source_x=0.0),)),
        ],
        tempo_markers=[
            TempoMarker(measure_index=0, bpm=120.0),
            TempoMarker(measure_index=1, bpm=60.0),
        ],
    )

    timed = compute_timed_notes(piece)

    assert next(t for t in timed if t.measure_index == 0).start_ms == 0.0
    assert next(t for t in timed if t.measure_index == 1).start_ms == 2000.0
    assert next(t for t in timed if t.measure_index == 2).start_ms == 2000.0 + 4000.0


def test_notes_distribute_proportionally_to_x_position_within_a_measure():
    piece = _piece(
        measures=[
            Measure(
                index=0,
                notes=(
                    _note(source_x=0.0),
                    _note(source_x=50.0),
                    _note(source_x=100.0),
                ),
            )
        ],
        tempo_markers=[TempoMarker(measure_index=0, bpm=120.0)],
    )

    timed = compute_timed_notes(piece)
    by_x = {t.note.source_x: t.start_ms for t in timed}

    assert by_x[0.0] == 0.0
    assert by_x[100.0] == 2000.0
    assert by_x[50.0] == 1000.0  # halfway through the 2000ms measure


def test_timestamp_override_takes_precedence_over_proportional_placement():
    piece = _piece(
        measures=[
            Measure(
                index=0,
                notes=(
                    _note(source_x=0.0),
                    _note(source_x=100.0),
                ),
            )
        ],
        tempo_markers=[TempoMarker(measure_index=0, bpm=120.0)],
    )
    # Manually correct the second note to 250ms instead of its computed
    # proportional position (which would be 2000ms, the end of the measure).
    overridden_note = piece.measures[0].notes[1]
    corrected = NoteEvent(
        string=overridden_note.string,
        fret=overridden_note.fret,
        techniques=overridden_note.techniques,
        tied_to_previous=overridden_note.tied_to_previous,
        duration=overridden_note.duration,
        source_x=overridden_note.source_x,
        timestamp_override_ms=250.0,
    )
    piece = _piece(
        measures=[Measure(index=0, notes=(piece.measures[0].notes[0], corrected))],
        tempo_markers=[TempoMarker(measure_index=0, bpm=120.0)],
    )

    timed = compute_timed_notes(piece)

    by_x = {t.note.source_x: t.start_ms for t in timed}
    assert by_x[0.0] == 0.0  # unaffected sibling note still computed normally
    assert by_x[100.0] == 250.0  # overridden note uses the manual value


def test_time_signature_change_affects_measure_duration():
    # 3/4 at 120 BPM = 3 beats * 500ms = 1500ms, not the 4/4 default.
    piece = _piece(
        measures=[
            Measure(index=0, notes=(_note(source_x=0.0),)),
            Measure(index=1, notes=(_note(source_x=0.0),)),
        ],
        tempo_markers=[TempoMarker(measure_index=0, bpm=120.0)],
        time_sig_markers=[TimeSignatureMarker(measure_index=0, numerator=3, denominator=4)],
    )

    timed = compute_timed_notes(piece)

    assert next(t for t in timed if t.measure_index == 1).start_ms == 1500.0


def test_compute_timed_notes_on_real_parsed_piece_produces_increasing_positive_times():
    piece = parse_pdf(FIXTURE_PATH)

    timed = compute_timed_notes(piece)

    assert len(timed) > 0
    assert all(t.start_ms >= 0.0 for t in timed)
    # Notes must be non-decreasing in time following measure order.
    times_in_order = [t.start_ms for t in timed]
    assert times_in_order == sorted(times_in_order)

    # Measure 0 has no notes (it's the pre-barline pickup/header area found
    # earlier), so the first real note starts after measure 0's full
    # duration at 130 BPM (4 beats), not at time zero.
    expected_first_note_ms = 4 * (60000.0 / 130.0)
    assert timed[0].start_ms == expected_first_note_ms


def test_compute_click_times_places_one_click_per_beat_at_4_4_120bpm():
    piece = _piece(
        measures=[
            Measure(index=0, notes=(_note(source_x=0.0),)),
            Measure(index=1, notes=(_note(source_x=0.0),)),
        ],
        tempo_markers=[TempoMarker(measure_index=0, bpm=120.0)],
    )

    clicks = compute_click_times_ms(piece)

    assert clicks == (0.0, 500.0, 1000.0, 1500.0, 2000.0, 2500.0, 3000.0, 3500.0)


def test_compute_click_times_respects_time_signature():
    # 3/4 at 120 BPM: 3 clicks per measure, 500ms apart.
    piece = _piece(
        measures=[Measure(index=0, notes=())],
        tempo_markers=[TempoMarker(measure_index=0, bpm=120.0)],
        time_sig_markers=[TimeSignatureMarker(measure_index=0, numerator=3, denominator=4)],
    )

    clicks = compute_click_times_ms(piece)

    assert clicks == (0.0, 500.0, 1000.0)


def test_compute_click_times_handles_a_pickup_measure():
    # A quarter-beat pickup measure gets exactly one click, at its start.
    piece = _piece(
        measures=[
            Measure(index=0, notes=(), is_pickup=True, beat_count_override=Fraction(1, 4)),
            Measure(index=1, notes=()),
        ],
        tempo_markers=[TempoMarker(measure_index=0, bpm=120.0)],
    )

    clicks = compute_click_times_ms(piece)

    pickup_duration_ms = 0.25 * (60000.0 / 120.0)
    assert clicks[0] == 0.0
    assert clicks[1] == pickup_duration_ms  # first click of measure 1


def test_measure_time_bounds_returns_start_and_end_of_a_single_measure():
    # 4/4 at 120 BPM: each measure is 2000ms.
    piece = _piece(
        measures=[
            Measure(index=0, notes=()),
            Measure(index=1, notes=()),
            Measure(index=2, notes=()),
        ],
        tempo_markers=[TempoMarker(measure_index=0, bpm=120.0)],
    )

    assert measure_time_bounds_ms(piece, 0) == (0.0, 2000.0)
    assert measure_time_bounds_ms(piece, 1) == (2000.0, 4000.0)
    assert measure_time_bounds_ms(piece, 2) == (4000.0, 6000.0)


def test_measure_time_bounds_matches_real_piece_first_played_note():
    # Every entry in compute_timed_notes' output already corresponds to a
    # real note (empty measures contribute none), so timed[0] is the
    # earliest real note in the piece.
    piece = parse_pdf(FIXTURE_PATH)
    first_played = compute_timed_notes(piece)[0]

    start_ms, end_ms = measure_time_bounds_ms(piece, first_played.measure_index)

    assert start_ms == first_played.start_ms
    assert end_ms > start_ms
