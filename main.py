from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QMainWindow, QPushButton,
    QStackedWidget, QVBoxLayout, QWidget, QGridLayout, QLineEdit,
    QMessageBox
)

APP_NAME = "NoteVault"
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "app_data"
DB_PATH = DATA_DIR / "notevault.db"


def initialise_database() -> None:
    """Create the local database and core tables if they do not exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS subjects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL COLLATE NOCASE UNIQUE,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS modules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                subject_id INTEGER NOT NULL,
                module_number INTEGER NOT NULL CHECK(module_number BETWEEN 1 AND 5),
                name TEXT NOT NULL,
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

            CREATE INDEX IF NOT EXISTS idx_documents_status ON documents(status);
            CREATE INDEX IF NOT EXISTS idx_documents_subject ON documents(subject_id);
        """)


def get_counts() -> dict[str, int]:
    with sqlite3.connect(DB_PATH) as conn:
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


class StatCard(QFrame):
    def __init__(self, title: str, value: str, accent: str):
        super().__init__()
        self.setObjectName("StatCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)

        top = QLabel(title.upper())
        top.setObjectName("CardEyebrow")
        number = QLabel(value)
        number.setObjectName("CardValue")
        number.setStyleSheet(f"color: {accent};")
        hint = QLabel("Updated from your local library")
        hint.setObjectName("Muted")

        layout.addWidget(top)
        layout.addWidget(number)
        layout.addWidget(hint)


class PlaceholderPage(QWidget):
    def __init__(self, title: str, description: str, icon: str):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 30)
        layout.setSpacing(14)

        eyebrow = QLabel("NOTEvault  /  WORKSPACE")
        eyebrow.setObjectName("Eyebrow")
        heading = QLabel(title)
        heading.setObjectName("PageTitle")
        sub = QLabel(description)
        sub.setObjectName("Muted")
        sub.setWordWrap(True)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(24, 24, 24, 24)
        panel_layout.setSpacing(10)

        symbol = QLabel(icon)
        symbol.setObjectName("EmptyIcon")
        symbol.setAlignment(Qt.AlignCenter)
        message = QLabel("This space is ready for the next phase.")
        message.setObjectName("PanelHeading")
        message.setAlignment(Qt.AlignCenter)
        detail = QLabel("We'll connect this screen to your local notes library as development progresses.")
        detail.setObjectName("Muted")
        detail.setWordWrap(True)
        detail.setAlignment(Qt.AlignCenter)

        panel_layout.addStretch()
        panel_layout.addWidget(symbol)
        panel_layout.addWidget(message)
        panel_layout.addWidget(detail)
        panel_layout.addStretch()

        layout.addWidget(eyebrow)
        layout.addWidget(heading)
        layout.addWidget(sub)
        layout.addWidget(panel, 1)


