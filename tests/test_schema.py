from fractions import Fraction

from guitar_tabs.schema import (
    CURRENT_SCHEMA_VERSION,
    Measure,
    NoteEvent,
    Piece,
    TempoMarker,
    Technique,
    TimeSignatureMarker,
)


def test_piece_round_trips_multiple_tempo_and_time_signature_markers():
    # Real songs change tempo and time signature mid-piece; the schema must
    # hold a list of markers, not a single global value.
    piece = Piece(
        schema_version=CURRENT_SCHEMA_VERSION,
        source_parser="pdf_coordinate",
        parser_version="0.1.0",
        title="Hikaru Nara",
        measures=(),
        tempo_markers=(
            TempoMarker(measure_index=0, bpm=130.0),
            TempoMarker(measure_index=16, bpm=100.0),
        ),
        time_signature_markers=(
            TimeSignatureMarker(measure_index=0, numerator=4, denominator=4),
            TimeSignatureMarker(measure_index=24, numerator=3, denominator=4),
        ),
        chord_names=(),
        sections=(),
    )

    assert len(piece.tempo_markers) == 2
    assert piece.tempo_markers[1].bpm == 100.0
    assert len(piece.time_signature_markers) == 2
    assert piece.time_signature_markers[1].numerator == 3


def test_measure_supports_pickup_beat_count_override():
    # A pickup/anacrusis measure is shorter than the declared time signature.
    pickup = Measure(index=0, notes=(), is_pickup=True, beat_count_override=Fraction(1, 4))

    assert pickup.is_pickup is True
    assert pickup.beat_count_override == Fraction(1, 4)


def test_note_event_supports_tie_and_fractional_tuplet_duration():
    # A tied note has no new pick attack; a triplet note has a non-power-of-two
    # duration fraction of the beat.
    tied_triplet_note = NoteEvent(
        string=2,
        fret=3,
        techniques=frozenset({Technique.HAMMER_ON}),
        tied_to_previous=True,
        duration=Fraction(1, 3),
        source_x=346.7,
    )

    assert tied_triplet_note.tied_to_previous is True
    assert tied_triplet_note.duration == Fraction(1, 3)
    assert Technique.HAMMER_ON in tied_triplet_note.techniques


def test_note_event_timestamp_override_defaults_to_none_and_can_be_set():
    auto_note = NoteEvent(
        string=1,
        fret=3,
        techniques=frozenset(),
        tied_to_previous=False,
        duration=None,
        source_x=100.0,
    )
    manually_corrected_note = NoteEvent(
        string=1,
        fret=3,
        techniques=frozenset(),
        tied_to_previous=False,
        duration=None,
        source_x=100.0,
        timestamp_override_ms=1234.5,
    )

    assert auto_note.timestamp_override_ms is None
    assert manually_corrected_note.timestamp_override_ms == 1234.5


def test_note_event_rest_has_no_fret():
    rest = NoteEvent(
        string=None,
        fret=None,
        techniques=frozenset(),
        tied_to_previous=False,
        duration=Fraction(1, 4),
        source_x=None,
    )

    assert rest.fret is None
    assert rest.string is None
