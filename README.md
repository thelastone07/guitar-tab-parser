# Guitar Tab Playback

A desktop app that parses Guitar-Pro-style PDF tab exports and plays them back with a
scrolling playhead synced to the real tempo, so you can practice at a slower speed
without losing track of the timing. No pitch detection, no listening to the guitar —
it's a timing/visual-tracking tool only.

## Features

- Parses Guitar-Pro-style vector PDF exports (coordinate-based, not OCR) into notes,
  measures, tempo, chord names, and section labels
- Scrolling playhead synced to a shared audio-driver clock (not a UI timer)
- Adjustable playback speed (0.25x–1.5x)
- Metronome click
- Loop-section for practicing a difficult passage
- Drag-to-adjust correction UI for when the automatic timing guess is wrong
- Save/reopen a parsed piece without re-parsing the PDF
- Click-to-seek and a Restart button

## Requirements

- Python 3.13 (a virtual environment is recommended)
- Windows (the PyInstaller build documented below targets Windows; the app itself is
  pure Python/Qt and should run on other platforms from source)

## Setup

```powershell
# Create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

## Running from source

```powershell
.venv\Scripts\python.exe -m guitar_tabs.app path\to\file.pdf
```

Omit the path to get a file-picker dialog instead.

## Running the tests

```powershell
.venv\Scripts\python.exe -m pytest tests/
```

## Building a standalone executable

No dev environment needed to run the result:

```powershell
.venv\Scripts\python.exe -m PyInstaller --name guitar-tab-playback --windowed --onedir --noconfirm guitar_tabs/app.py
```

Output lands in `dist/guitar-tab-playback/`. Run it as:

```powershell
dist\guitar-tab-playback\guitar-tab-playback.exe path\to\file.pdf
```

Or just double-click `guitar-tab-playback.exe` — it opens a file picker if no path is
given.

## Project layout

- `guitar_tabs/schema.py` — canonical NoteEvent/Measure/Piece data model
- `guitar_tabs/detection.py` — classifies a PDF page's source type
- `guitar_tabs/coordinate_parser.py` — per-system note/measure/tempo extraction from
  PDF vector coordinates
- `guitar_tabs/metadata_parser.py` — chord-name and section-label extraction
- `guitar_tabs/pdf_pipeline.py` — top-level `parse_pdf()` orchestrator
- `guitar_tabs/timing_model.py` — converts measure/note positions into absolute
  timestamps
- `guitar_tabs/playback_clock.py` — pure play/pause/seek/speed/loop scheduling logic
- `guitar_tabs/audio_clock.py` — the real time source (a sounddevice output stream)
- `guitar_tabs/metronome.py` — click-track generation and scheduling
- `guitar_tabs/persistence.py` — save/reopen a parsed piece as JSON
- `guitar_tabs/app.py` — the PySide6 application

## Known limitations

- Only Guitar-Pro-style vector PDF exports are supported (the confirmed source
  format). Plain ASCII tab text and scanned/OCR pages are not implemented.
- Native Guitar Pro files (`.gp3`/`.gp4`/`.gp5`) aren't parsed directly — PDF export is
  the only supported input.
- Per-note rhythmic duration (e.g. distinguishing an eighth note from a quarter note)
  isn't extracted; notes are positioned proportionally within their measure. Use the
  drag-to-adjust correction UI where this is visibly wrong.
- Technique markers (hammer-ons, pull-offs, slides, bends) aren't detected — they're
  drawn as vector curves in the source format, and investigation found no reliable way
  to classify them (see the docstring in `coordinate_parser.py`).
- Time signature isn't extractable from the source format; a 4/4 default is used
  unless overridden.
