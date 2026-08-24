r"""Minimal playback window: scrolling playhead over the parsed piece's timed
notes, driven by AudioClock + PlaybackClock (a single shared clock for both
the visual playhead and the optional metronome click).

GUI/audio code has no meaningful pytest coverage -- it's verified by
actually running the app. The logic it depends on (PlaybackClock,
compute_timed_notes, frames_to_ms) is unit tested separately.

To build a standalone executable (no dev environment/venv needed to run it):
    .venv\Scripts\python.exe -m PyInstaller --name guitar-tab-playback \
        --windowed --onedir --noconfirm guitar_tabs/app.py
Output lands in dist/guitar-tab-playback/. Run it as:
    dist\guitar-tab-playback\guitar-tab-playback.exe path\to\file.pdf
Verified working (PyInstaller 6.22.2): window opens, PDF parses, notes
render, and all controls (Play, speed, Metronome, Loop, Save) function.
sounddevice and pdfminer (pdfplumber's dependency) both have hooks bundled
in pyinstaller-hooks-contrib, already a project dependency -- no extra
--collect-data flags were needed.
"""

from __future__ import annotations

import argparse
import dataclasses
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFileDialog,
    QGraphicsItem,
    QGraphicsLineItem,
    QGraphicsScene,
    QGraphicsTextItem,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from guitar_tabs.audio_clock import AudioClock
from guitar_tabs.pdf_pipeline import PARSER_VERSION, parse_pdf
from guitar_tabs.persistence import is_stale, load_piece, save_piece
from guitar_tabs.playback_clock import PlaybackClock
from guitar_tabs.timing_model import (
    compute_click_times_ms,
    compute_timed_notes,
    measure_time_bounds_ms,
)

PIXELS_PER_MS = 0.15
STRING_ROW_HEIGHT = 24
UI_REFRESH_MS = 16  # ~60fps redraw of the playhead; not the timing source
MANUALLY_CORRECTED_COLOR = QColor("darkorange")
CHORD_LABEL_Y = -22
SECTION_LABEL_Y = -44


class DraggableNoteItem(QGraphicsTextItem):
    """A rendered note the user can drag horizontally to correct its
    timing (plan 4.4's per-note manual nudge). Vertical movement is locked
    -- string assignment isn't something dragging should change."""

    def __init__(self, text: str, measure_index: int, note, string_row_y: float, window: "PlaybackWindow"):
        super().__init__()
        # A white background so the number visually breaks the string line
        # it sits on, instead of floating below it (matches real tab).
        self.setHtml(f'<span style="background-color: white;">{text}</span>')
        self.measure_index = measure_index
        self.note = note
        # Center the text vertically on its string line rather than
        # dropping its top-left corner there.
        self.fixed_y = string_row_y - self.boundingRect().height() / 2
        self.window = window
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges)

    def itemChange(self, change, value):
        if change == QGraphicsItem.GraphicsItemChange.ItemPositionChange:
            value.setY(self.fixed_y)
        return super().itemChange(change, value)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        new_start_ms = max(0.0, self.pos().x() / PIXELS_PER_MS)
        self.window.apply_manual_timing_override(self.measure_index, self.note, new_start_ms)


class SeekableView(QGraphicsView):
    """Clicking anywhere that isn't a note (a string line, or empty space)
    seeks the playhead there. Clicking a note is left alone so dragging it
    still works."""

    def __init__(self, scene, window: "PlaybackWindow"):
        super().__init__(scene)
        self.window = window

    def mousePressEvent(self, event) -> None:
        clicked_item = self.itemAt(event.pos())
        if not isinstance(clicked_item, DraggableNoteItem):
            scene_pos = self.mapToScene(event.pos())
            self.window.seek_to_x(scene_pos.x())
        super().mousePressEvent(event)


