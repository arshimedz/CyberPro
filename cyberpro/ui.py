"""Desktop entry points that keep file work off the UI thread."""

from html import escape
from pathlib import Path
import sys

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QColor, QFont, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QLabel, QLayout, QLineEdit, QMainWindow, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import phishing, privacy, scanner
from .errors import InputError
from .theme import INK, MUTED, PALETTE, STYLE, VERDICT_COLORS, ReceiptPaper, ReceiptRule, icon


SAMPLES = Path(__file__).resolve().parent.parent / "samples"
CHECKED = Qt.CheckState.Checked
UNCHECKED = Qt.CheckState.Unchecked


def label(value="", style="", wrap=False):
    widget = QLabel(value)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    return widget


def button(value, action, style=""):
    widget = QPushButton(value)
    widget.setObjectName(style)
    widget.clicked.connect(action)
    return widget


def path_field(description):
    field = QLineEdit()
    field.setObjectName("SourcePath")
    field.setReadOnly(True)
    field.setPlaceholderText(description)
    field.setAccessibleName(description)
    field.textChanged.connect(lambda text: field.setToolTip(f"<qt>{escape(text)}</qt>" if text else ""))
    return field


def icon_label(symbol, size, color=INK):
    widget = label()
    widget.setPixmap(icon(symbol, size, color).pixmap(size, size))
    return widget