class DashboardPage(QWidget):
    def __init__(self):
        super().__init__()
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(30, 26, 30, 30)
        self.layout.setSpacing(22)
        self.build()

    def build(self):
        eyebrow = QLabel("YOUR WORKSPACE")
        eyebrow.setObjectName("Eyebrow")
        heading = QLabel("Good to see you.")
        heading.setObjectName("PageTitle")
        subtitle = QLabel("Your academic library, organised in one place.")
        subtitle.setObjectName("Muted")

        self.layout.addWidget(eyebrow)
        self.layout.addWidget(heading)
        self.layout.addWidget(subtitle)

        cards = QGridLayout()
        cards.setSpacing(14)
        self.card_subjects = StatCard("Subjects", "0", "#A78BFA")
        self.card_documents = StatCard("All documents", "0", "#60A5FA")
        self.card_sorted = StatCard("Sorted", "0", "#34D399")
        self.card_unsorted = StatCard("Unsorted", "0", "#FBBF24")
        cards.addWidget(self.card_subjects, 0, 0)
        cards.addWidget(self.card_documents, 0, 1)
        cards.addWidget(self.card_sorted, 0, 2)
        cards.addWidget(self.card_unsorted, 0, 3)
        self.layout.addLayout(cards)

        lower = QHBoxLayout()
        lower.setSpacing(14)

        welcome = QFrame()
        welcome.setObjectName("Panel")
        wl = QVBoxLayout(welcome)
        wl.setContentsMargins(22, 22, 22, 22)
        wl.setSpacing(12)
        label = QLabel("GETTING STARTED")
        label.setObjectName("Eyebrow")
        title = QLabel("Build your organised study space")
        title.setObjectName("PanelHeading")
        body = QLabel(
            "Start by adding your subjects. Each subject can contain up to five modules. "
            "In the next phase, NoteVault will scan Downloads and prepare documents for sorting."
        )
        body.setObjectName("Muted")
        body.setWordWrap(True)
        wl.addWidget(label)
        wl.addWidget(title)
        wl.addWidget(body)
        wl.addStretch()

        activity = QFrame()
        activity.setObjectName("Panel")
        al = QVBoxLayout(activity)
        al.setContentsMargins(22, 22, 22, 22)
        al.setSpacing(10)
        al.addWidget(QLabel("LIBRARY STATUS", objectName="Eyebrow"))
        self.status_label = QLabel("No documents indexed yet")
        self.status_label.setObjectName("PanelHeading")
        self.status_detail = QLabel("Your library statistics will appear here.")
        self.status_detail.setObjectName("Muted")
        self.status_detail.setWordWrap(True)
        al.addWidget(self.status_label)
        al.addWidget(self.status_detail)
        al.addStretch()

        lower.addWidget(welcome, 3)
        lower.addWidget(activity, 2)
        self.layout.addLayout(lower)
        self.layout.addStretch()
        self.refresh()

    def refresh(self):
        counts = get_counts()
        self.card_subjects.findChild(QLabel, "CardValue").setText(str(counts["subjects"]))
        # StatCard's value label is the second QLabel; find by object name is set below.
        values = [
            self.card_documents, self.card_sorted, self.card_unsorted
        ]
        numbers = [counts["documents"], counts["sorted"], counts["unsorted"]]
        for card, value in zip(values, numbers):
            labels = card.findChildren(QLabel)
            for label in labels:
                if label.objectName() == "CardValue":
                    label.setText(str(value))
                    break
        self.status_label.setText(
            "Library is ready" if counts["documents"] else "No documents indexed yet"
        )
        self.status_detail.setText(
            f'{counts["sorted"]} sorted · {counts["unsorted"]} awaiting review'
        )


