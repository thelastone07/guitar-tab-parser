"""Real time source for PlaybackClock: a silent sounddevice output stream
whose audio-callback frame count IS the clock, per the eng review decision
that the playhead and the metronome click share one clock derived from the
audio driver rather than a UI-thread timer.

frames_to_ms is pure and unit tested. The stream wrapper itself is
hardware-dependent I/O with no meaningful pytest coverage -- it's verified
by actually running the app.
"""

from __future__ import annotations

import sounddevice as sd


def frames_to_ms(frame_count: int, samplerate: int) -> float:
    return frame_count / samplerate * 1000.0


class AudioClock:
    def __init__(self, samplerate: int = 44100):
        self.samplerate = samplerate
        self._frame_count = 0
        self._stream = sd.OutputStream(
            samplerate=samplerate,
            channels=1,
            callback=self._callback,
        )

    def _callback(self, outdata, frames, time_info, status):
        outdata.fill(0)
        self._frame_count += frames

    def start(self) -> None:
        self._stream.start()

    def stop(self) -> None:
        self._stream.stop()

    def now_ms(self) -> float:
        return frames_to_ms(self._frame_count, self.samplerate)
