"""Top-level orchestration: PDF path -> Piece.

Wires together detection.py (which page/system is a tab staff) and
coordinate_parser.py (per-system note/measure/tempo extraction) into one
entry point. Pages not classified as a Guitar-Pro-style vector export are
skipped -- routing those to the ASCII/native/manual-entry parsers is a
separate, not-yet-built concern.
"""

from __future__ import annotations

import bisect
from pathlib import Path

import pdfplumber

from guitar_tabs.coordinate_parser import (
    collapse_close_boundaries,
    extract_note_events_for_system,
    find_measure_boundaries,
    find_tab_staff_systems,
    find_tempo_markings,
    group_notes_into_measures,
)
from guitar_tabs.detection import SourceType, classify_source_type, extract_page_signals
from guitar_tabs.metadata_parser import extract_labels_above_system
from guitar_tabs.schema import (
    CURRENT_SCHEMA_VERSION,
    Measure,
    Piece,
    TempoMarker,
    TimeSignatureMarker,
)

PARSER_VERSION = "0.1.0"

# How far above/below a system's staff lines to gather characters from, so
# fret digits (offset ~5pt above their line) and muted-string markers are
# included without pulling in the next system's content.
CHAR_Y_MARGIN = 10.0

# Barlines closer together than this are a double barline (one boundary),
# not two separate measure ends -- see collapse_close_boundaries.
MIN_BARLINE_GAP = 10.0


def parse_pdf(path: str, title: str | None = None) -> Piece:
    resolved_title = title or Path(path).stem
    all_measures: list[Measure] = []
    tempo_markers: list[TempoMarker] = []
    chord_names: list[tuple[int, str]] = []
    sections: list[tuple[int, str]] = []

    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            signals = extract_page_signals(page)
            if classify_source_type(signals) != SourceType.GUITAR_PRO_PDF:
                continue

            systems = find_tab_staff_systems(signals.horizontal_line_tops)
            page_tempo_readings = find_tempo_markings(page.chars)
            page_words = page.extract_words(extra_attrs=["fontname"])
            system_starts: list[tuple[float, int]] = []

            for staff_tops in systems:
                staff_top, staff_bottom = staff_tops[0], staff_tops[-1]
                base_index = len(all_measures)
                system_starts.append((staff_top, base_index))

                nearby_chars = [
                    c
                    for c in page.chars
                    if staff_top - CHAR_Y_MARGIN <= c["top"] <= staff_bottom + CHAR_Y_MARGIN
                ]
                notes = extract_note_events_for_system(nearby_chars, staff_tops)

                boundaries = find_measure_boundaries(page.rects, staff_top, staff_bottom)
                boundaries = collapse_close_boundaries(boundaries, MIN_BARLINE_GAP)

                for measure in group_notes_into_measures(list(notes), boundaries):
                    all_measures.append(
                        Measure(
                            index=base_index + measure.index,
                            notes=measure.notes,
                            is_pickup=measure.is_pickup,
                            beat_count_override=measure.beat_count_override,
                        )
                    )

                chord_readings, section_readings = extract_labels_above_system(page_words, staff_top)
                sorted_boundaries = sorted(boundaries)
                for reading in chord_readings:
                    local_index = bisect.bisect_left(sorted_boundaries, reading.x0)
                    chord_names.append((base_index + local_index, reading.text))
                for reading in section_readings:
                    sections.append((base_index, reading.text))

            for reading in page_tempo_readings:
                target_measure = _measure_index_after(reading.top, system_starts)
                if target_measure is not None:
                    tempo_markers.append(TempoMarker(measure_index=target_measure, bpm=reading.bpm))

    return Piece(
        schema_version=CURRENT_SCHEMA_VERSION,
        source_parser="pdf_coordinate",
        parser_version=PARSER_VERSION,
        title=resolved_title,
        measures=tuple(all_measures),
        tempo_markers=tuple(tempo_markers),
        time_signature_markers=(TimeSignatureMarker(measure_index=0, numerator=4, denominator=4),),
        chord_names=tuple(chord_names),
        sections=tuple(sections),
    )


def _measure_index_after(reading_top: float, system_starts: list[tuple[float, int]]) -> int | None:
    """The base measure index of the first system positioned below a
    reading (smaller `top` = higher up the page = earlier)."""
    for staff_top, base_index in system_starts:
        if staff_top > reading_top:
            return base_index
    return None
