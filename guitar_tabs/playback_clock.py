"""Pure playhead-scheduling logic: play/pause/seek/speed against a real time
source, with no dependency on sounddevice or any GUI toolkit.

Piece-time is always recomputed from an anchor position plus elapsed real
time (never accumulated tick-by-tick), so it can't drift and a speed change
never rescales time already played -- the property the plan requires (4.5)
of a scheduled clock over a UI-thread timer. `now_ms` is injected by the
caller on every call; the real caller (AudioClock, not yet built) supplies
it from a sounddevice audio-callback's sample position, per the eng review
decision that the playhead and the metronome click share one clock source.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class PlaybackClock:
    speed: float = 1.0
    _piece_ms_at_anchor: float = field(default=0.0, init=False)
    _real_ms_at_anchor: float | None = field(default=None, init=False)
    _running: bool = field(default=False, init=False)

    def play(self, now_ms: float) -> None:
        if self._running:
            return
        self._real_ms_at_anchor = now_ms
        self._running = True

    def pause(self, now_ms: float) -> None:
        if not self._running:
            return
        self._piece_ms_at_anchor = self.piece_time_ms(now_ms)
        self._real_ms_at_anchor = None
        self._running = False

    def seek(self, piece_ms: float, now_ms: float) -> None:
        self._piece_ms_at_anchor = piece_ms
        if self._running:
            self._real_ms_at_anchor = now_ms

    def set_speed(self, speed: float, now_ms: float) -> None:
        if self._running:
            self._piece_ms_at_anchor = self.piece_time_ms(now_ms)
            self._real_ms_at_anchor = now_ms
        self.speed = speed

    @property
    def is_running(self) -> bool:
        return self._running

    def piece_time_ms(self, now_ms: float) -> float:
        if not self._running or self._real_ms_at_anchor is None:
            return self._piece_ms_at_anchor
        elapsed_real_ms = now_ms - self._real_ms_at_anchor
        return self._piece_ms_at_anchor + elapsed_real_ms * self.speed
