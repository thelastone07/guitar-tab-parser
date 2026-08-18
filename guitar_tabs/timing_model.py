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
the measure's start rather than after the rest. NoteEvent.timestamp_override_ms
(plan 4.4's per-note manual nudge, set via the correction UI's drag-to-adjust)
is the intended fix for passages where this is visibly wrong -- when set, it
takes precedence over the proportional calculation for that note only.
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


def compute_click_times_ms(piece: Piece) -> tuple[float, ...]:
    """One click per quarter-note beat, at the same tempo/time-signature
    resolution as compute_timed_notes, for the optional metronome track
    (4.5) -- shares its clock with the playhead rather than a separate one."""
    click_times: list[float] = []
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
        beat_count = _quarter_note_beat_count(measure, time_signature)
        ms_per_beat = 60000.0 / bpm

        beat = 0.0
        while beat < beat_count - 1e-9:
            click_times.append(cursor_ms + beat * ms_per_beat)
            beat += 1.0

        cursor_ms += duration_ms

    return tuple(click_times)


def measure_time_bounds_ms(piece: Piece, measure_index: int) -> tuple[float, float]:
    """(start_ms, end_ms) for a single measure, for wiring loop-section
    (4.4) up to PlaybackClock.set_loop -- uses the same tempo/time-signature
    resolution as compute_timed_notes, so it stays consistent with it."""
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
        if measure.index == measure_index:
            return (cursor_ms, cursor_ms + duration_ms)
        cursor_ms += duration_ms
    raise ValueError(f"measure {measure_index} not found in piece")


def _quarter_note_beat_count(measure: Measure, time_signature: tuple[int, int]) -> float:
    if measure.beat_count_override is not None:
        return float(measure.beat_count_override)
    numerator, denominator = time_signature
    return numerator * (4 / denominator)


def _active_value(measure_index, markers, default, key):
    active = default
    for marker in sorted(markers, key=lambda m: m.measure_index):
        if marker.measure_index > measure_index:
            break
        active = key(marker)
    return active


def _measure_duration_ms(measure: Measure, bpm: float, time_signature: tuple[int, int]) -> float:
    quarter_note_beats = _quarter_note_beat_count(measure, time_signature)
    ms_per_quarter_note_beat = 60000.0 / bpm
    return quarter_note_beats * ms_per_quarter_note_beat


def _timed_notes_for_measure(measure: Measure, cursor_ms: float, duration_ms: float) -> list[TimedNote]:
    if not measure.notes:
        return []

    xs = [n.source_x for n in measure.notes if n.source_x is not None]
    spans_a_range = len(xs) >= 2 and max(xs) > min(xs)

    timed = []
    for note in measure.notes:
        if note.timestamp_override_ms is not None:
            start_ms = note.timestamp_override_ms
        else:
            if spans_a_range and note.source_x is not None:
                fraction = (note.source_x - min(xs)) / (max(xs) - min(xs))
            else:
                fraction = 0.0
            start_ms = cursor_ms + fraction * duration_ms
        timed.append(TimedNote(note=note, measure_index=measure.index, start_ms=start_ms))
    return timed
