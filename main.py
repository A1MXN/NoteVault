from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from database import (
    DB_PATH,
    DEFAULT_DOWNLOADS_DIR,
    create_subject,
    delete_subject,
    get_counts,
    get_setting,
    get_subject,
    initialise_database,
    list_documents,
    list_modules,
    list_subjects,
    set_setting,
    update_module,
    update_subject,
)
from scanner import SUPPORTED_EXTENSIONS, ScanResult, format_file_size, scan_folder

APP_NAME = "NoteVault"


class ScanWorker(QObject):
    """Background worker that scans the configured folder without blocking the UI."""

    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, folder_path: str, recursive: bool):
        super().__init__()
        self.folder_path = folder_path
        self.recursive = recursive

    def run(self) -> None:
        try:
            result = scan_folder(self.folder_path, recursive=self.recursive)
            self.finished.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class StatCard(QFrame):
    def __init__(self, title: str, value: str, accent: str):
        super().__init__()
        self.setObjectName("StatCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)

        top = QLabel(title.upper())
        top.setObjectName("CardEyebrow")
        self.number = QLabel(value)
        self.number.setObjectName("CardValue")
        self.number.setStyleSheet(f"color: {accent};")
        hint = QLabel("Updated from your local library")
        hint.setObjectName("Muted")

        layout.addWidget(top)
        layout.addWidget(self.number)
        layout.addWidget(hint)

    def set_value(self, value: int) -> None:
        self.number.setText(str(value))


class DashboardPage(QWidget):
    scan_requested = Signal()

    def __init__(self):
        super().__init__()
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(30, 26, 30, 30)
        self.layout.setSpacing(22)
        self.last_scan_text = "No scan run in this session yet."
        self.build()

    def build(self) -> None:
        header_row = QHBoxLayout()
        header_text = QVBoxLayout()
        header_text.setSpacing(4)

        eyebrow = QLabel("YOUR WORKSPACE")
        eyebrow.setObjectName("Eyebrow")
        heading = QLabel("Good to see you.")
        heading.setObjectName("PageTitle")
        subtitle = QLabel("Your academic library, organised in one place.")
        subtitle.setObjectName("Muted")

        header_text.addWidget(eyebrow)
        header_text.addWidget(heading)
        header_text.addWidget(subtitle)

        self.scan_button = QPushButton("⟳  Scan Downloads")
        self.scan_button.setObjectName("PrimaryButton")
        self.scan_button.clicked.connect(self.scan_requested.emit)

        header_row.addLayout(header_text, 1)
        header_row.addWidget(self.scan_button, 0, Qt.AlignBottom)
        self.layout.addLayout(header_row)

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
        label = QLabel("DOWNLOADS SCANNER")
        label.setObjectName("Eyebrow")
        title = QLabel("Index your academic documents safely")
        title.setObjectName("PanelHeading")
        body = QLabel(
            "Scan your configured Downloads folder to discover PDF, Word, PowerPoint, "
            "Excel, text, and image files. Discovered documents are indexed as Unsorted "
            "without moving or deleting any files on disk."
        )
        body.setObjectName("Muted")
        body.setWordWrap(True)
        self.folder_hint = QLabel("")
        self.folder_hint.setObjectName("Muted")
        self.folder_hint.setWordWrap(True)
        wl.addWidget(label)
        wl.addWidget(title)
        wl.addWidget(body)
        wl.addWidget(self.folder_hint)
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
        self.scan_summary_label = QLabel(self.last_scan_text)
        self.scan_summary_label.setObjectName("Muted")
        self.scan_summary_label.setWordWrap(True)
        al.addWidget(self.status_label)
        al.addWidget(self.status_detail)
        al.addWidget(self.scan_summary_label)
        al.addStretch()

        lower.addWidget(welcome, 3)
        lower.addWidget(activity, 2)
        self.layout.addLayout(lower)
        self.layout.addStretch()
        self.refresh()

    def set_scanning(self, scanning: bool) -> None:
        self.scan_button.setEnabled(not scanning)
        self.scan_button.setText("Scanning…" if scanning else "⟳  Scan Downloads")

    def set_scan_summary(self, summary: str) -> None:
        self.last_scan_text = summary
        self.scan_summary_label.setText(summary)

    def refresh(self) -> None:
        counts = get_counts()
        self.card_subjects.set_value(counts["subjects"])
        self.card_documents.set_value(counts["documents"])
        self.card_sorted.set_value(counts["sorted"])
        self.card_unsorted.set_value(counts["unsorted"])

        scan_folder_path = get_setting("scan_folder", DEFAULT_DOWNLOADS_DIR)
        self.folder_hint.setText(f"Watched folder: {scan_folder_path}")

        self.status_label.setText(
            "Library is ready" if counts["documents"] else "No documents indexed yet"
        )
        self.status_detail.setText(
            f'{counts["sorted"]} sorted · {counts["unsorted"]} awaiting review'
        )


class SubjectsPage(QWidget):
    """Master-detail manager for subjects and their 5 module slots."""

    def __init__(self):
        super().__init__()
        self.selected_subject_id: int | None = None
        self.module_inputs: list[tuple[int, QLineEdit, QLineEdit]] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 30)
        layout.setSpacing(14)

        eyebrow = QLabel("LIBRARY")
        eyebrow.setObjectName("Eyebrow")
        heading = QLabel("Subjects & Modules")
        heading.setObjectName("PageTitle")
        subtitle = QLabel(
            "Create subjects, rename modules (max 5 per subject), and add topic keywords for classification."
        )
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Enter a new subject name…")
        self.name_input.setMinimumHeight(44)
        self.name_input.returnPressed.connect(self.add_subject)
        add_button = QPushButton("＋  Add subject")
        add_button.setObjectName("PrimaryButton")
        add_button.clicked.connect(self.add_subject)

        entry_row = QHBoxLayout()
        entry_row.addWidget(self.name_input, 1)
        entry_row.addWidget(add_button)

        split = QHBoxLayout()
        split.setSpacing(14)

        # Left column: subjects list
        self.list_panel = QFrame()
        self.list_panel.setObjectName("Panel")
        list_panel_layout = QVBoxLayout(self.list_panel)
        list_panel_layout.setContentsMargins(16, 16, 16, 16)
        list_panel_layout.setSpacing(10)
        list_panel_layout.addWidget(QLabel("SUBJECTS", objectName="Eyebrow"))

        list_scroll = QScrollArea()
        list_scroll.setWidgetResizable(True)
        list_scroll.setFrameShape(QFrame.NoFrame)
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 4, 0)
        self.list_layout.setSpacing(8)
        list_scroll.setWidget(self.list_container)
        list_panel_layout.addWidget(list_scroll, 1)

        # Right column: selected subject + 5 modules editor
        self.detail_panel = QFrame()
        self.detail_panel.setObjectName("Panel")
        detail_outer = QVBoxLayout(self.detail_panel)
        detail_outer.setContentsMargins(20, 18, 20, 18)
        detail_outer.setSpacing(12)

        self.empty_detail = QLabel(
            "Select a subject on the left (or create one above) to configure its 5 modules and keywords."
        )
        self.empty_detail.setObjectName("Muted")
        self.empty_detail.setWordWrap(True)

        self.editor_widget = QWidget()
        editor_layout = QVBoxLayout(self.editor_widget)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.setSpacing(12)

        editor_layout.addWidget(QLabel("SELECTED SUBJECT", objectName="Eyebrow"))

        subj_fields = QHBoxLayout()
        subj_fields.setSpacing(10)
        self.edit_subject_name = QLineEdit()
        self.edit_subject_name.setPlaceholderText("Subject name")
        self.edit_subject_name.setMinimumHeight(40)
        self.edit_subject_keywords = QLineEdit()
        self.edit_subject_keywords.setPlaceholderText("Subject keywords (comma-separated)…")
        self.edit_subject_keywords.setMinimumHeight(40)
        subj_fields.addWidget(self.edit_subject_name, 1)
        subj_fields.addWidget(self.edit_subject_keywords, 1)
        editor_layout.addLayout(subj_fields)

        editor_layout.addWidget(QLabel("MODULES (MAX 5)", objectName="Eyebrow"))

        mod_scroll = QScrollArea()
        mod_scroll.setWidgetResizable(True)
        mod_scroll.setFrameShape(QFrame.NoFrame)
        self.modules_container = QWidget()
        self.modules_layout = QVBoxLayout(self.modules_container)
        self.modules_layout.setContentsMargins(0, 0, 4, 0)
        self.modules_layout.setSpacing(8)
        mod_scroll.setWidget(self.modules_container)
        editor_layout.addWidget(mod_scroll, 1)

        actions_row = QHBoxLayout()
        actions_row.setSpacing(10)
        self.save_btn = QPushButton("Save Changes")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self.save_selected_subject)
        self.remove_btn = QPushButton("Remove Subject")
        self.remove_btn.setObjectName("GhostButton")
        self.remove_btn.clicked.connect(self.remove_selected_subject)
        self.feedback_label = QLabel("")
        self.feedback_label.setObjectName("Muted")
        actions_row.addWidget(self.save_btn)
        actions_row.addWidget(self.remove_btn)
        actions_row.addWidget(self.feedback_label, 1)
        editor_layout.addLayout(actions_row)

        detail_outer.addWidget(self.empty_detail)
        detail_outer.addWidget(self.editor_widget, 1)

        split.addWidget(self.list_panel, 2)
        split.addWidget(self.detail_panel, 3)

        layout.addWidget(eyebrow)
        layout.addWidget(heading)
        layout.addWidget(subtitle)
        layout.addLayout(entry_row)
        layout.addLayout(split, 1)
        self.refresh()

    def add_subject(self) -> None:
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.information(self, "Subject name required", "Enter a subject name first.")
            return
        try:
            new_id = create_subject(name)
            self.name_input.clear()
            self.selected_subject_id = new_id
            self.refresh()
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Already exists", "A subject with that name already exists.")

    def select_subject(self, subject_id: int) -> None:
        self.selected_subject_id = subject_id
        self.feedback_label.setText("")
        self.refresh()

    def refresh(self) -> None:
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        subjects = list_subjects()
        valid_ids = {int(s["id"]) for s in subjects}
        if self.selected_subject_id not in valid_ids:
            self.selected_subject_id = int(subjects[0]["id"]) if subjects else None

        if not subjects:
            empty = QLabel("No subjects yet. Add your first subject above.")
            empty.setObjectName("Muted")
            empty.setWordWrap(True)
            self.list_layout.addWidget(empty)
        else:
            for subj in subjects:
                sid = int(subj["id"])
                is_selected = sid == self.selected_subject_id
                row = QFrame()
                row.setObjectName("ListRowSelected" if is_selected else "ListRow")
                row_layout = QHBoxLayout(row)
                row_layout.setContentsMargins(12, 10, 12, 10)
                row_layout.setSpacing(10)

                info = QVBoxLayout()
                info.setSpacing(2)
                title = QLabel(str(subj["name"]))
                title.setObjectName("RowTitle")
                kw = str(subj["keywords"]).strip()
                subtitle_text = (
                    f'{subj["module_count"]} modules · {subj["doc_count"]} docs'
                    + (f" · {kw}" if kw else "")
                )
                detail = QLabel(subtitle_text)
                detail.setObjectName("Muted")
                detail.setWordWrap(True)
                info.addWidget(title)
                info.addWidget(detail)

                select_btn = QPushButton("Selected" if is_selected else "Edit")
                select_btn.setObjectName("GhostButton")
                select_btn.setEnabled(not is_selected)
                select_btn.clicked.connect(
                    lambda checked=False, target_id=sid: self.select_subject(target_id)
                )

                row_layout.addLayout(info, 1)
                row_layout.addWidget(select_btn)
                self.list_layout.addWidget(row)

        self.list_layout.addStretch()
        self._refresh_editor()

    def _refresh_editor(self) -> None:
        while self.modules_layout.count():
            item = self.modules_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        self.module_inputs.clear()

        if self.selected_subject_id is None:
            self.empty_detail.show()
            self.editor_widget.hide()
            return

        subject = get_subject(self.selected_subject_id)
        if subject is None:
            self.empty_detail.show()
            self.editor_widget.hide()
            return

        self.empty_detail.hide()
        self.editor_widget.show()
        self.edit_subject_name.setText(str(subject["name"]))
        self.edit_subject_keywords.setText(str(subject["keywords"]))

        modules = list_modules(self.selected_subject_id)
        for mod in modules:
            mod_id = int(mod["id"])
            row = QFrame()
            row.setObjectName("ListRow")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(12, 10, 12, 10)
            rl.setSpacing(10)

            badge = QLabel(f'M{mod["module_number"]}')
            badge.setObjectName("Badge")
            badge.setAlignment(Qt.AlignCenter)
            badge.setFixedWidth(40)

            name_edit = QLineEdit(str(mod["name"]))
            name_edit.setPlaceholderText(f'Module {mod["module_number"]} name')
            name_edit.setMinimumHeight(36)

            kw_edit = QLineEdit(str(mod["keywords"]))
            kw_edit.setPlaceholderText("Keywords (comma-separated)…")
            kw_edit.setMinimumHeight(36)

            doc_count = QLabel(f'{mod["doc_count"]} docs')
            doc_count.setObjectName("Muted")

            rl.addWidget(badge)
            rl.addWidget(name_edit, 1)
            rl.addWidget(kw_edit, 1)
            rl.addWidget(doc_count)
            self.modules_layout.addWidget(row)
            self.module_inputs.append((mod_id, name_edit, kw_edit))

        self.modules_layout.addStretch()

    def save_selected_subject(self) -> None:
        if self.selected_subject_id is None:
            return
        subj_name = self.edit_subject_name.text().strip()
        if not subj_name:
            QMessageBox.warning(self, "Invalid name", "Subject name cannot be empty.")
            return

        for _, name_edit, _ in self.module_inputs:
            if not name_edit.text().strip():
                QMessageBox.warning(self, "Invalid module", "Module names cannot be empty.")
                return

        try:
            update_subject(
                self.selected_subject_id,
                subj_name,
                self.edit_subject_keywords.text(),
            )
            for mod_id, name_edit, kw_edit in self.module_inputs:
                update_module(mod_id, name_edit.text(), kw_edit.text())
        except sqlite3.IntegrityError:
            QMessageBox.warning(self, "Already exists", "Another subject already uses that name.")
            return

        self.feedback_label.setText("Saved.")
        self.refresh()

    def remove_selected_subject(self) -> None:
        if self.selected_subject_id is None:
            return
        subject = get_subject(self.selected_subject_id)
        if subject is None:
            return
        answer = QMessageBox.question(
            self,
            "Remove subject",
            f'Remove "{subject["name"]}"? Its module records will also be removed. Files on disk will not be deleted.',
            QMessageBox.Yes | QMessageBox.No,
        )
        if answer == QMessageBox.Yes:
            delete_subject(self.selected_subject_id)
            self.selected_subject_id = None
            self.feedback_label.setText("")
            self.refresh()


