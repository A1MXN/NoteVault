# NoteVault — Phase 1

A local-first academic document organiser built with Python, PySide6 and SQLite.

## Requirements
- Python 3.10 or newer
- Windows 10/11 recommended for the first build

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python main.py
```

## Included in Phase 1
- Dark premium desktop shell
- Sidebar navigation
- Dashboard statistics backed by SQLite
- Subject creation and removal
- Five module records created automatically per subject
- Local database initialisation

## Database location
`app_data/notevault.db`

## Safety note
Removing a subject removes its subject/module database records, but does not delete files from disk.
File scanning, classification and moving are intentionally deferred to later phases.
