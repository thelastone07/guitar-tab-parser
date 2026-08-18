"""Save/reopen a parsed (and possibly manually-corrected) Piece as JSON, so
re-opening a piece doesn't require re-parsing the PDF from scratch (plan
4.4). Every saved file carries the parser_version it was produced with, per
the eng-review decision, so a later parser improvement can be detected
instead of silently serving stale timing data.
"""

from __future__ import annotations

import json
from fractions import Fraction

from guitar_tabs.schema import Measure, NoteEvent, Piece, TempoMarker, Technique, TimeSignatureMarker


def _fraction_to_list(value: Fraction | None) -> list[int] | None:
    return None if value is None else [value.numerator, value.denominator]


def _fraction_from_list(value: list[int] | None) -> Fraction | None:
    return None if value is None else Fraction(value[0], value[1])


def _note_event_to_dict(note: NoteEvent) -> dict:
    return {
        "string": note.string,
        "fret": note.fret,
        "techniques": sorted(t.name for t in note.techniques),
        "tied_to_previous": note.tied_to_previous,
        "duration": _fraction_to_list(note.duration),
        "source_x": note.source_x,
        "timestamp_override_ms": note.timestamp_override_ms,
    }


def _note_event_from_dict(data: dict) -> NoteEvent:
    return NoteEvent(
        string=data["string"],
        fret=data["fret"],
        techniques=frozenset(Technique[name] for name in data["techniques"]),
        tied_to_previous=data["tied_to_previous"],
        duration=_fraction_from_list(data["duration"]),
        source_x=data["source_x"],
        timestamp_override_ms=data["timestamp_override_ms"],
    )


def _measure_to_dict(measure: Measure) -> dict:
    return {
        "index": measure.index,
        "notes": [_note_event_to_dict(n) for n in measure.notes],
        "is_pickup": measure.is_pickup,
        "beat_count_override": _fraction_to_list(measure.beat_count_override),
    }


def _measure_from_dict(data: dict) -> Measure:
    return Measure(
        index=data["index"],
        notes=tuple(_note_event_from_dict(n) for n in data["notes"]),
        is_pickup=data["is_pickup"],
        beat_count_override=_fraction_from_list(data["beat_count_override"]),
    )


def piece_to_dict(piece: Piece) -> dict:
    return {
        "schema_version": piece.schema_version,
        "source_parser": piece.source_parser,
        "parser_version": piece.parser_version,
        "title": piece.title,
        "measures": [_measure_to_dict(m) for m in piece.measures],
        "tempo_markers": [
            {"measure_index": t.measure_index, "bpm": t.bpm} for t in piece.tempo_markers
        ],
        "time_signature_markers": [
            {"measure_index": t.measure_index, "numerator": t.numerator, "denominator": t.denominator}
            for t in piece.time_signature_markers
        ],
        "chord_names": [list(pair) for pair in piece.chord_names],
        "sections": [list(pair) for pair in piece.sections],
    }


def piece_from_dict(data: dict) -> Piece:
    return Piece(
        schema_version=data["schema_version"],
        source_parser=data["source_parser"],
        parser_version=data["parser_version"],
        title=data["title"],
        measures=tuple(_measure_from_dict(m) for m in data["measures"]),
        tempo_markers=tuple(
            TempoMarker(measure_index=t["measure_index"], bpm=t["bpm"]) for t in data["tempo_markers"]
        ),
        time_signature_markers=tuple(
            TimeSignatureMarker(
                measure_index=t["measure_index"],
                numerator=t["numerator"],
                denominator=t["denominator"],
            )
            for t in data["time_signature_markers"]
        ),
        chord_names=tuple(tuple(pair) for pair in data["chord_names"]),
        sections=tuple(tuple(pair) for pair in data["sections"]),
    )


def save_piece(piece: Piece, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(piece_to_dict(piece), f, indent=2)


def load_piece(path: str) -> Piece:
    with open(path, encoding="utf-8") as f:
        return piece_from_dict(json.load(f))


def is_stale(piece: Piece, current_parser_version: str) -> bool:
    return piece.parser_version != current_parser_version
