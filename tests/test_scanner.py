from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from database import get_counts, get_setting, initialise_database, list_documents, set_setting
from scanner import compute_file_hash, format_file_size, is_supported_document, scan_folder


class ScannerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.db_path = self.root / "test_notevault.db"
        self.downloads = self.root / "Downloads"
        self.downloads.mkdir()
        initialise_database(self.db_path)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_supported_and_ignored_files(self) -> None:
        self.assertTrue(is_supported_document(Path("lecture1.pdf")))
        self.assertTrue(is_supported_document(Path("notes.DOCX")))
        self.assertTrue(is_supported_document(Path("slides.pptx")))
        self.assertTrue(is_supported_document(Path("sheet.xlsx")))
        self.assertTrue(is_supported_document(Path("diagram.png")))

        self.assertFalse(is_supported_document(Path("~$lecture1.docx")))
        self.assertFalse(is_supported_document(Path(".hidden.pdf")))
        self.assertFalse(is_supported_document(Path("installer.exe")))
        self.assertFalse(is_supported_document(Path("download.crdownload")))

    def test_scan_folder_indexes_once_and_ignores_temp_files(self) -> None:
        (self.downloads / "calculus_notes.pdf").write_bytes(b"pdf-content")
        (self.downloads / "lab_report.docx").write_bytes(b"docx-content")
        (self.downloads / "~$lab_report.docx").write_bytes(b"lock")
        (self.downloads / "setup.exe").write_bytes(b"binary")

        sub = self.downloads / "nested"
        sub.mkdir()
        (sub / "nested_slides.pptx").write_bytes(b"pptx-content")

        first = scan_folder(self.downloads, recursive=False, db_path=self.db_path)
        self.assertEqual(first.added_count, 2)
        self.assertEqual(first.skipped_existing, 0)
        self.assertEqual(first.ignored_count, 2)
        self.assertEqual(first.errors, [])

        counts = get_counts(self.db_path)
        self.assertEqual(counts["documents"], 2)
        self.assertEqual(counts["unsorted"], 2)
        self.assertEqual(counts["sorted"], 0)

        # Re-scanning the same folder must not duplicate rows.
        second = scan_folder(self.downloads, recursive=False, db_path=self.db_path)
        self.assertEqual(second.added_count, 0)
        self.assertEqual(second.skipped_existing, 2)

        # Recursive scan picks up the nested presentation.
        third = scan_folder(self.downloads, recursive=True, db_path=self.db_path)
        self.assertEqual(third.added_count, 1)
        self.assertEqual(third.skipped_existing, 2)

        docs = list_documents(status_filter="unsorted", search_query="calculus", db_path=self.db_path)
        self.assertEqual(len(docs), 1)
        self.assertEqual(
            docs[0]["file_hash"],
            compute_file_hash(self.downloads / "calculus_notes.pdf"),
        )

    def test_scan_missing_folder_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            scan_folder(self.root / "missing", db_path=self.db_path)

    def test_settings_and_size_formatting(self) -> None:
        set_setting("scan_folder", str(self.downloads), db_path=self.db_path)
        self.assertEqual(get_setting("scan_folder", db_path=self.db_path), str(self.downloads))
        self.assertEqual(format_file_size(512), "512 B")
        self.assertEqual(format_file_size(2048), "2.0 KB")


if __name__ == "__main__":
    unittest.main()
