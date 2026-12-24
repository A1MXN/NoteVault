from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from database import DB_PATH, get_connection, initialise_database

SUPPORTED_EXTENSIONS: frozenset[str] = frozenset({
    ".pdf",
    ".docx",
    ".doc",
    ".pptx",
    ".ppt",
    ".xlsx",
    ".xls",
    ".txt",
    ".md",
    ".png",
    ".jpg",
    ".jpeg",
})

IGNORED_TEMP_EXTENSIONS: frozenset[str] = frozenset({
    ".tmp",
    ".crdownload",
    ".part",
    ".partial",
    ".download",
})

HASH_CHUNK_SIZE = 65536


@dataclass
class ScanResult:
    folder: Path
    scanned_files: int = 0
    added_count: int = 0
    skipped_existing: int = 0
    ignored_count: int = 0
    errors: list[str] = field(default_factory=list)


def is_supported_document(path: Path) -> bool:
    """Return True if path is a supported academic document and not a temp/hidden file."""
    name = path.name
    if not name or name.startswith("~$") or name.startswith("."):
        return False
    ext = path.suffix.lower()
    if ext in IGNORED_TEMP_EXTENSIONS:
        return False
    return ext in SUPPORTED_EXTENSIONS


def compute_file_hash(path: Path) -> str:
    """Compute SHA-256 hash of a file using chunked reads."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(HASH_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def format_file_size(size_bytes: int | None) -> str:
    """Format byte count into a readable string."""
    if not size_bytes or size_bytes < 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB")
    value = float(size_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{int(value)} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{size_bytes} B"


def scan_folder(
    folder_path: str | Path,
    recursive: bool = False,
    db_path: Path = DB_PATH,
) -> ScanResult:
    """Scan a folder for supported documents and index new files as unsorted."""
    target = Path(folder_path).expanduser()
    if not target.exists():
        raise FileNotFoundError(f"Scan folder does not exist: {target}")
    if not target.is_dir():
        raise NotADirectoryError(f"Scan path is not a directory: {target}")

    initialise_database(db_path)
    result = ScanResult(folder=target)

    entries = target.rglob("*") if recursive else target.iterdir()
    candidate_files = [entry for entry in entries if entry.is_file()]

    with get_connection(db_path) as conn:
        existing_paths = {
            row[0] for row in conn.execute("SELECT current_path FROM documents").fetchall()
        }

        new_records: list[tuple[str, str, str, str, int, str]] = []
        for file_path in candidate_files:
            result.scanned_files += 1
            if not is_supported_document(file_path):
                result.ignored_count += 1
                continue

            resolved_str = str(file_path.resolve())
            if resolved_str in existing_paths:
                result.skipped_existing += 1
                continue

            try:
                stat = file_path.stat()
                file_hash = compute_file_hash(file_path)
                new_records.append((
                    file_path.name,
                    resolved_str,
                    "unsorted",
                    file_hash,
                    stat.st_size,
                    file_path.suffix.lower(),
                ))
                existing_paths.add(resolved_str)
            except OSError as exc:
                result.errors.append(f"{file_path.name}: {exc}")

        if new_records:
            conn.executemany(
                """
                INSERT INTO documents (
                    original_name, current_path, status, file_hash, file_size, file_ext
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                new_records,
            )
            result.added_count = len(new_records)

    return result
