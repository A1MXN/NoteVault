from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from database import (
    create_subject,
    delete_subject,
    get_connection,
    get_subject,
    initialise_database,
    list_modules,
    list_subjects,
    update_module,
    update_subject,
)


class SubjectModuleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_subjects.db"
        initialise_database(self.db_path)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_create_subject_creates_five_modules(self) -> None:
        sid = create_subject("Operating Systems", "kernel, scheduling, memory", db_path=self.db_path)
        subj = get_subject(sid, db_path=self.db_path)
        self.assertIsNotNone(subj)
        self.assertEqual(subj["name"], "Operating Systems")
        self.assertEqual(subj["keywords"], "kernel, scheduling, memory")

        modules = list_modules(sid, db_path=self.db_path)
        self.assertEqual(len(modules), 5)
        self.assertEqual([m["module_number"] for m in modules], [1, 2, 3, 4, 5])
        self.assertEqual([m["name"] for m in modules], [f"Module {n}" for n in range(1, 6)])

    def test_duplicate_subject_name_case_insensitive_raises(self) -> None:
        create_subject("Algorithms", db_path=self.db_path)
        with self.assertRaises(sqlite3.IntegrityError):
            create_subject("algorithms", db_path=self.db_path)

    def test_update_subject_and_module(self) -> None:
        sid = create_subject("Math", db_path=self.db_path)
        update_subject(sid, "Applied Mathematics", "calculus, linear algebra", db_path=self.db_path)

        modules = list_modules(sid, db_path=self.db_path)
        update_module(int(modules[0]["id"]), "Differential Calculus", "derivatives, limits", db_path=self.db_path)

        subjects = list_subjects(db_path=self.db_path)
        self.assertEqual(len(subjects), 1)
        self.assertEqual(subjects[0]["name"], "Applied Mathematics")
        self.assertEqual(subjects[0]["module_count"], 5)

        updated_modules = list_modules(sid, db_path=self.db_path)
        self.assertEqual(updated_modules[0]["name"], "Differential Calculus")
        self.assertEqual(updated_modules[0]["keywords"], "derivatives, limits")

    def test_delete_subject_preserves_documents(self) -> None:
        sid = create_subject("Physics", db_path=self.db_path)
        modules = list_modules(sid, db_path=self.db_path)
        mid = int(modules[0]["id"])

        with get_connection(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO documents(original_name, current_path, subject_id, module_id, status)
                VALUES (?, ?, ?, ?, ?)
                """,
                ("mechanics.pdf", "C:/tmp/mechanics.pdf", sid, mid, "sorted"),
            )

        delete_subject(sid, db_path=self.db_path)
        self.assertIsNone(get_subject(sid, db_path=self.db_path))
        self.assertEqual(list_modules(sid, db_path=self.db_path), [])

        with get_connection(self.db_path) as conn:
            row = conn.execute("SELECT subject_id, module_id FROM documents").fetchone()
            self.assertEqual(row, (None, None))


if __name__ == "__main__":
    unittest.main()
