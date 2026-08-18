"""Optional metronome click track (plan 4.5), sharing AudioClock's clock
with the playhead rather than a separate one -- the drift-avoidance property
decided in the eng review's cross-model tension review.

clicks_in_buffer and generate_click_waveform are pure and unit tested.
Wiring them into the live audio callback (MetronomeClickTrack) is
hardware-dependent I/O verified by actually running the app.
"""

from __future__ import annotations

import numpy as np

CLICK_DURATION_MS = 15.0
CLICK_FREQUENCY_HZ = 1000.0


def clicks_in_buffer(
    click_times_ms: tuple[float, ...],
    buffer_start_piece_ms: float,
    buffer_end_piece_ms: float,
    samplerate: int,
    speed: float,
) -> list[int]:
    """Sample offsets, relative to the start of this audio buffer, where a
    click should be triggered. Click times are in piece-time; converting
    back to real (buffer-relative) samples divides by the speed multiplier,
    since piece-time advances `speed` piece-ms per real ms."""
    offsets = []
    for click_ms in click_times_ms:
        if buffer_start_piece_ms <= click_ms < buffer_end_piece_ms:
            piece_ms_into_buffer = click_ms - buffer_start_piece_ms
            real_ms_into_buffer = piece_ms_into_buffer / speed
            offsets.append(round(real_ms_into_buffer * samplerate / 1000.0))
    return offsets


def generate_click_waveform(samplerate: int, duration_ms: float = CLICK_DURATION_MS) -> np.ndarray:
    """A short, exponentially-decaying sine burst -- an audible click, not
    a sustained tone."""
    sample_count = round(samplerate * duration_ms / 1000.0)
    t = np.arange(sample_count) / samplerate
    envelope = np.exp(-t / (duration_ms / 1000.0 / 4))
    return (np.sin(2 * np.pi * CLICK_FREQUENCY_HZ * t) * envelope).astype(np.float32)