class DocumentsPage(QWidget):
    """Reusable document browser for both All Documents and Unsorted views."""

    scan_requested = Signal()

    def __init__(self, title: str, description: str, fixed_status: str | None = None):
        super().__init__()
        self.fixed_status = fixed_status

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 30)
        layout.setSpacing(14)

        header_row = QHBoxLayout()
        header_text = QVBoxLayout()
        header_text.setSpacing(4)
        eyebrow = QLabel("LIBRARY")
        eyebrow.setObjectName("Eyebrow")
        heading = QLabel(title)
        heading.setObjectName("PageTitle")
        sub = QLabel(description)
        sub.setObjectName("Muted")
        sub.setWordWrap(True)
        header_text.addWidget(eyebrow)
        header_text.addWidget(heading)
        header_text.addWidget(sub)

        self.scan_button = QPushButton("⟳  Scan Downloads")
        self.scan_button.setObjectName("PrimaryButton")
        self.scan_button.clicked.connect(self.scan_requested.emit)

        header_row.addLayout(header_text, 1)
        header_row.addWidget(self.scan_button, 0, Qt.AlignBottom)
        layout.addLayout(header_row)

        filter_row = QHBoxLayout()
        filter_row.setSpacing(10)
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Filter by filename or path…")
        self.search_input.setMinimumHeight(42)
        self.search_input.textChanged.connect(self.refresh)
        filter_row.addWidget(self.search_input, 1)

        self.status_combo = None
        if self.fixed_status is None:
            self.status_combo = QComboBox()
            self.status_combo.addItem("All statuses", "all")
            self.status_combo.addItem("Unsorted", "unsorted")
            self.status_combo.addItem("Sorted", "sorted")
            self.status_combo.setMinimumHeight(42)
            self.status_combo.currentIndexChanged.connect(self.refresh)
            filter_row.addWidget(self.status_combo)

        self.count_label = QLabel("0 documents")
        self.count_label.setObjectName("Muted")
        filter_row.addWidget(self.count_label)
        layout.addLayout(filter_row)

        panel = QFrame()
        panel.setObjectName("Panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(16, 16, 16, 16)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        self.list_container = QWidget()
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 4, 0)
        self.list_layout.setSpacing(10)
        scroll.setWidget(self.list_container)

        panel_layout.addWidget(scroll)
        layout.addWidget(panel, 1)
        self.refresh()

    def set_scanning(self, scanning: bool) -> None:
        self.scan_button.setEnabled(not scanning)
        self.scan_button.setText("Scanning…" if scanning else "⟳  Scan Downloads")

    def refresh(self) -> None:
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        status_filter = (
            self.fixed_status
            if self.fixed_status is not None
            else (self.status_combo.currentData() if self.status_combo else "all")
        )
        docs = list_documents(
            status_filter=status_filter,
            search_query=self.search_input.text(),
        )
        self.count_label.setText(f"{len(docs)} document{'s' if len(docs) != 1 else ''}")

        if not docs:
            empty_msg = (
                "No unsorted documents found. Run Scan Downloads to index new files."
                if self.fixed_status == "unsorted"
                else "No matching documents indexed yet. Run Scan Downloads to get started."
            )
            empty = QLabel(empty_msg)
            empty.setObjectName("Muted")
            empty.setWordWrap(True)
            self.list_layout.addWidget(empty)
            self.list_layout.addStretch()
            return

        for doc in docs:
            row = QFrame()
            row.setObjectName("ListRow")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(14, 12, 14, 12)
            row_layout.setSpacing(12)

            ext_text = str(doc["file_ext"] or Path(str(doc["original_name"])).suffix).lstrip(".").upper() or "FILE"
            ext_badge = QLabel(ext_text)
            ext_badge.setObjectName("Badge")
            ext_badge.setAlignment(Qt.AlignCenter)
            ext_badge.setFixedWidth(56)

            info = QVBoxLayout()
            info.setSpacing(3)
            title = QLabel(str(doc["original_name"]))
            title.setObjectName("RowTitle")
            size_text = format_file_size(doc["file_size"])
            meta = QLabel(f'{size_text}  ·  {doc["current_path"]}')
            meta.setObjectName("Muted")
            meta.setWordWrap(True)
            info.addWidget(title)
            info.addWidget(meta)

            status_val = str(doc["status"]).upper()
            status_badge = QLabel(status_val)
            status_badge.setObjectName("StatusBadgeUnsorted" if doc["status"] == "unsorted" else "StatusBadgeSorted")
            status_badge.setAlignment(Qt.AlignCenter)

            row_layout.addWidget(ext_badge)
            row_layout.addLayout(info, 1)
            row_layout.addWidget(status_badge)
            self.list_layout.addWidget(row)

        self.list_layout.addStretch()


