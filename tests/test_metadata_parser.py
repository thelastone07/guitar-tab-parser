import pdfplumber

from guitar_tabs.metadata_parser import extract_labels_above_system, looks_like_chord_name

FIXTURE_PATH = "tests/fixtures/hikaru_nara_easy.pdf"

# Confirmed by direct inspection: page 0's first tab-staff system.
PAGE0_SYSTEM1_STAFF_TOP = 412.1


def test_looks_like_chord_name_accepts_real_chord_symbols():
    for chord in ["C", "D", "Em", "G/B", "Csus2", "Cmaj9", "Ddim7", "Ab", "F#m"]:
        assert looks_like_chord_name(chord), chord


def test_looks_like_chord_name_rejects_non_chord_text():
    for text in ["Capo", "fret", "Intro", "1", "2", "130", "Hikaru", "="]:
        assert not looks_like_chord_name(text), text


def test_extract_labels_above_system_reads_real_intro_section_and_chords():
    # Confirmed by direct inspection: "Intro" (bold) at top=215.5 and the
    # chord row "Csus2 D G/B Em" (regular font) at top=233.8, both above
    # page 0's first system -- with the song title/credits (much further
    # above, top<=149) correctly excluded from the label band.
    with pdfplumber.open(FIXTURE_PATH) as pdf:
        words = pdf.pages[0].extract_words(extra_attrs=["fontname"])

    chords, sections = extract_labels_above_system(words, PAGE0_SYSTEM1_STAFF_TOP)

    chord_texts = [c.text for c in chords]
    assert chord_texts == ["Csus2", "D", "G/B", "Em"]

    section_texts = [s.text for s in sections]
    assert section_texts == ["Intro"]
