import json
from fractions import Fraction

from guitar_tabs.persistence import is_stale, load_piece, piece_from_dict, piece_to_dict, save_piece
from guitar_tabs.schema import (
    CURRENT_SCHEMA_VERSION,
    Measure,
    NoteEvent,
    Piece,
    TempoMarker,
    Technique,
    TimeSignatureMarker,
)


def _sample_piece() -> Piece:
    return Piece(
        schema_version=CURRENT_SCHEMA_VERSION,
        source_parser="pdf_coordinate",
        parser_version="0.1.0",
        title="Test Piece",
        measures=(
            Measure(
                index=0,
                notes=(
                    NoteEvent(
                        string=1,
                        fret=3,
                        techniques=frozenset({Technique.HAMMER_ON, Technique.VIBRATO}),
                        tied_to_previous=True,
                        duration=Fraction(1, 3),
                        source_x=346.7,
                        timestamp_override_ms=1900.5,
                    ),
                    NoteEvent(
                        string=6,
                        fret=None,
                        techniques=frozenset({Technique.DEAD_NOTE}),
                        tied_to_previous=False,
                        duration=None,
                        source_x=None,
                    ),
                ),
                is_pickup=True,
                beat_count_override=Fraction(1, 4),
            ),
        ),
        tempo_markers=(TempoMarker(measure_index=0, bpm=130.0),),
        time_signature_markers=(TimeSignatureMarker(measure_index=0, numerator=4, denominator=4),),
        chord_names=((0, "Csus2"),),
        sections=((0, "Intro"),),
    )


def test_piece_round_trips_through_dict_conversion_exactly():
    original = _sample_piece()

    restored = piece_from_dict(piece_to_dict(original))

    assert restored == original


def test_piece_to_dict_is_json_serializable():
    data = piece_to_dict(_sample_piece())

    # Must not raise -- Fraction and frozenset aren't natively JSON-safe.
    json_text = json.dumps(data)
    assert json.loads(json_text) == data


def test_save_and_load_piece_round_trips_through_a_real_file(tmp_path):
    original = _sample_piece()
    path = tmp_path / "piece.json"

    save_piece(original, str(path))
    restored = load_piece(str(path))

    assert restored == original


def test_is_stale_when_parser_version_differs():
    piece = _sample_piece()

    assert is_stale(piece, current_parser_version="0.2.0") is True
    assert is_stale(piece, current_parser_version="0.1.0") is False
