"""Real time source for PlaybackClock: a silent sounddevice output stream
whose audio-callback frame count IS the clock, per the eng review decision
that the playhead and the metronome click share one clock derived from the
audio driver rather than a UI-thread timer.

frames_to_ms is pure and unit tested. The stream wrapper itself is
hardware-dependent I/O with no meaningful pytest coverage -- it's verified
by actually running the app.
"""

from __future__ import annotations

import numpy as np
import sounddevice as sd

from guitar_tabs.metronome import clicks_in_buffer, generate_click_waveform
from guitar_tabs.playback_clock import PlaybackClock


def frames_to_ms(frame_count: int, samplerate: int) -> float:
    return frame_count / samplerate * 1000.0


class AudioClock:
    """A silent output stream whose callback frame count is the real time
    source for PlaybackClock. When `playback_clock` and `click_times_ms` are
    given, the same callback also writes the metronome click into the
    buffer -- one audio-driver clock for both, per the eng review decision.

    Cross-thread note: the audio callback runs on a real-time thread
    separate from the Qt main thread that mutates `playback_clock` (play/
    pause/speed) and `metronome_enabled`. Reads here are of simple
    float/bool attributes, which is good enough for this scope, not a
    formally lock-free-correct design.
    """

    def __init__(
        self,
        samplerate: int = 44100,
        playback_clock: PlaybackClock | None = None,
        click_times_ms: tuple[float, ...] = (),
    ):
        self.samplerate = samplerate
        self.playback_clock = playback_clock
        self.click_times_ms = click_times_ms
        self.metronome_enabled = False
        self._click_waveform = generate_click_waveform(samplerate)
        self._frame_count = 0
        self._stream = sd.OutputStream(
            samplerate=samplerate,
            channels=1,
            callback=self._callback,
        )

    def _callback(self, outdata, frames, time_info, status):
        outdata.fill(0)

        if self.metronome_enabled and self.playback_clock is not None and self.playback_clock.is_running:
            now_start_ms = frames_to_ms(self._frame_count, self.samplerate)
            now_end_ms = frames_to_ms(self._frame_count + frames, self.samplerate)
            buffer_start_piece_ms = self.playback_clock.piece_time_ms(now_start_ms)
            buffer_end_piece_ms = self.playback_clock.piece_time_ms(now_end_ms)

            offsets = clicks_in_buffer(
                self.click_times_ms,
                buffer_start_piece_ms,
                buffer_end_piece_ms,
                self.samplerate,
                self.playback_clock.speed,
            )
            for offset in offsets:
                self._mix_click_at(outdata, offset)

        self._frame_count += frames

    def _mix_click_at(self, outdata: np.ndarray, offset: int) -> None:
        remaining = len(outdata) - offset
        if remaining <= 0:
            return
        click_slice = self._click_waveform[:remaining]
        outdata[offset : offset + len(click_slice), 0] += click_slice

    def start(self) -> None:
        self._stream.start()

    def stop(self) -> None:
        self._stream.stop()

    def now_ms(self) -> float:
        return frames_to_ms(self._frame_count, self.samplerate)
