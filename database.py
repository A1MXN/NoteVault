from __future__ import annotations

from contextlib import contextmanager
import sqlite3
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "app_data"
DB_PATH = DATA_DIR / "notevault.db"

DEFAULT_DOWNLOADS_DIR = str(Path.home() / "Downloads")


@contextmanager
def get_connection(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def initialise_database(db_path: Path = DB_PATH) -> None:
    """Create the local database and core tables if they do not exist."""
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with get_connection(db_path) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                keywords TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS modules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_id INTEGER NOT NULL,
                module_number INTEGER NOT NULL CHECK(module_number BETWEEN 1 AND 5),
                name TEXT NOT NULL,
                keywords TEXT NOT NULL DEFAULT '',
                FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE CASCADE,
                UNIQUE(subject_id, module_number)
            );

            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_name TEXT NOT NULL,
                current_path TEXT NOT NULL UNIQUE,
                subject_id INTEGER,
                module_id INTEGER,
                status TEXT NOT NULL DEFAULT 'unsorted'
                    CHECK(status IN ('sorted', 'unsorted', 'processing', 'error')),
                file_hash TEXT,
                file_size INTEGER DEFAULT 0,
                file_ext TEXT DEFAULT '',
                added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(subject_id) REFERENCES subjects(id) ON DELETE SET NULL,
                FOREIGN KEY(module_id) REFERENCES modules(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS file_operations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER,
                source_path TEXT NOT NULL,
                destination_path TEXT NOT NULL,
                operation TEXT NOT NULL,
                completed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(document_id) REFERENCES documents(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
            CREATE INDEX IF NOT EXISTS idx_documents_subject ON documents(subject_id);
            CREATE INDEX IF NOT EXISTS idx_documents_hash ON documents(file_hash);
        """)

        # Migrate older Phase 1/2 databases that lack newer columns.
        doc_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(documents)").fetchall()
        }
        if "file_size" not in doc_cols:
            conn.execute("ALTER TABLE documents ADD COLUMN file_size INTEGER DEFAULT 0")
        if "file_ext" not in doc_cols:
            conn.execute("ALTER TABLE documents ADD COLUMN file_ext TEXT DEFAULT ''")

        subject_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(subjects)").fetchall()
        }
        if "keywords" not in subject_cols:
            conn.execute("ALTER TABLE subjects ADD COLUMN keywords TEXT NOT NULL DEFAULT ''")

        module_cols = {
            row[1] for row in conn.execute("PRAGMA table_info(modules)").fetchall()
        }
        if "keywords" not in module_cols:
            conn.execute("ALTER TABLE modules ADD COLUMN keywords TEXT NOT NULL DEFAULT ''")

        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
            ("scan_folder", DEFAULT_DOWNLOADS_DIR),
        )
        conn.execute(
            "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
            ("scan_recursive", "0"),
        )


def get_setting(key: str, default: str = "", db_path: Path = DB_PATH) -> str:
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default


def set_setting(key: str, value: str, db_path: Path = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def get_counts(db_path: Path = DB_PATH) -> dict[str, int]:
    with get_connection(db_path) as conn:
        subjects = conn.execute("SELECT COUNT(*) FROM subjects").fetchone()[0]
        documents = conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        sorted_files = conn.execute(
            "SELECT COUNT(*) FROM documents WHERE status = 'sorted'"
        ).fetchone()[0]
        unsorted_files = conn.execute(
            "SELECT COUNT(*) FROM documents WHERE status = 'unsorted'"
        ).fetchone()[0]
    return {
        "subjects": subjects,
        "documents": documents,
        "sorted": sorted_files,
        "unsorted": unsorted_files,
    }


def list_documents(
    status_filter: str | None = None,
    search_query: str = "",
    db_path: Path = DB_PATH,
) -> list[dict[str, object]]:
    query = """
        SELECT
            d.id,
            d.original_name,
            d.current_path,
            d.status,
            d.file_size,
            d.file_ext,
            d.file_hash,
            d.added_at,
            s.name AS subject_name,
            m.module_number AS module_number
        FROM documents d
        LEFT JOIN subjects s ON d.subject_id = s.id
        LEFT JOIN modules m ON d.module_id = m.id
        WHERE 1 = 1
    """
    params: list[object] = []

    if status_filter and status_filter != "all":
        query += " AND d.status = ?"
        params.append(status_filter)

    cleaned_search = search_query.strip()
    if cleaned_search:
        query += " AND (d.original_name LIKE ? OR d.current_path LIKE ?)"
        like = f"%{cleaned_search}%"
        params.extend([like, like])

    query += " ORDER BY d.added_at DESC, d.id DESC"

    with get_connection(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]


def create_subject(name: str, keywords: str = "", db_path: Path = DB_PATH) -> int:
    """Create a subject and automatically initialise its 5 module slots."""
    cleaned_name = name.strip()
    if not cleaned_name:
        raise ValueError("Subject name cannot be empty.")
    cleaned_keywords = keywords.strip()

    with get_connection(db_path) as conn:
        cursor = conn.execute(
            "INSERT INTO subjects(name, keywords) VALUES (?, ?)",
            (cleaned_name, cleaned_keywords),
        )
        subject_id = int(cursor.lastrowid)
        conn.executemany(
            "INSERT INTO modules(subject_id, module_number, name, keywords) VALUES (?, ?, ?, ?)",
            [(subject_id, n, f"Module {n}", "") for n in range(1, 6)],
        )
        return subject_id


def list_subjects(db_path: Path = DB_PATH) -> list[dict[str, object]]:
    """Return all subjects ordered alphabetically along with module and document counts."""
    query = """
        SELECT
            s.id,
            s.name,
            s.keywords,
            s.created_at,
            COUNT(DISTINCT m.id) AS module_count,
            COUNT(DISTINCT d.id) AS doc_count
        FROM subjects s
        LEFT JOIN modules m ON m.subject_id = s.id
        LEFT JOIN documents d ON d.subject_id = s.id
        GROUP BY s.id
        ORDER BY s.name COLLATE NOCASE
    """
    with get_connection(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query).fetchall()
        return [dict(row) for row in rows]


def get_subject(subject_id: int, db_path: Path = DB_PATH) -> dict[str, object] | None:
    """Return a single subject by ID, or None if it does not exist."""
    with get_connection(db_path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT id, name, keywords, created_at FROM subjects WHERE id = ?",
            (subject_id,),
        ).fetchone()
        return dict(row) if row else None


def update_subject(
    subject_id: int,
    name: str,
    keywords: str = "",
    db_path: Path = DB_PATH,
) -> None:
    """Rename a subject and update its classification keywords."""
    cleaned_name = name.strip()
    if not cleaned_name:
        raise ValueError("Subject name cannot be empty.")
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE subjects SET name = ?, keywords = ? WHERE id = ?",
            (cleaned_name, keywords.strip(), subject_id),
        )


def delete_subject(subject_id: int, db_path: Path = DB_PATH) -> None:
    """Delete a subject and its module records without touching files on disk."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))


def list_modules(subject_id: int, db_path: Path = DB_PATH) -> list[dict[str, object]]:
    """Return the modules (1..5) for a subject with document counts."""
    query = """
        SELECT
            m.id,
            m.subject_id,
            m.module_number,
            m.name,
            m.keywords,
            COUNT(d.id) AS doc_count
        FROM modules m
        LEFT JOIN documents d ON d.module_id = m.id
        WHERE m.subject_id = ?
        GROUP BY m.id
        ORDER BY m.module_number ASC
    """
    with get_connection(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(query, (subject_id,)).fetchall()
        return [dict(row) for row in rows]


def update_module(
    module_id: int,
    name: str,
    keywords: str = "",
    db_path: Path = DB_PATH,
) -> None:
    """Update a module's display name and topic keywords."""
    cleaned_name = name.strip()
    if not cleaned_name:
        raise ValueError("Module name cannot be empty.")
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE modules SET name = ?, keywords = ? WHERE id = ?",
            (cleaned_name, keywords.strip(), module_id),
        )