class SubjectsPage(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 30)
        layout.setSpacing(14)

        eyebrow = QLabel("LIBRARY")
        eyebrow.setObjectName("Eyebrow")
        heading = QLabel("Subjects")
        heading.setObjectName("PageTitle")
        subtitle = QLabel("Create and manage your subjects. Each subject supports up to five modules.")
        subtitle.setObjectName("Muted")
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Enter a subject name…")
        self.name_input.setMinimumHeight(44)
        add_button = QPushButton("＋  Add subject")
        add_button.setObjectName("PrimaryButton")
        add_button.clicked.connect(self.add_subject)

        entry_row = QHBoxLayout()
        entry_row.addWidget(self.name_input, 1)
        entry_row.addWidget(add_button)

        self.list_panel = QFrame()
        self.list_panel.setObjectName("Panel")
        self.list_layout = QVBoxLayout(self.list_panel)
        self.list_layout.setContentsMargins(20, 18, 20, 18)
        self.list_layout.setSpacing(10)

        layout.addWidget(eyebrow)
        layout.addWidget(heading)
        layout.addWidget(subtitle)
        layout.addLayout(entry_row)
        layout.addWidget(self.list_panel, 1)
        self.refresh()

    def add_subject(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.information(self, "Subject name required", "Enter a subject name first.")
            return
        try:
            with sqlite3.connect(DB_PATH) as conn:
                cursor = conn.execute("INSERT INTO subjects(name) VALUES (?)", (name,))
                subject_id = cursor.lastrowid
                conn.executemany(
                    "INSERT INTO modules(subject_id, module_number, name) VALUES (?, ?, ?)",
                    [(subject_id, n, f"Module {n}") for n in range(1, 6)]
                )
            self.name_input.clear()
            self.refresh()
            self.subjects_changed.emit() if hasattr(self, "subjects_changed") else None
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Already exists", "A subject with that name already exists.")

    def refresh(self):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        with sqlite3.connect(DB_PATH) as conn:
            subjects = conn.execute(
                "SELECT id, name FROM subjects ORDER BY name COLLATE NOCASE"
            ).fetchall()

        if not subjects:
            empty = QLabel("No subjects yet. Add your first subject above.")
            empty.setObjectName("Muted")
            self.list_layout.addWidget(empty)
            return

        for subject_id, name in subjects:
            row = QFrame()
            row.setObjectName("ListRow")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(14, 12, 14, 12)
            info = QVBoxLayout()
            title = QLabel(name)
            title.setObjectName("RowTitle")
            detail = QLabel("5 module slots ready")
            detail.setObjectName("Muted")
            info.addWidget(title)
            info.addWidget(detail)
            delete = QPushButton("Remove")
            delete.setObjectName("GhostButton")
            delete.clicked.connect(lambda checked=False, sid=subject_id, sname=name: self.remove_subject(sid, sname))
            row_layout.addLayout(info, 1)
            row_layout.addWidget(delete)
            self.list_layout.addWidget(row)
        self.list_layout.addStretch()

    def remove_subject(self, subject_id: int, name: str):
        answer = QMessageBox.question(
            self, "Remove subject",
            f'Remove "{name}"? Its module records will also be removed. Files on disk will not be deleted.',
            QMessageBox.Yes | QMessageBox.No
        )
        if answer == QMessageBox.Yes:
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute("DELETE FROM subjects WHERE id = ?", (subject_id,))
            self.refresh()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NoteVault")
        self.resize(1440, 900)
        self.setMinimumSize(1050, 680)

        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(12)

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(238)
        side_layout = QVBoxLayout(sidebar)
        side_layout.setContentsMargins(16, 20, 16, 18)
        side_layout.setSpacing(8)

        brand_row = QHBoxLayout()
        logo = QLabel("N")
        logo.setObjectName("Logo")
        brand = QVBoxLayout()
        brand_title = QLabel("NoteVault")
        brand_title.setObjectName("BrandTitle")
        brand_sub = QLabel("STUDY WORKSPACE")
        brand_sub.setObjectName("BrandSub")
        brand.addWidget(brand_title)
        brand.addWidget(brand_sub)
        brand_row.addWidget(logo)
        brand_row.addLayout(brand)
        brand_row.addStretch()
        side_layout.addLayout(brand_row)
        side_layout.addSpacing(28)

        nav_label = QLabel("WORKSPACE")
        nav_label.setObjectName("NavLabel")
        side_layout.addWidget(nav_label)

        self.stack = QStackedWidget()
        self.dashboard = DashboardPage()
        self.subjects = SubjectsPage()
        self.pages = [
            self.dashboard,
            self.subjects,
            PlaceholderPage("Unsorted", "Review files that could not be confidently classified.", "◇"),
            PlaceholderPage("All documents", "Browse every document in your organised library.", "▤"),
            PlaceholderPage("Settings", "Configure folders, scanning behaviour and appearance.", "⚙"),
        ]
        for page in self.pages:
            self.stack.addWidget(page)

        nav_items = [
            ("⌂", "Overview", 0),
            ("▦", "Subjects", 1),
            ("◇", "Unsorted", 2),
            ("▤", "All documents", 3),
        ]
        self.nav_buttons = []
        for symbol, text, index in nav_items:
            button = QPushButton(f"{symbol}    {text}")
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self.navigate(i))
            side_layout.addWidget(button)
            self.nav_buttons.append(button)

        side_layout.addStretch()
        settings = QPushButton("⚙    Settings")
        settings.setObjectName("NavButton")
        settings.clicked.connect(lambda: self.navigate(4))
        side_layout.addWidget(settings)

        content = QFrame()
        content.setObjectName("ContentShell")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.addWidget(self.stack)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(content, 1)
        self.setCentralWidget(root)

        self.navigate(0)

    def navigate(self, index: int):
        self.stack.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons):
            button.setChecked(i == index)
        if index == 0:
            self.dashboard.refresh()
        elif index == 1:
            self.subjects.refresh()


