"""Canonical intermediate representation shared by every parser.

Every ingestion path (PDF-coordinate, native Guitar Pro file, ASCII grid,
manual-entry) converts its source into this schema. Downstream code (timing
model, correction UI, playback engine) only ever consumes this shape.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from fractions import Fraction

CURRENT_SCHEMA_VERSION = 1


class Technique(Enum):
    HAMMER_ON = auto()
    PULL_OFF = auto()
    SLIDE_UP = auto()
    SLIDE_DOWN = auto()
    BEND = auto()
    RELEASE_BEND = auto()
    VIBRATO = auto()
    PALM_MUTE = auto()
    DEAD_NOTE = auto()
    TAP = auto()


@dataclass(frozen=True)
class NoteEvent:
    # string is None for a rest (no pick attack on any string this beat).
    string: int | None
    fret: int | None
    techniques: frozenset[Technique]
    tied_to_previous: bool
    # Fraction of a beat this note occupies; supports tuplets (e.g. 1/3 for
    # an eighth-note triplet). None means duration is not yet known and must
    # be inferred by the timing model.
    duration: Fraction | None
    # Original PDF x-coordinate, kept for debugging/re-clustering. None for
    # notes sourced from a native Guitar Pro file or manual entry.
    source_x: float | None
    # Absolute piece-time ms set by the user via the correction UI's
    # drag-to-adjust (plan 4.4), overriding the timing model's automatic
    # x-position-proportional placement for this note only. None means use
    # the automatic placement.
    timestamp_override_ms: float | None = None


@dataclass(frozen=True)
class Measure:
    index: int
    notes: tuple[NoteEvent, ...]
    is_pickup: bool = False
    # Overrides the beat count implied by the active time signature, for a
    # pickup measure or any other irregular-length measure.
    beat_count_override: Fraction | None = None


@dataclass(frozen=True)
class TempoMarker:
    measure_index: int
    bpm: float


@dataclass(frozen=True)
class TimeSignatureMarker:
    measure_index: int
    numerator: int
    denominator: int


@dataclass(frozen=True)
class Piece:
    schema_version: int
    # Which parser produced this piece, and that parser's own version, so a
    # saved/reopened piece can detect it was parsed by an older algorithm.
    source_parser: str
    parser_version: str
    title: str
    measures: tuple[Measure, ...]
    tempo_markers: tuple[TempoMarker, ...]
    time_signature_markers: tuple[TimeSignatureMarker, ...]
    chord_names: tuple[tuple[int, str], ...]
    sections: tuple[tuple[int, str], ...]
