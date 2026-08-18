from guitar_tabs.pdf_pipeline import parse_pdf
from guitar_tabs.schema import CURRENT_SCHEMA_VERSION

FIXTURE_PATH = "tests/fixtures/hikaru_nara_easy.pdf"


def test_parse_pdf_produces_a_piece_with_the_real_130_bpm_tempo_marker():
    piece = parse_pdf(FIXTURE_PATH)

    assert piece.schema_version == CURRENT_SCHEMA_VERSION
    assert piece.source_parser == "pdf_coordinate"
    assert len(piece.tempo_markers) == 1
    assert piece.tempo_markers[0].bpm == 130.0
    assert piece.tempo_markers[0].measure_index == 0


def test_parse_pdf_produces_measures_with_globally_increasing_indices():
    piece = parse_pdf(FIXTURE_PATH)

    indices = [m.index for m in piece.measures]

    assert indices == list(range(len(piece.measures)))
    assert len(piece.measures) > 20  # 9 pages, 3-4 systems each


def test_parse_pdf_reproduces_the_known_five_note_chord_at_the_first_measure():
    # The real five-note chord (strings 1-5, frets 3,3,0,0,3, a Csus2
    # voicing) confirmed earlier at page 0 system 1's first played measure.
    # This chord shape recurs throughout the song (it's the main chorus
    # chord), so this checks the specific known measure, not global
    # uniqueness.
    piece = parse_pdf(FIXTURE_PATH)

    first_played_measure = next(m for m in piece.measures if m.notes)
    chord = {(n.string, n.fret) for n in first_played_measure.notes}

    assert chord >= {(1, 3), (2, 3), (3, 0), (4, 0), (5, 3)}


def test_parse_pdf_uses_the_filename_as_title_by_default():
    piece = parse_pdf(FIXTURE_PATH)

    assert piece.title == "hikaru_nara_easy"


def test_parse_pdf_extracts_the_real_intro_section_and_chord_names():
    piece = parse_pdf(FIXTURE_PATH)

    section_texts = [text for _, text in piece.sections]
    assert "Intro" in section_texts

    chord_texts = [text for _, text in piece.chord_names]
    assert "Csus2" in chord_texts
    assert "Em" in chord_texts
