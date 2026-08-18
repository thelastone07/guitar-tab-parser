from guitar_tabs.playback_clock import PlaybackClock


def test_never_played_stays_at_zero():
    clock = PlaybackClock()

    assert clock.piece_time_ms(now_ms=5000.0) == 0.0


def test_is_running_reflects_play_pause_state():
    clock = PlaybackClock()
    assert clock.is_running is False

    clock.play(now_ms=1000.0)
    assert clock.is_running is True

    clock.pause(now_ms=1200.0)
    assert clock.is_running is False


def test_advances_with_real_time_after_play():
    clock = PlaybackClock()

    clock.play(now_ms=1000.0)

    assert clock.piece_time_ms(now_ms=1500.0) == 500.0
    assert clock.piece_time_ms(now_ms=2000.0) == 1000.0


def test_pause_freezes_piece_time():
    clock = PlaybackClock()
    clock.play(now_ms=1000.0)

    clock.pause(now_ms=1300.0)

    assert clock.piece_time_ms(now_ms=1300.0) == 300.0
    assert clock.piece_time_ms(now_ms=5000.0) == 300.0  # frozen, no further advance


def test_resume_continues_from_paused_position_not_from_zero():
    clock = PlaybackClock()
    clock.play(now_ms=1000.0)
    clock.pause(now_ms=1300.0)  # piece time = 300ms

    clock.play(now_ms=2000.0)

    assert clock.piece_time_ms(now_ms=2200.0) == 500.0  # 300 + 200 elapsed


def test_speed_multiplier_scales_elapsed_real_time():
    clock = PlaybackClock(speed=0.5)

    clock.play(now_ms=1000.0)

    assert clock.piece_time_ms(now_ms=2000.0) == 500.0  # 1000ms real * 0.5


def test_changing_speed_mid_playback_preserves_current_position():
    # This is the drift-avoidance property the plan requires: a speed change
    # must not retroactively rescale time already played.
    clock = PlaybackClock(speed=1.0)
    clock.play(now_ms=1000.0)
    # At now_ms=2000, piece time = 1000ms.
    clock.set_speed(0.5, now_ms=2000.0)

    assert clock.piece_time_ms(now_ms=2000.0) == 1000.0  # unchanged at the instant of the switch
    assert clock.piece_time_ms(now_ms=3000.0) == 1500.0  # then 1000ms real * 0.5 after


def test_seek_jumps_to_specified_position_while_playing():
    clock = PlaybackClock()
    clock.play(now_ms=1000.0)

    clock.seek(piece_ms=10000.0, now_ms=1500.0)

    assert clock.piece_time_ms(now_ms=1600.0) == 10100.0  # 10000 + 100ms elapsed since seek


def test_seek_while_paused_holds_the_new_position():
    clock = PlaybackClock()
    clock.play(now_ms=1000.0)
    clock.pause(now_ms=1300.0)

    clock.seek(piece_ms=5000.0, now_ms=1300.0)

    assert clock.piece_time_ms(now_ms=9000.0) == 5000.0
