"""Convert a Piece's measure/note structure into absolute timestamps.

Plan section 4.3, embedded-tempo tier: reads BPM directly from extracted
tempo markers and assigns timestamps via measure position within the piece.
Multi-tempo and multi-time-signature markers are supported from the start
(eng review decision) rather than assuming one value for the whole piece.

Per-note rhythmic duration (e.g. "this is an eighth note") isn't extracted
by any parser yet -- notes are positioned proportionally to their x-position
relative to the first and last note in their measure, matching the plan's
description of the embedded-tempo tier ("assign timestamps ... using measure
position"). This is an approximation, not true rhythm parsing: a measure
that starts with a rest before its first note will place that first note at
the measure's start rather than after the rest. The plan's per-note manual
nudge (4.4, not yet built) is the intended fix for passages where this is
visibly wrong.
"""

from __future__ import annotations

from dataclasses import dataclass

from guitar_tabs.schema import Measure, NoteEvent, Piece

DEFAULT_BPM = 120.0
DEFAULT_TIME_SIGNATURE = (4, 4)


@dataclass(frozen=True)
class TimedNote:
    note: NoteEvent
    measure_index: int
    start_ms: float


def compute_timed_notes(piece: Piece) -> tuple[TimedNote, ...]:
    timed: list[TimedNote] = []
    cursor_ms = 0.0

    for measure in piece.measures:
        bpm = _active_value(measure.index, piece.tempo_markers, DEFAULT_BPM, key=lambda m: m.bpm)
        time_signature = _active_value(
            measure.index,
            piece.time_signature_markers,
            DEFAULT_TIME_SIGNATURE,
            key=lambda m: (m.numerator, m.denominator),
        )
        duration_ms = _measure_duration_ms(measure, bpm, time_signature)

        timed.extend(_timed_notes_for_measure(measure, cursor_ms, duration_ms))
        cursor_ms += duration_ms

    return tuple(timed)


def _active_value(measure_index, markers, default, key):
    active = default
    for marker in sorted(markers, key=lambda m: m.measure_index):
        if marker.measure_index > measure_index:
            break
        active = key(marker)
    return active


def _measure_duration_ms(measure: Measure, bpm: float, time_signature: tuple[int, int]) -> float:
    if measure.beat_count_override is not None:
        quarter_note_beats = float(measure.beat_count_override)
    else:
        numerator, denominator = time_signature
        quarter_note_beats = numerator * (4 / denominator)
    ms_per_quarter_note_beat = 60000.0 / bpm
    return quarter_note_beats * ms_per_quarter_note_beat


def _timed_notes_for_measure(measure: Measure, cursor_ms: float, duration_ms: float) -> list[TimedNote]:
    if not measure.notes:
        return []

    xs = [n.source_x for n in measure.notes if n.source_x is not None]
    spans_a_range = len(xs) >= 2 and max(xs) > min(xs)

    timed = []
    for note in measure.notes:
        if spans_a_range and note.source_x is not None:
            fraction = (note.source_x - min(xs)) / (max(xs) - min(xs))
        else:
            fraction = 0.0
        timed.append(
            TimedNote(note=note, measure_index=measure.index, start_ms=cursor_ms + fraction * duration_ms)
        )
    return timed