def table(headers, stretch_column):
    widget = QTableWidget(0, len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.verticalHeader().hide()
    widget.verticalHeader().setDefaultSectionSize(32)
    widget.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    widget.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
    widget.horizontalHeader().setSectionResizeMode(stretch_column, QHeaderView.ResizeMode.Stretch)
    widget.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    widget.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    widget.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    widget.setAlternatingRowColors(True)
    widget.setShowGrid(False)
    widget.setTextElideMode(Qt.TextElideMode.ElideMiddle)
    return widget


def table_row(widget, row, values):
    for column, value in enumerate(values):
        item = QTableWidgetItem(str(value))
        item.setToolTip(f"<qt>{escape(str(value))}</qt>")
        widget.setItem(row, column, item)


class TaskSignals(QObject):
    completed = Signal(object, str)


class Task(QRunnable):
    def __init__(self, operation):
        super().__init__()
        self.operation = operation
        self.signals = TaskSignals()

    def run(self):
        try:
            result = self.operation()
        except InputError as error:
            self.signals.completed.emit(None, str(error))
        except Exception:
            # Parser errors can echo scanned content. Do not expose a traceback or input data.
            self.signals.completed.emit(None, "CyberPro could not finish this action. Try a different input.")
        else:
            self.signals.completed.emit(result, "")


class Page(QWidget):
    def __init__(self, title, description, symbol, receipt_title, pool):
        super().__init__()
        self.pool = pool
        self.task = None
        self.on_success = None
        self.job_controls = []
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(21, 18, 21, 13)
        self.layout.setSpacing(10)

        self.status = label("", "Status", wrap=True)
        self.status.hide()
        self.layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.setAccessibleName("Working")
        self.progress.hide()
        self.layout.addWidget(self.progress)

        work = QFrame()
        work.setObjectName("WorkSurface")
        surface = QVBoxLayout(work)
        surface.setContentsMargins(1, 1, 1, 1)
        surface.setSpacing(0)

        header_frame = QFrame()
        header_frame.setObjectName("WorkHeader")
        header = QHBoxLayout(header_frame)
        header.setContentsMargins(15, 10, 15, 11)
        header.setSpacing(11)
        header.addWidget(icon_label(symbol, 24))
        headings = QVBoxLayout()
        headings.setSpacing(3)
        headings.addWidget(label(title, "Title", wrap=True))
        headings.addWidget(label(description, "Intro", wrap=True))
        header.addLayout(headings, 1)
        surface.addWidget(header_frame)

        self.work = QVBoxLayout()
        self.work.setContentsMargins(15, 12, 15, 12)
        self.work.setSpacing(10)
        surface.addLayout(self.work, 1)

        action_bar = QFrame()
        action_bar.setObjectName("ActionBar")
        self.actions = QHBoxLayout(action_bar)
        self.actions.setContentsMargins(14, 8, 14, 8)
        self.actions.setSpacing(8)
        surface.addWidget(action_bar)

        paper = ReceiptPaper()
        paper.setMinimumSize(300, 340)
        paper.setMaximumWidth(410)
        self.receipt = QVBoxLayout(paper)
        self.receipt.setContentsMargins(17, 15, 21, 23)
        self.receipt.setSpacing(9)
        stamp = QHBoxLayout()
        stamp.addWidget(label("CYBERPRO", "ReceiptBrand"))
        stamp.addStretch()
        stamp.addWidget(label(receipt_title, "ReceiptLabel"))
        self.receipt.addLayout(stamp)
        self.receipt.addWidget(ReceiptRule())

        body = QHBoxLayout()
        body.setSpacing(18)
        body.addWidget(work, 13)
        body.addWidget(paper, 7, Qt.AlignmentFlag.AlignTop)
        self.layout.addLayout(body, 1)

    def finish_layout(self, footnote):
        self.receipt.addStretch()
        self.receipt.addWidget(ReceiptRule())
        source = QHBoxLayout()
        source.addWidget(label("Source", "ReceiptLabel"))
        self.receipt_source = label("—", "ReceiptValue", wrap=True)
        self.receipt_source.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.receipt_source.setMaximumHeight(30)
        self.receipt_source.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        source.addWidget(self.receipt_source, 1)
        self.receipt.addLayout(source)

        footer = QHBoxLayout()
        footer.setSpacing(7)
        footer.addWidget(icon_label("info", 14, MUTED), 0, Qt.AlignmentFlag.AlignTop)
        footer.addWidget(label(footnote, "FinePrint", wrap=True), 1)
        self.layout.addLayout(footer)

    def show_receipt_source(self, name):
        self.receipt_source.setText(name)
        self.receipt_source.setToolTip(f"<qt>{escape(name)}</qt>")

    def show_status(self, message="", error=False):
        self.status.setProperty("error", error)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setText(message)
        self.status.setVisible(bool(message))

    def start_job(self, caption, operation, on_success):
        if self.task is not None:
            return
        self.on_success = on_success
        self.task = Task(operation)
        self.task.signals.completed.connect(self.task_done)
        for control in self.job_controls:
            control.setEnabled(False)
        self.show_status(caption)
        self.progress.show()
        self.pool.start(self.task)

    @Slot(object, str)
    def task_done(self, result, error):
        callback = self.on_success
        self.task = self.on_success = None
        self.progress.hide()
        for control in self.job_controls:
            control.setEnabled(True)
        self.show_status(error, error=bool(error))
        if not error:
            callback(result)
        self.refresh_actions()

    def refresh_actions(self):
        pass


class PhishingPage(Page):
    TITLES = ("Paste text", "Email file", "Screenshot")
    MODES = ("text", "eml", "image")

    def __init__(self, pool):
        super().__init__(
            "Phishing Detector",
            "Look for signs that a message may be trying to pressure or deceive you.",
            "mail", "MESSAGE CHECK", pool,
        )
        self.mode = "text"
        self.paths = {}
        modes = QHBoxLayout()
        modes.setSpacing(5)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        for index, title in enumerate(self.TITLES):
            toggle = QPushButton(title)
            toggle.setCheckable(True)
            toggle.setObjectName("Mode")
            self.mode_group.addButton(toggle, index)
            modes.addWidget(toggle)
            self.job_controls.append(toggle)
        modes.addStretch()
        self.work.addLayout(modes)
        self.mode_group.idClicked.connect(self.select_mode)
        self.mode_group.button(0).setChecked(True)

        self.inputs = QStackedWidget()
        self.message = QPlainTextEdit()
        self.message.setPlaceholderText("Paste the subject and message text here…")
        self.message.setAccessibleName("Message text")
        self.message.textChanged.connect(self.reset_assessment)
        self.inputs.addWidget(self.message)
        self.file_fields = {}
        self.file_columns = {}
        self.file_notes = {}
        for mode, heading, note in (
            ("eml", "Saved email path", "Choose an .eml export. CyberPro reads the subject, sender, message body and link addresses."),
            ("image", "Screenshot path", "Choose a PNG, JPEG, BMP or TIFF with English text. Check the extracted text for OCR errors."),
        ):
            pane = QWidget()
            column = QVBoxLayout(pane)
            column.setContentsMargins(0, 0, 0, 0)
            column.setSpacing(10)
            source = QHBoxLayout()
            field = path_field(heading)
            self.file_fields[mode] = field
            self.file_columns[mode] = column
            source.addWidget(field, 1)
            choose = button("Choose file…", self.choose_file)
            source.addWidget(choose)
            column.addLayout(source)
            self.file_notes[mode] = label(note, "Muted", wrap=True)
            column.addWidget(self.file_notes[mode])
            column.addStretch()
            self.inputs.addWidget(pane)
            self.job_controls.append(choose)
        self.work.addWidget(self.inputs, 1)

        self.demo = button("Load demo", self.load_demo, "Quiet")
        self.analyze = button("Analyze message", self.analyze_message, "Primary")
        self.actions.addWidget(self.demo)
        self.actions.addStretch()
        self.actions.addWidget(self.analyze)
        self.job_controls.extend((self.demo, self.analyze, self.message))

        self.preview = QWidget(self)
        preview = QVBoxLayout(self.preview)
        preview.setContentsMargins(0, 0, 0, 0)
        preview.setSpacing(6)
        preview.addWidget(label("EXTRACTED TEXT", "SourceKey"))
        self.extracted_subject = label("", "Subject", wrap=True)
        self.extracted_subject.setMaximumHeight(84)
        preview.addWidget(self.extracted_subject)
        self.extracted = QPlainTextEdit()
        self.extracted.setObjectName("ExtractedText")
        self.extracted.setReadOnly(True)
        self.extracted.setAccessibleName("Extracted message text")
        preview.addWidget(self.extracted, 1)

        self.verdict = label(style="ReceiptTitle", wrap=True)
        verdict_font = self.verdict.font()
        verdict_font.setCapitalization(QFont.Capitalization.AllUppercase)
        self.verdict.setFont(verdict_font)
        self.receipt.addWidget(self.verdict)
        total = QHBoxLayout()
        total.addWidget(label("Indicators found", "ReceiptLabel"))
        total.addStretch()
        self.indicator_count = label("—", "ReceiptMetric")
        total.addWidget(self.indicator_count)
        self.receipt.addLayout(total)
        self.receipt.addWidget(ReceiptRule())
        self.caption = label(style="Muted", wrap=True)
        self.receipt.addWidget(self.caption)

        self.indicator_scroll = QScrollArea()
        self.indicator_scroll.setObjectName("ReceiptScroll")
        self.indicator_scroll.viewport().setObjectName("IndicatorViewport")
        self.indicator_scroll.setWidgetResizable(True)
        self.indicator_scroll.setMinimumHeight(215)
        self.indicator_scroll.setMaximumHeight(245)
        indicator_pane = QWidget()
        indicator_pane.setObjectName("IndicatorPane")
        self.indicators = QVBoxLayout(indicator_pane)
        self.indicators.setSizeConstraint(QLayout.SizeConstraint.SetMinAndMaxSize)
        self.indicators.setContentsMargins(0, 0, 4, 0)
        self.indicators.setSpacing(0)
        self.indicators.addStretch()
        self.indicator_scroll.setWidget(indicator_pane)
        self.receipt.addWidget(self.indicator_scroll)
        self.finish_layout("Rules can miss deceptive messages or flag legitimate ones. Links and attachments stay unopened.")
        self.reset_assessment()

    def select_mode(self, index):
        self.mode = self.MODES[index]
        self.inputs.setCurrentIndex(index)
        if self.mode in self.file_columns:
            self.file_columns[self.mode].addWidget(self.preview, 1)
        self.reset_assessment()

    def choose_file(self):
        if self.mode == "eml":
            title, file_filter = "Choose an email", "Email files (*.eml);;All files (*)"
        else:
            title, file_filter = "Choose a screenshot", "Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff);;All files (*)"
        name, _ = QFileDialog.getOpenFileName(self, title, "", file_filter)
        if name:
            self.use_file(Path(name))

    def use_file(self, path):
        self.paths[self.mode] = path
        self.file_fields[self.mode].setText(str(path))
        self.reset_assessment()

    def load_demo(self):
        if self.mode == "text":
            try:
                self.message.setPlainText((SAMPLES / "message.txt").read_text(encoding="utf-8"))
            except OSError:
                self.show_status("Could not read the sample message. Check the samples folder.", error=True)
        else:
            self.use_file(SAMPLES / ("message.eml" if self.mode == "eml" else "message.png"))

    def reset_assessment(self):
        self.show_status()
        self.verdict.setText("Awaiting a message")
        self.verdict.setStyleSheet("")
        self.indicator_count.setText("—")
        self.caption.setText("Add a message to see which indicators CyberPro finds and why they matter.")
        self.caption.show()
        while self.indicators.count() > 1:
            self.indicators.takeAt(0).widget().deleteLater()
        self.indicator_scroll.hide()
        self.indicator_scroll.verticalScrollBar().setValue(0)
        self.set_extracted("")
        path = self.paths.get(self.mode)
        self.show_receipt_source("Pasted text" if self.mode == "text" else (path.name if path else "—"))

    def set_extracted(self, text, subject=""):
        self.extracted.setPlainText(text)
        self.extracted_subject.setText(subject)
        self.extracted_subject.setVisible(bool(subject))
        self.preview.setVisible(bool(text))
        if self.mode in self.file_notes:
            self.file_notes[self.mode].setVisible(not text)

    def analyze_message(self):
        self.reset_assessment()
        mode = self.mode
        if mode == "text":
            message = phishing.Message(self.message.toPlainText())
            self.start_job("Analyzing message…", lambda: phishing.assess(message), self.show_assessment)
            return
        path = self.paths.get(mode)
        if path is None:
            self.show_status("Choose an email or screenshot to analyze.", error=True)
            return
        reader = phishing.read_email if mode == "eml" else phishing.read_image
        caption = "Reading screenshot with offline OCR…" if mode == "image" else "Analyzing email…"
        self.start_job(caption, lambda: phishing.assess(reader(path)), self.show_assessment)

    def show_assessment(self, assessment):
        count = len(assessment.indicators)
        self.verdict.setText(assessment.level)
        self.verdict.setStyleSheet(f"color: {VERDICT_COLORS[assessment.level]};")
        self.indicator_count.setText(f"{count:02d}")
        self.caption.setText("The supported rules found no indicators in this message.")
        self.caption.setVisible(not count)
        self.indicator_scroll.setVisible(bool(count))
        for index, finding in enumerate(assessment.indicators):
            row = QWidget()
            details = QVBoxLayout(row)
            details.setContentsMargins(0, 2, 0, 3)
            details.setSpacing(2)
            toggle = QPushButton()
            toggle.setObjectName("IndicatorToggle")
            toggle.setCheckable(True)
            toggle.setAccessibleName(finding.name)
            details.addWidget(toggle)
            explanation = label(finding.explanation, "Muted", wrap=True)
            explanation.setContentsMargins(12, 0, 0, 5)
            explanation.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
            details.addWidget(explanation)
            details.addWidget(ReceiptRule(dotted=True))

            def show_explanation(expanded, toggle=toggle, explanation=explanation, name=finding.name):
                toggle.setText(("▾  " if expanded else "▸  ") + name)
                explanation.setVisible(expanded)

            toggle.setChecked(index == 0)
            toggle.toggled.connect(show_explanation)
            show_explanation(toggle.isChecked())
            self.indicators.insertWidget(index, row)
        if self.mode == "image":
            self.set_extracted(assessment.message.text)
        elif self.mode == "eml":
            message = assessment.message
            parts = [f"From: {message.sender}" if message.sender else "",
                     f"Subject: {message.subject}" if message.subject else "", message.text]
            self.set_extracted("\n".join(part for part in parts if part), subject=message.subject)


class PrivacyPage(Page):
    def __init__(self, pool):
        super().__init__(
            "Document Privacy Checker",
            "Find sensitive-looking text in a PDF and choose what to remove from a copy.",
            "file", "PDF PRIVACY CHECK", pool,
        )
        self.path = None
        self.report = None
        self.work.addWidget(label("TEXT-BASED PDF", "SourceKey"))
        source = QHBoxLayout()
        self.file = path_field("Choose a PDF file")
        source.addWidget(self.file, 1)
        choose = button("Choose PDF…", self.choose_file)
        source.addWidget(choose)
        self.work.addLayout(source)

        self.work.addWidget(label("Potential privacy findings", "SectionTitle"))
        self.results = table(("Redact", "Page", "Type", "Matched text"), 3)
        for column, width in enumerate((67, 60, 145)):
            self.results.setColumnWidth(column, width)
        self.results.setAccessibleName("Selectable PDF privacy findings")
        self.results.itemChanged.connect(self.refresh_actions)
        self.work.addWidget(self.results, 1)

        demo = button("Load demo", lambda: self.use_file(SAMPLES / "contact-sheet.pdf"), "Quiet")
        scan = button("Check PDF", self.scan_file, "Primary")
        self.actions.addWidget(demo)
        self.actions.addStretch()
        self.actions.addWidget(scan)

        self.receipt_heading = label("Awaiting a PDF", "ReceiptTitle", wrap=True)
        self.summary = label("Check a PDF to list email addresses, phone numbers, and student IDs.", "Muted", wrap=True)
        self.receipt.addWidget(self.receipt_heading)
        self.receipt.addWidget(self.summary)
        self.receipt.addWidget(ReceiptRule())
        selection = QHBoxLayout()
        selection.addWidget(label("Redaction", "ReceiptLabel"))
        selection.addStretch()
        self.selection_label = label("0 selected", "ReceiptValue")
        selection.addWidget(self.selection_label)
        self.receipt.addLayout(selection)

        bulk = QHBoxLayout()
        bulk.setSpacing(7)
        self.select_all = button("Select all", lambda: self.select_findings(CHECKED))
        self.clear = button("Clear selection", lambda: self.select_findings(UNCHECKED))
        bulk.addWidget(self.select_all)
        bulk.addWidget(self.clear)
        bulk.addStretch()
        self.receipt.addLayout(bulk)
        self.save = button("Save redacted copy…", self.save_copy, "Primary")
        self.receipt.addWidget(self.save)

        self.job_controls.extend((choose, demo, scan, self.results, self.select_all, self.clear, self.save))
        self.finish_layout("Patterns can miss sensitive data. Review the exported copy before sharing. Scanned pages and PDF metadata are outside this check.")
        self.refresh_actions()

    def choose_file(self):
        name, _ = QFileDialog.getOpenFileName(self, "Choose a text-based PDF", "", "PDF files (*.pdf);;All files (*)")
        if name:
            self.use_file(Path(name))

    def use_file(self, path):
        self.path = path
        self.file.setText(str(path))
        self.show_receipt_source(path.name)
        self.show_status()
        self.clear_report()

    def clear_report(self):
        self.report = None
        self.results.setRowCount(0)
        self.receipt_heading.setText("Awaiting a PDF")
        self.summary.setText("Check a PDF to list email addresses, phone numbers, and student IDs.")
        self.refresh_actions()

    def scan_file(self):
        self.clear_report()
        path = self.path
        if path is None:
            self.show_status("Choose a PDF to check.", error=True)
            return
        self.start_job("Checking PDF page text…", lambda: privacy.inspect_pdf(path), self.show_report)

    def show_report(self, report):
        self.report = report
        self.receipt_heading.setText("PDF checked")
        count = len(report.findings)
        summary = f"{count} potential finding{'s' if count != 1 else ''} across {report.pages} page{'s' if report.pages != 1 else ''}."
        if report.textless_pages:
            summary += f" {report.textless_pages} page(s) had no extractable text."
        if report.skipped_lines:
            summary += f" {report.skipped_lines} rotated or vertical line(s) skipped."
        if count:
            summary += " Tick the Redact box beside each item you want to remove."
        self.summary.setText(summary)
        self.results.blockSignals(True)
        self.results.setRowCount(count)
        for row, finding in enumerate(report.findings):
            table_row(self.results, row, ("", finding.page + 1, finding.kind, finding.value))
            check = self.results.item(row, 0)
            check.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            check.setCheckState(UNCHECKED)
        self.results.blockSignals(False)
        self.refresh_actions()

    def select_findings(self, state):
        self.results.blockSignals(True)
        for row in range(self.results.rowCount()):
            self.results.item(row, 0).setCheckState(state)
        self.results.blockSignals(False)
        self.refresh_actions()

    def selected_rows(self):
        return tuple(row for row in range(self.results.rowCount()) if self.results.item(row, 0).checkState() == CHECKED)

    def refresh_actions(self):
        count = len(self.selected_rows())
        self.selection_label.setText(f"{count} selected")
        ready = self.task is None and self.report is not None
        self.select_all.setEnabled(ready and count < self.results.rowCount())
        self.clear.setEnabled(ready and bool(count))
        self.save.setEnabled(ready and bool(count))

    def save_copy(self):
        selected = self.selected_rows()
        report = self.report
        if not report or not selected:
            return
        proposed = report.source.with_name(report.source.stem + "-redacted.pdf")
        name, _ = QFileDialog.getSaveFileName(
            self, "Save a separate redacted PDF", str(proposed), "PDF files (*.pdf)",
            options=QFileDialog.Option.DontConfirmOverwrite,
        )
        if not name:
            return
        destination = Path(name)
        if not destination.suffix:
            destination = destination.with_suffix(".pdf")
        self.start_job(
            "Removing selected page text and saving a separate copy…",
            lambda: privacy.redact_pdf(report, selected, destination),
            lambda count: self.show_status(
                f"Saved {destination.name} with {count} selected occurrence{'s' if count != 1 else ''} removed. "
                f"Folder: {destination.parent}"
            ),
        )


class ScannerPage(Page):
    def __init__(self, pool):
        super().__init__(
            "Source Code Scanner",
            "Check a project folder for possible credentials and unsafe certificate settings.",
            "folder", "SOURCE SCAN", pool,
        )
        self.path = None
        self.work.addWidget(label("PROJECT FOLDER", "SourceKey"))
        source = QHBoxLayout()
        self.folder = path_field("Choose a project folder")
        source.addWidget(self.folder, 1)
        choose = button("Choose folder…", self.choose_folder)
        source.addWidget(choose)
        self.work.addLayout(source)

        self.work.addWidget(label("Potential source findings", "SectionTitle"))
        self.results = table(("File path", "Line", "Finding"), 0)
        self.results.setColumnWidth(1, 55)
        self.results.setColumnWidth(2, 278)
        self.results.setAccessibleName("Source code findings")
        self.results.currentCellChanged.connect(self.show_detail)
        self.work.addWidget(self.results, 1)

        demo = button("Load demo", lambda: self.use_folder(SAMPLES / "demo_project"), "Quiet")
        scan = button("Scan project", self.scan_project, "Primary")
        self.actions.addWidget(demo)
        self.actions.addStretch()
        self.actions.addWidget(scan)

        self.receipt_heading = label("Awaiting a folder", "ReceiptTitle", wrap=True)
        self.summary = label("Scan a folder to review findings by file and line number.", "Muted", wrap=True)
        self.detail = label("Select a finding to see what to review.", "Muted", wrap=True)
        self.receipt.addWidget(self.receipt_heading)
        self.receipt.addWidget(self.summary)
        self.receipt.addWidget(ReceiptRule())
        self.receipt.addWidget(label("FINDING DETAILS", "ReceiptLabel"))
        self.receipt.addWidget(self.detail)

        self.findings = []
        self.job_controls.extend((choose, demo, scan))
        self.finish_layout("Matched secret values are masked. CyberPro reads source files without changing them. A clean scan cannot guarantee secure code.")

    def choose_folder(self):
        name = QFileDialog.getExistingDirectory(self, "Choose a project folder")
        if name:
            self.use_folder(Path(name))

    def use_folder(self, path):
        self.path = path
        self.folder.setText(str(path))
        self.show_receipt_source(path.name or str(path))
        self.show_status()
        self.clear_results()

    def clear_results(self):
        self.findings = []
        self.results.setRowCount(0)
        self.receipt_heading.setText("Awaiting a folder")
        self.detail.setText("Select a finding to see what to review.")
        self.summary.setText("Scan a folder to review findings by file and line number.")

    def scan_project(self):
        self.clear_results()
        path = self.path
        if path is None:
            self.show_status("Choose a project folder to scan.", error=True)
            return
        self.start_job("Scanning supported files locally…", lambda: scanner.scan_folder(path), self.show_report)

    def show_report(self, report):
        self.findings = report.findings
        count = len(self.findings)
        parts = [
            f"{count} potential finding{'s' if count != 1 else ''}",
            f"{report.files} file{'s' if report.files != 1 else ''} checked",
        ]
        skipped = (
            (report.excluded, "excluded"),
            (report.unsupported, "unsupported"),
            (report.binary_or_encoding, "binary or encoding"),
            (report.oversized, "over size limit"),
            (report.unreadable, "unreadable"),
        )
        parts.extend(f"{number} {reason}" for number, reason in skipped if number)
        self.summary.setText("  ·  ".join(parts))
        if report.limit_reached:
            self.receipt_heading.setText("Partial results")
            self.show_status("A scan limit was reached. These are partial results. Choose a smaller folder to check more files.", error=True)
        elif not report.files:
            self.receipt_heading.setText("No files checked")
            self.show_status("No readable supported source files were found in this folder.", error=True)
        else:
            self.receipt_heading.setText("Scan complete")
        self.results.setRowCount(count)
        for row, finding in enumerate(self.findings):
            verdict = finding.kind + (" · masked" if finding.masked else "")
            table_row(self.results, row, (finding.path, finding.line, verdict))
        if count:
            self.results.selectRow(0)

    def show_detail(self, row, _column, _previous_row, _previous_column):
        if 0 <= row < len(self.findings):
            finding = self.findings[row]
            self.detail.setText(finding.detail + (" Value hidden." if finding.masked else ""))
        else:
            self.detail.setText("Select a finding to see what to review.")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CyberPro")
        self.setWindowIcon(icon("logo", 32))
        self.setMinimumSize(940, 635)
        self.resize(1180, 730)
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)

        shell = QWidget()
        shell.setObjectName("Shell")
        self.setCentralWidget(shell)
        layout = QVBoxLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        chrome = QFrame()
        chrome.setObjectName("TopBar")
        bar = QHBoxLayout(chrome)
        bar.setContentsMargins(21, 4, 21, 5)
        bar.setSpacing(7)
        bar.addWidget(icon_label("logo", 23))
        bar.addWidget(label("CyberPro", "Brand"))
        bar.addSpacing(16)

        self.pages = QStackedWidget()
        self.navigation = QButtonGroup(self)
        self.navigation.setExclusive(True)
        pages = (
            ("Phishing Detector", PhishingPage(self.pool)),
            ("Document Privacy Checker", PrivacyPage(self.pool)),
            ("Source Code Scanner", ScannerPage(self.pool)),
        )
        for index, (title, page) in enumerate(pages):
            nav = QPushButton(title)
            nav.setToolTip(f"{title} · Ctrl+{index + 1}")
            nav.setObjectName("Nav")
            nav.setCheckable(True)
            bar.addWidget(nav)
            self.navigation.addButton(nav, index)
            self.pages.addWidget(page)
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index + 1}"), self)
            shortcut.activated.connect(nav.click)

        self.navigation.button(0).setChecked(True)
        self.navigation.idClicked.connect(self.pages.setCurrentIndex)
        bar.addStretch()
        bar.addWidget(icon_label("dot", 13, MUTED))
        local = label("Offline", "Offline")
        local.setToolTip("Files stay on this device.")
        bar.addWidget(local)
        layout.addWidget(chrome)
        layout.addWidget(self.pages, 1)

    def closeEvent(self, event):
        active = [page for page in (self.pages.widget(i) for i in range(self.pages.count())) if page.task]
        if active:
            page = active[0]
            self.pages.setCurrentWidget(page)
            self.navigation.button(self.pages.currentIndex()).setChecked(True)
            page.show_status("Waiting for the current action to finish. You can close CyberPro when it completes.")
            event.ignore()
        else:
            super().closeEvent(event)


def create_application():
    app = QApplication([])
    app.setApplicationName("CyberPro")
    app.setStyle("Fusion")
    families = ["Segoe UI", "Arial"] if sys.platform == "win32" else ["Cantarell", "DejaVu Sans"]
    font = QFont()
    font.setFamilies(families)
    font.setPointSize(10)
    app.setFont(font)
    palette = QPalette()
    for role, color in PALETTE.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    return app
