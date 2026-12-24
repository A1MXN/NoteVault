# NoteVault

A local-first academic document organiser built with Python, PySide6, and SQLite.

## Requirements
- Python 3.10 or newer
- Windows 10/11 recommended

## Setup

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

## Run Tests

```powershell
python -m unittest discover -s tests -v
```

## Progress

### Phase 1 — Foundation, Database & UI
- Dark premium desktop shell with sidebar navigation
- Dashboard statistics backed by SQLite
- Subject creation and removal (5 module records created automatically per subject)
- Local database initialisation (`app_data/notevault.db`)

### Phase 2 — Downloads Folder Scanner
- Configurable Downloads scan folder and subfolder recursion in **Settings**
- Background folder scanning (`scanner.py`) with SHA-256 file hashing and idempotent indexing
- Support for `.pdf`, `.docx`, `.doc`, `.pptx`, `.ppt`, `.xlsx`, `.xls`, `.txt`, `.md`, `.png`, `.jpg`, `.jpeg` (ignoring temp/lock files)
- **Unsorted** and **All documents** views with live filename/path search and status filtering

### Phase 3 — Subject & Module Management
- Master-detail **Subjects & Modules** workspace in `main.py`
- Rename subjects and configure subject-level topic keywords
- Edit each subject's 5 module slots (`M1`–`M5`) with custom names and topic keywords stored in SQLite (`database.py`)
- Live module and document counts per subject/module

## Safety note
- Removing a subject removes its subject/module database records, but does not delete files from disk.
- Phase 2 only indexes discovered files into SQLite (`unsorted`) and never moves or deletes files on disk.
