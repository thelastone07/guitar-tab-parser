from guitar_tabs.audio_clock import frames_to_ms


def test_frames_to_ms_at_44100_samplerate():
    assert frames_to_ms(frame_count=44100, samplerate=44100) == 1000.0
    assert frames_to_ms(frame_count=22050, samplerate=44100) == 500.0


def test_frames_to_ms_at_zero_frames():
    assert frames_to_ms(frame_count=0, samplerate=44100) == 0.0