class PlaybackWindow(QMainWindow):
    def __init__(self, piece, save_path: str | None = None):
        super().__init__()
        self.setWindowTitle(f"Guitar Tab Playback — {piece.title}")

        self.piece = piece
        self.save_path = save_path
        self.timed_notes = compute_timed_notes(piece)
        self.playback_clock = PlaybackClock()
        self.audio_clock = AudioClock(
            playback_clock=self.playback_clock,
            click_times_ms=compute_click_times_ms(piece),
        )

        self.scene = QGraphicsScene()
        self._render_string_lines()
        self._render_barlines()
        self._render_labels()
        self._render_notes()

        self.view = SeekableView(self.scene, self)

        self.playhead = QGraphicsLineItem(0, 0, 0, 6 * STRING_ROW_HEIGHT)
        self.playhead.setPen(QPen(QColor("red"), 2))
        self.scene.addItem(self.playhead)

        self.play_button = QPushButton("Play")
        self.play_button.clicked.connect(self._toggle_play)

        self.restart_button = QPushButton("⏮ Restart")
        self.restart_button.clicked.connect(self._restart)

        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(25, 150)  # 0.25x-1.50x, plan section 4.4
        self.speed_slider.setValue(100)
        self.speed_slider.valueChanged.connect(self._on_speed_changed)
        self.speed_label = QLabel("1.00x")

        self.metronome_checkbox = QCheckBox("Metronome")
        self.metronome_checkbox.toggled.connect(self._on_metronome_toggled)

        self.save_button = QPushButton("Save")
        self.save_button.clicked.connect(self._on_save_clicked)

        last_measure_index = max((m.index for m in piece.measures), default=0)
        self.loop_checkbox = QCheckBox("Loop")
        self.loop_checkbox.toggled.connect(self._on_loop_changed)
        self.loop_start_spinbox = QSpinBox()
        self.loop_start_spinbox.setRange(0, last_measure_index)
        self.loop_start_spinbox.valueChanged.connect(self._on_loop_changed)
        self.loop_end_spinbox = QSpinBox()
        self.loop_end_spinbox.setRange(0, last_measure_index)
        self.loop_end_spinbox.setValue(last_measure_index)
        self.loop_end_spinbox.valueChanged.connect(self._on_loop_changed)

        controls = QHBoxLayout()
        controls.addWidget(self.restart_button)
        controls.addWidget(self.play_button)
        controls.addWidget(self.speed_slider)
        controls.addWidget(self.speed_label)
        controls.addWidget(self.metronome_checkbox)
        controls.addWidget(self.loop_checkbox)
        controls.addWidget(QLabel("measures"))
        controls.addWidget(self.loop_start_spinbox)
        controls.addWidget(QLabel("to"))
        controls.addWidget(self.loop_end_spinbox)
        controls.addWidget(self.save_button)
        controls.addStretch()

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(controls)
        layout.addWidget(self.view)
        self.setCentralWidget(central)

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self._on_tick)
        self.refresh_timer.start(UI_REFRESH_MS)

        self.audio_clock.start()

    def _render_string_lines(self) -> None:
        last_measure_index = max((m.index for m in self.piece.measures), default=0)
        _, total_ms = measure_time_bounds_ms(self.piece, last_measure_index)
        total_width = total_ms * PIXELS_PER_MS + 100  # margin past the last measure
        for string in range(6):
            y = string * STRING_ROW_HEIGHT
            line = QGraphicsLineItem(0, y, total_width, y)
            line.setPen(QPen(QColor("lightgray"), 1))
            self.scene.addItem(line)

    def _render_barlines(self) -> None:
        for measure in self.piece.measures:
            _, end_ms = measure_time_bounds_ms(self.piece, measure.index)
            x = end_ms * PIXELS_PER_MS
            line = QGraphicsLineItem(x, 0, x, 6 * STRING_ROW_HEIGHT)
            line.setPen(QPen(QColor("black"), 1))
            self.scene.addItem(line)

    def _render_labels(self) -> None:
        # Multiple chords can share a measure (a wide measure with several
        # chord changes) -- spread them across the measure's span instead of
        # stacking them all at its start.
        by_measure: dict[int, list[str]] = {}
        for measure_index, text in self.piece.chord_names:
            by_measure.setdefault(measure_index, []).append(text)

        for measure_index, texts in by_measure.items():
            start_ms, end_ms = measure_time_bounds_ms(self.piece, measure_index)
            for i, text in enumerate(texts):
                x = start_ms + i * (end_ms - start_ms) / len(texts)
                item = QGraphicsTextItem(text)
                item.setPos(x * PIXELS_PER_MS, CHORD_LABEL_Y)
                self.scene.addItem(item)

        for measure_index, text in self.piece.sections:
            x, _ = measure_time_bounds_ms(self.piece, measure_index)
            item = QGraphicsTextItem(text)
            font = item.font()
            font.setBold(True)
            item.setFont(font)
            item.setDefaultTextColor(QColor("darkblue"))
            item.setPos(x * PIXELS_PER_MS, SECTION_LABEL_Y)
            self.scene.addItem(item)

    def _render_notes(self) -> None:
        for item in getattr(self, "note_items", []):
            self.scene.removeItem(item)
        self.note_items = []

        for timed_note in self.timed_notes:
            x = timed_note.start_ms * PIXELS_PER_MS
            string = timed_note.note.string or 1
            y = (string - 1) * STRING_ROW_HEIGHT
            text = "X" if timed_note.note.fret is None else str(timed_note.note.fret)
            item = DraggableNoteItem(text, timed_note.measure_index, timed_note.note, y, self)
            if timed_note.note.timestamp_override_ms is not None:
                item.setDefaultTextColor(MANUALLY_CORRECTED_COLOR)
            item.setPos(x, item.fixed_y)
            self.scene.addItem(item)
            self.note_items.append(item)

    def apply_manual_timing_override(self, measure_index: int, old_note, new_start_ms: float) -> None:
        measure = self.piece.measures[measure_index]
        new_notes = tuple(
            dataclasses.replace(n, timestamp_override_ms=new_start_ms) if n is old_note else n
            for n in measure.notes
        )
        new_measure = dataclasses.replace(measure, notes=new_notes)
        new_measures = tuple(
            new_measure if m.index == measure_index else m for m in self.piece.measures
        )
        self.piece = dataclasses.replace(self.piece, measures=new_measures)
        self.timed_notes = compute_timed_notes(self.piece)
        self._render_notes()

    def _toggle_play(self) -> None:
        now = self.audio_clock.now_ms()
        if self.playback_clock.is_running:
            self.playback_clock.pause(now)
            self.play_button.setText("Play")
        else:
            self.playback_clock.play(now)
            self.play_button.setText("Pause")

    def _on_speed_changed(self, slider_value: int) -> None:
        speed = slider_value / 100.0
        self.speed_label.setText(f"{speed:.2f}x")
        self.playback_clock.set_speed(speed, self.audio_clock.now_ms())

    def _on_metronome_toggled(self, checked: bool) -> None:
        self.audio_clock.metronome_enabled = checked

    def _restart(self) -> None:
        self.seek_to_x(0.0)

    def seek_to_x(self, x: float) -> None:
        piece_ms = max(0.0, x / PIXELS_PER_MS)
        self.playback_clock.seek(piece_ms, self.audio_clock.now_ms())
        self._on_tick()

    def _on_save_clicked(self) -> None:
        if self.save_path is None:
            return
        save_piece(self.piece, self.save_path)

    def _on_loop_changed(self) -> None:
        if not self.loop_checkbox.isChecked():
            self.playback_clock.set_loop(None, None)
            return
        start_index = min(self.loop_start_spinbox.value(), self.loop_end_spinbox.value())
        end_index = max(self.loop_start_spinbox.value(), self.loop_end_spinbox.value())
        start_ms, _ = measure_time_bounds_ms(self.piece, start_index)
        _, end_ms = measure_time_bounds_ms(self.piece, end_index)
        self.playback_clock.set_loop(start_ms, end_ms)

    def _on_tick(self) -> None:
        piece_ms = self.playback_clock.piece_time_ms(self.audio_clock.now_ms())
        x = piece_ms * PIXELS_PER_MS
        self.playhead.setLine(x, 0, x, 6 * STRING_ROW_HEIGHT)
        self.view.centerOn(x, 3 * STRING_ROW_HEIGHT)


