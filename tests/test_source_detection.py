import pdfplumber

from guitar_tabs.detection import (
    PageSignals,
    SourceType,
    classify_source_type,
    extract_page_signals,
)

FIXTURE_PATH = "tests/fixtures/hikaru_nara_easy.pdf"


def test_detects_guitar_pro_pdf_from_vector_line_clustering_alone():
    # Page 0 of the real fixture has no GPBravura font at all (confirmed by
    # inspection), but still has the vector-drawn 6-line tab staff. Detection
    # must not depend on font presence, since it's absent on most pages.
    with pdfplumber.open(FIXTURE_PATH) as pdf:
        signals = extract_page_signals(pdf.pages[0])

    assert "GPBravura" not in "".join(signals.font_names)
    assert classify_source_type(signals) == SourceType.GUITAR_PRO_PDF


def test_detects_guitar_pro_pdf_on_page_with_gpbravura_font():
    with pdfplumber.open(FIXTURE_PATH) as pdf:
        signals = extract_page_signals(pdf.pages[4])

    assert classify_source_type(signals) == SourceType.GUITAR_PRO_PDF


def test_classifies_ascii_tab_text():
    signals = PageSignals(
        text=(
            "e|---3---0---|\n"
            "B|---0---1---|\n"
            "G|---0---0---|\n"
            "D|---0---2---|\n"
            "A|-------3---|\n"
            "E|-----------|\n"
        ),
        font_names=frozenset({"Courier"}),
        horizontal_line_tops=(),
        has_chars=True,
    )

    assert classify_source_type(signals) == SourceType.ASCII_TEXT


def test_classifies_scanned_image_with_no_text_layer():
    signals = PageSignals(text="", font_names=frozenset(), horizontal_line_tops=(), has_chars=False)

    assert classify_source_type(signals) == SourceType.SCANNED_IMAGE


def test_classifies_unrecognized_when_nothing_matches():
    signals = PageSignals(
        text="Just a paragraph of prose, not tab notation at all.",
        font_names=frozenset({"Helvetica"}),
        horizontal_line_tops=(),
        has_chars=True,
    )

    assert classify_source_type(signals) == SourceType.UNRECOGNIZED