STYLESHEET = """
QMainWindow, QWidget {
    background: #0B0E14;
    color: #E8ECF4;
    font-family: "Segoe UI";
    font-size: 10pt;
}
#Sidebar {
    background: #111722;
    border: 1px solid #202A39;
    border-radius: 18px;
}
#ContentShell {
    background: #0E131D;
    border: 1px solid #1D2735;
    border-radius: 18px;
}
#Logo {
    background: #7657E8;
    color: white;
    border-radius: 12px;
    min-width: 38px;
    min-height: 38px;
    max-width: 38px;
    max-height: 38px;
    font-size: 20pt;
    font-weight: 800;
    qproperty-alignment: AlignCenter;
}
#BrandTitle { font-size: 15pt; font-weight: 750; color: #F7F8FC; }
#BrandSub { font-size: 7pt; letter-spacing: 2px; color: #78869B; }
#NavLabel, #Eyebrow {
    color: #8290A6;
    font-size: 8pt;
    font-weight: 700;
    letter-spacing: 1.5px;
}
#NavButton {
    text-align: left;
    padding: 12px 13px;
    border: 1px solid transparent;
    border-radius: 10px;
    color: #A9B4C5;
    background: transparent;
    font-weight: 600;
}
#NavButton:hover { background: #1A2432; color: #F4F6FA; }
#NavButton:checked {
    color: #FFFFFF;
    background: #282343;
    border: 1px solid #40356F;
}
#PageTitle { font-size: 27pt; font-weight: 750; color: #F4F6FB; }
#Muted { color: #8794A8; font-size: 10pt; }
#StatCard, #Panel {
    background: #151D2A;
    border: 1px solid #263244;
    border-radius: 15px;
}
#CardEyebrow { color: #8D9AAF; font-size: 8pt; font-weight: 700; letter-spacing: 1px; }
#CardValue { font-size: 25pt; font-weight: 750; }
#PanelHeading { color: #EDF1F8; font-size: 14pt; font-weight: 700; }
#PrimaryButton {
    background: #7657E8;
    color: white;
    border: 1px solid #8B72F0;
    border-radius: 10px;
    padding: 0 18px;
    min-height: 44px;
    font-weight: 700;
}
#PrimaryButton:hover { background: #896FF0; }
QLineEdit {
    background: #151D2A;
    border: 1px solid #2B3749;
    border-radius: 10px;
    padding: 0 14px;
    color: #F3F5F9;
    selection-background-color: #7657E8;
}
QLineEdit:focus { border: 1px solid #8B72F0; }
#ListRow {
    background: #1A2432;
    border: 1px solid #293649;
    border-radius: 11px;
}
#RowTitle { color: #EDF1F8; font-weight: 700; font-size: 11pt; }
#GhostButton {
    background: transparent;
    border: 1px solid #39475B;
    color: #AEB9C9;
    border-radius: 8px;
    padding: 7px 12px;
}
#GhostButton:hover { color: #FFFFFF; border-color: #8B72F0; }
#EmptyIcon { color: #8B72F0; font-size: 38pt; }
QMessageBox { background: #151D2A; }
QScrollBar:vertical { background: #101722; width: 9px; margin: 2px; }
QScrollBar::handle:vertical { background: #344257; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""

def main():
    initialise_database()
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setFont(QFont("Segoe UI", 10))
    app.setStyleSheet(STYLESHEET)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
