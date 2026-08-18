import numpy as np

from guitar_tabs.metronome import clicks_in_buffer, generate_click_waveform


def test_clicks_in_buffer_finds_a_click_inside_the_range():
    click_times_ms = (0.0, 500.0, 1000.0)

    offsets = clicks_in_buffer(
        click_times_ms,
        buffer_start_piece_ms=400.0,
        buffer_end_piece_ms=600.0,
        samplerate=1000,
        speed=1.0,
    )

    # 500ms click is 100ms into this buffer, at 1x speed -> sample 100.
    assert offsets == [100]


def test_clicks_in_buffer_scales_offset_by_speed():
    click_times_ms = (500.0,)

    # At 0.5x speed, 100ms of piece-time takes 200ms of real time -> sample 200.
    offsets = clicks_in_buffer(
        click_times_ms,
        buffer_start_piece_ms=400.0,
        buffer_end_piece_ms=700.0,
        samplerate=1000,
        speed=0.5,
    )

    assert offsets == [200]


def test_clicks_in_buffer_ignores_clicks_outside_the_range():
    click_times_ms = (0.0, 1000.0)

    offsets = clicks_in_buffer(
        click_times_ms,
        buffer_start_piece_ms=400.0,
        buffer_end_piece_ms=600.0,
        samplerate=1000,
        speed=1.0,
    )

    assert offsets == []


def test_generate_click_waveform_has_expected_length_and_is_not_silent():
    samplerate = 44100
    waveform = generate_click_waveform(samplerate, duration_ms=15.0)

    expected_samples = round(samplerate * 15.0 / 1000.0)
    assert len(waveform) == expected_samples
    assert np.abs(waveform).max() > 0.0
