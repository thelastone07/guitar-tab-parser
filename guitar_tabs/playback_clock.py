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
    loop_start_ms: float | None = field(default=None, init=False)
    loop_end_ms: float | None = field(default=None, init=False)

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

    def set_loop(self, start_ms: float | None, end_ms: float | None) -> None:
        """Loop [start_ms, end_ms) repeatedly once piece-time reaches
        start_ms. Pass (None, None) to disable. Implemented as a pure
        wrap-on-read of the raw computed time, so it can't drift or miss a
        wrap regardless of how often piece_time_ms is polled -- the same
        no-accumulated-state property as the rest of this clock."""
        self.loop_start_ms = start_ms
        self.loop_end_ms = end_ms

    @property
    def is_running(self) -> bool:
        return self._running

    def piece_time_ms(self, now_ms: float) -> float:
        if not self._running or self._real_ms_at_anchor is None:
            raw_ms = self._piece_ms_at_anchor
        else:
            elapsed_real_ms = now_ms - self._real_ms_at_anchor
            raw_ms = self._piece_ms_at_anchor + elapsed_real_ms * self.speed

        return self._apply_loop(raw_ms)

    def _apply_loop(self, raw_ms: float) -> float:
        if (
            self.loop_start_ms is None
            or self.loop_end_ms is None
            or self.loop_end_ms <= self.loop_start_ms
            or raw_ms < self.loop_start_ms
        ):
            return raw_ms
        span = self.loop_end_ms - self.loop_start_ms
        return self.loop_start_ms + (raw_ms - self.loop_start_ms) % span