def main() -> None:
    # pdf_path is optional: double-clicking the packaged exe (no command
    # line) must not crash. A --windowed PyInstaller build has no console to
    # show an argparse error or a print() on, so a required-argument error
    # there is silent -- the window just never appears. A file-picker
    # fallback is what makes double-click-to-run actually work.
    parser = argparse.ArgumentParser(description="Play back a parsed guitar tab PDF.")
    parser.add_argument("pdf_path", nargs="?", default=None)
    args = parser.parse_args()

    app = QApplication(sys.argv)

    pdf_path = args.pdf_path
    if pdf_path is None:
        pdf_path, _ = QFileDialog.getOpenFileName(
            None, "Open Guitar Tab PDF", "", "PDF files (*.pdf)"
        )
        if not pdf_path:
            return  # user cancelled the picker

    save_path = str(Path(pdf_path).with_suffix(".guitartab.json"))

    if Path(save_path).exists():
        piece = load_piece(save_path)
        if is_stale(piece, PARSER_VERSION):
            QMessageBox.information(
                None,
                "Older parser version",
                f"This piece was parsed with an older version "
                f"({piece.parser_version} vs {PARSER_VERSION}).\n\n"
                f"Delete {save_path} and reopen to re-import with the current parser.",
            )
    else:
        try:
            piece = parse_pdf(pdf_path)
        except Exception as exc:  # noqa: BLE001 -- must not crash silently in a windowed build
            QMessageBox.critical(None, "Could not open file", f"Failed to parse {pdf_path}:\n\n{exc}")
            return

    window = PlaybackWindow(piece, save_path=save_path)
    window.resize(1000, 300)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