class SettingsPage(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 26, 30, 30)
        layout.setSpacing(16)

        eyebrow = QLabel("PREFERENCES")
        eyebrow.setObjectName("Eyebrow")
        heading = QLabel("Settings")
        heading.setObjectName("PageTitle")
        subtitle = QLabel("Configure your Downloads scan folder and local library preferences.")
        subtitle.setObjectName("Muted")

        layout.addWidget(eyebrow)
        layout.addWidget(heading)
        layout.addWidget(subtitle)

        panel = QFrame()
        panel.setObjectName("Panel")
        pl = QVBoxLayout(panel)
        pl.setContentsMargins(22, 22, 22, 22)
        pl.setSpacing(14)

        pl.addWidget(QLabel("SCAN FOLDER", objectName="Eyebrow"))
        folder_row = QHBoxLayout()
        folder_row.setSpacing(10)
        self.folder_input = QLineEdit()
        self.folder_input.setMinimumHeight(42)
        browse_btn = QPushButton("Browse…")
        browse_btn.setObjectName("GhostButton")
        browse_btn.clicked.connect(self.browse_folder)
        reset_btn = QPushButton("Reset")
        reset_btn.setObjectName("GhostButton")
        reset_btn.clicked.connect(self.reset_folder)
        folder_row.addWidget(self.folder_input, 1)
        folder_row.addWidget(browse_btn)
        folder_row.addWidget(reset_btn)
        pl.addLayout(folder_row)

        self.recursive_checkbox = QCheckBox("Include subfolders when scanning")
        pl.addWidget(self.recursive_checkbox)

        save_row = QHBoxLayout()
        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self.save_settings)
        self.saved_label = QLabel("")
        self.saved_label.setObjectName("Muted")
        save_row.addWidget(save_btn)
        save_row.addWidget(self.saved_label)
        save_row.addStretch()
        pl.addLayout(save_row)

        info_panel = QFrame()
        info_panel.setObjectName("Panel")
        il = QVBoxLayout(info_panel)
        il.setContentsMargins(22, 20, 22, 20)
        il.setSpacing(8)
        il.addWidget(QLabel("LOCAL STORAGE & SUPPORTED FORMATS", objectName="Eyebrow"))
        il.addWidget(QLabel(f"Database: {DB_PATH}", objectName="Muted"))
        extensions = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        ext_label = QLabel(f"Supported document types: {extensions}")
        ext_label.setObjectName("Muted")
        ext_label.setWordWrap(True)
        il.addWidget(ext_label)

        layout.addWidget(panel)
        layout.addWidget(info_panel)
        layout.addStretch()
        self.refresh()

    def refresh(self) -> None:
        self.folder_input.setText(get_setting("scan_folder", DEFAULT_DOWNLOADS_DIR))
        self.recursive_checkbox.setChecked(get_setting("scan_recursive", "0") == "1")
        self.saved_label.setText("")

    def browse_folder(self) -> None:
        selected = QFileDialog.getExistingDirectory(
            self,
            "Select folder to scan",
            self.folder_input.text() or DEFAULT_DOWNLOADS_DIR,
        )
        if selected:
            self.folder_input.setText(selected)
            self.saved_label.setText("")

    def reset_folder(self) -> None:
        self.folder_input.setText(DEFAULT_DOWNLOADS_DIR)
        self.saved_label.setText("")

    def save_settings(self) -> None:
        folder = self.folder_input.text().strip() or DEFAULT_DOWNLOADS_DIR
        set_setting("scan_folder", folder)
        set_setting("scan_recursive", "1" if self.recursive_checkbox.isChecked() else "0")
        self.saved_label.setText("Settings saved.")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NoteVault")
        self.resize(1440, 900)
        self.setMinimumSize(1050, 680)
        self.scan_thread: QThread | None = None
        self.scan_worker: ScanWorker | None = None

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
        self.unsorted = DocumentsPage(
            "Unsorted",
            "Newly scanned documents awaiting classification or manual assignment.",
            fixed_status="unsorted",
        )
        self.all_documents = DocumentsPage(
            "All documents",
            "Browse and filter every document indexed in your local library.",
            fixed_status=None,
        )
        self.settings = SettingsPage()

        self.dashboard.scan_requested.connect(self.start_scan)
        self.unsorted.scan_requested.connect(self.start_scan)
        self.all_documents.scan_requested.connect(self.start_scan)

        self.pages = [
            self.dashboard,
            self.subjects,
            self.unsorted,
            self.all_documents,
            self.settings,
        ]
        for page in self.pages:
            self.stack.addWidget(page)

        nav_items = [
            ("⌂", "Overview", 0),
            ("▦", "Subjects", 1),
            ("◇", "Unsorted", 2),
            ("▤", "All documents", 3),
        ]
        self.nav_buttons: dict[int, QPushButton] = {}
        for symbol, text, index in nav_items:
            button = QPushButton(f"{symbol}    {text}")
            button.setObjectName("NavButton")
            button.setCheckable(True)
            button.clicked.connect(lambda checked=False, i=index: self.navigate(i))
            side_layout.addWidget(button)
            self.nav_buttons[index] = button

        side_layout.addStretch()
        settings_btn = QPushButton("⚙    Settings")
        settings_btn.setObjectName("NavButton")
        settings_btn.setCheckable(True)
        settings_btn.clicked.connect(lambda: self.navigate(4))
        side_layout.addWidget(settings_btn)
        self.nav_buttons[4] = settings_btn

        content = QFrame()
        content.setObjectName("ContentShell")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.addWidget(self.stack)

        root_layout.addWidget(sidebar)
        root_layout.addWidget(content, 1)
        self.setCentralWidget(root)

        self.navigate(0)

    def navigate(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for idx, button in self.nav_buttons.items():
            button.setChecked(idx == index)
        page = self.pages[index]
        if hasattr(page, "refresh"):
            page.refresh()

    def _set_scanning_state(self, scanning: bool) -> None:
        self.dashboard.set_scanning(scanning)
        self.unsorted.set_scanning(scanning)
        self.all_documents.set_scanning(scanning)

    def start_scan(self) -> None:
        if self.scan_thread is not None:
            return

        folder = get_setting("scan_folder", DEFAULT_DOWNLOADS_DIR)
        recursive = get_setting("scan_recursive", "0") == "1"

        self._set_scanning_state(True)
        self.scan_thread = QThread(self)
        self.scan_worker = ScanWorker(folder, recursive)
        self.scan_worker.moveToThread(self.scan_thread)

        self.scan_thread.started.connect(self.scan_worker.run)
        self.scan_worker.finished.connect(self.on_scan_finished)
        self.scan_worker.failed.connect(self.on_scan_failed)
        self.scan_worker.finished.connect(self.scan_thread.quit)
        self.scan_worker.failed.connect(self.scan_thread.quit)
        self.scan_thread.finished.connect(self._cleanup_scan_thread)
        self.scan_thread.start()

    def _cleanup_scan_thread(self) -> None:
        if self.scan_worker:
            self.scan_worker.deleteLater()
            self.scan_worker = None
        if self.scan_thread:
            self.scan_thread.deleteLater()
            self.scan_thread = None

    def on_scan_finished(self, result: ScanResult) -> None:
        self._set_scanning_state(False)
        summary = (
            f"Last scan: {result.added_count} added · "
            f"{result.skipped_existing} already indexed · "
            f"{result.ignored_count} ignored"
        )
        if result.errors:
            summary += f" · {len(result.errors)} errors"
        self.dashboard.set_scan_summary(summary)

        self.dashboard.refresh()
        self.unsorted.refresh()
        self.all_documents.refresh()

    def on_scan_failed(self, error_message: str) -> None:
        self._set_scanning_state(False)
        QMessageBox.warning(self, "Scan failed", error_message)

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.scan_thread and self.scan_thread.isRunning():
            self.scan_thread.quit()
            self.scan_thread.wait(2000)
        super().closeEvent(event)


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
#PrimaryButton:disabled { background: #3E336E; border-color: #4D4180; color: #B5B9C6; }
QLineEdit, QComboBox {
    background: #151D2A;
    border: 1px solid #2B3749;
    border-radius: 10px;
    padding: 0 14px;
    color: #F3F5F9;
    selection-background-color: #7657E8;
}
QLineEdit:focus, QComboBox:focus { border: 1px solid #8B72F0; }
QComboBox::drop-down { border: none; width: 28px; }
QComboBox QAbstractItemView {
    background: #151D2A;
    border: 1px solid #2B3749;
    color: #F3F5F9;
    selection-background-color: #282343;
}
QCheckBox { color: #E8ECF4; spacing: 8px; }
#ListRow {
    background: #1A2432;
    border: 1px solid #293649;
    border-radius: 11px;
}
#ListRowSelected {
    background: #22203A;
    border: 1px solid #8B72F0;
    border-radius: 11px;
}
#RowTitle { color: #EDF1F8; font-weight: 700; font-size: 11pt; }
#Badge {
    background: #232E40;
    border: 1px solid #35455D;
    border-radius: 7px;
    color: #C7D2E5;
    font-size: 8pt;
    font-weight: 700;
    padding: 5px 8px;
}
#StatusBadgeUnsorted {
    background: #2F2614;
    border: 1px solid #6B521D;
    border-radius: 8px;
    color: #FBBF24;
    font-size: 8pt;
    font-weight: 700;
    padding: 5px 10px;
}
#StatusBadgeSorted {
    background: #122B24;
    border: 1px solid #21614E;
    border-radius: 8px;
    color: #34D399;
    font-size: 8pt;
    font-weight: 700;
    padding: 5px 10px;
}
#GhostButton {
    background: transparent;
    border: 1px solid #39475B;
    color: #AEB9C9;
    border-radius: 8px;
    padding: 7px 12px;
}
#GhostButton:hover { color: #FFFFFF; border-color: #8B72F0; }
QScrollArea { background: transparent; }
QMessageBox { background: #151D2A; }
QScrollBar:vertical { background: #101722; width: 9px; margin: 2px; }
QScrollBar::handle:vertical { background: #344257; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


def main() -> None:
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
