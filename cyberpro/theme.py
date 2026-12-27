"""Scan Receipt palette, native line icons, and paper surface."""

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget


INK = "#23243c"
MUTED = "#525671"
PAPER = "#fffdf4"
VERDICT_COLORS = {
    "High concern": "#9e2b49",
    "Suspicious": "#805112",
    "No indicators found": "#27604e",
}

PALETTE = {
    "Window": "#eeedf8",
    "WindowText": INK,
    "Base": "#fcfbff",
    "AlternateBase": "#f0eff9",
    "Text": INK,
    "Button": "#eeedf8",
    "ButtonText": INK,
    "Highlight": "#d9dcfa",
    "HighlightedText": INK,
    "PlaceholderText": MUTED,
}

STYLE = """
QWidget { color: #23243c; font-size: 14px; }
QWidget#Shell { background: #d7d9ef; }
QFrame#TopBar { background: #eeedf8; border-bottom: 1px solid #a3a7c5; }
QLabel { background: transparent; }
QLabel#Brand { font-size: 18px; font-weight: 750; }
QLabel#Offline, QLabel#ReceiptLabel, QLabel#SourceKey {
    font-family: "DejaVu Sans Mono", Consolas, monospace;
    font-size: 11px;
    color: #4d506b;
}
QLabel#Title { font-size: 22px; font-weight: 750; }
QLabel#Intro, QLabel#Muted { color: #4d506b; font-size: 13px; }
QLabel#SectionTitle { font-size: 15px; font-weight: 700; }
QLabel#Subject { font-size: 37px; font-weight: 750; }
QLabel#FinePrint { color: #474c67; font-size: 12px; }
QLabel#Status { background: #eeedf8; border: 1px solid #a3a7c5; padding: 7px 10px; }
QLabel#Status[error="true"] { color: #80243e; background: #ffedf3; border-color: #c47f94; }
QFrame#WorkSurface { background: #eeedf8; border: 1px solid #a3a7c5; }
QFrame#WorkHeader { border-bottom: 1px solid #b3b6d1; }
QFrame#ActionBar { border-top: 1px solid #b3b6d1; }
QLabel#ReceiptBrand, QLabel#ReceiptTitle, QLabel#ReceiptValue, QLabel#ReceiptMetric {
    font-family: "DejaVu Sans Mono", Consolas, monospace;
    font-weight: 700;
}
QLabel#ReceiptBrand, QLabel#ReceiptValue { font-size: 11px; }
QLabel#ReceiptTitle { font-size: 29px; }
QLabel#ReceiptMetric { font-size: 21px; }
QPushButton { background: transparent; border: 1px solid #a1a4bd;
              padding: 7px 11px; min-height: 16px; font-weight: 650; }
QPushButton:hover { background: #e2e3f4; border-color: #777caa; }
QPushButton:pressed { background: #d6d9f1; }
QPushButton:focus { border-color: #524ca3; }
QPushButton:disabled { color: #5d6078; background: #e8e8f1; border-color: #bcc0d3; }
QPushButton#Primary { background: #262747; color: #fffdfb; border-color: #262747; font-weight: 750; }
QPushButton#Primary:hover { background: #3b3c65; border-color: #3b3c65; }
QPushButton#Primary:pressed { background: #18192f; border-color: #18192f; }
QPushButton#Primary:focus { border: 2px solid #776dd1; padding: 6px 10px; }
QPushButton#Primary:disabled { background: #e5e5ef; color: #595c76; border-color: #b7b9cd; }
QPushButton#Quiet { border-color: transparent; }
QPushButton#Quiet:focus { border-color: #524ca3; }
QPushButton#Mode { background: transparent; border-color: transparent; padding: 5px 9px;
                   font-size: 13px; color: #4a4f69; }
QPushButton#Mode:hover { background: #e2e3f4; }
QPushButton#Mode:checked { background: #dedff4; border-color: #adafd1; color: #282949; }
QPushButton#Mode:focus { border-color: #524ca3; }
QPushButton#Nav { padding: 10px 11px; border-color: transparent; color: #4b4e68; }
QPushButton#Nav:checked { color: #20213f; font-weight: 750; border-bottom: 2px solid #272849; }
QPushButton#Nav:hover { background: #e4e5f5; }
QPushButton#Nav:focus { border-color: #7774b5; }
QPushButton#IndicatorToggle {
    color: #2b2c43; border-color: transparent; padding: 4px 0; text-align: left;
    font-family: "DejaVu Sans Mono", Consolas, monospace;
    font-size: 12px; font-weight: 700;
}
QPushButton#IndicatorToggle:hover { background: #f3efdf; }
QPushButton#IndicatorToggle:focus { border-color: #7774b5; }
QPlainTextEdit, QLineEdit, QTableWidget {
    background: #fcfbff; border: 1px solid #a3a7c5;
    selection-background-color: #d9dcfa; selection-color: #23243c;
}
QLineEdit, QPlainTextEdit { padding: 7px 9px; }
QLineEdit#SourcePath { font-family: "DejaVu Sans Mono", Consolas, monospace; font-size: 12px; }
QPlainTextEdit#ExtractedText { background: #f5f4fc; }
QPlainTextEdit:focus, QLineEdit:focus, QTableWidget:focus { border-color: #524ca3; }
QTableWidget { alternate-background-color: #f0eff9; }
QTableWidget::item { padding: 4px 8px; border-bottom: 1px solid #d5d6e8; }
QTableWidget::indicator:unchecked { background: #fcfbff; border: 1px solid #6b6e89; }
QHeaderView::section { background: #e2e3f3; color: #333650; padding: 7px 8px;
                      border: 0; border-bottom: 1px solid #a3a7c5; font-weight: 700; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 0; }
QScrollBar:horizontal { background: transparent; height: 11px; margin: 0; }
QScrollBar::handle { background: #a2a5bf; min-width: 24px; min-height: 24px; margin: 2px; }
QScrollBar::handle:hover { background: #7d81a2; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QScrollArea#ReceiptScroll, QWidget#IndicatorPane, QWidget#IndicatorViewport { background: transparent; border: 0; }
QProgressBar { border: 0; background: #bfc2df; }
QProgressBar::chunk { background: #555789; }
QToolTip { color: #23243c; background: #fffdf4; border: 1px solid #a3a7c5; padding: 4px; }
"""


class ReceiptPaper(QWidget):
    """Draw the perforated bottom and offset shadow behind ordinary Qt controls."""

    def paintEvent(self, event):
        right = self.width() - 4
        bottom = self.height() - 10
        teeth = max(1, round(right / 13))
        step = right / teeth
        paper = QPainterPath(QPointF(0, 0))
        paper.lineTo(right, 0)
        paper.lineTo(right, bottom)
        for tooth in range(teeth, 0, -1):
            paper.lineTo((tooth - 0.5) * step, bottom + 6)
            paper.lineTo((tooth - 1) * step, bottom)
        paper.closeSubpath()

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillPath(paper.translated(3, 3), QColor("#b4b7d4"))
        painter.fillPath(paper, QColor(PAPER))


class ReceiptRule(QWidget):
    def __init__(self, dotted=False):
        super().__init__()
        self.setFixedHeight(1)
        self.pen = QPen(
            QColor("#8c8fa3" if dotted else "#74788e"),
            1,
            Qt.PenStyle.DotLine if dotted else Qt.PenStyle.DashLine,
        )

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self.pen)
        painter.drawLine(0, 0, self.width(), 0)


def icon(kind: str, size: int, color: str = INK) -> QIcon:
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(size / 24, size / 24)
    if kind == "logo":
        painter.fillRect(QRectF(0, 0, 24, 24), QColor(INK))
        painter.translate(3, 3)
        painter.scale(0.75, 0.75)
        color = PAPER

    pen = QPen(QColor(color), 1.55)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)

    def path(points):
        curve = QPainterPath(QPointF(*points[0]))
        for point in points[1:]:
            curve.lineTo(*point)
        painter.drawPath(curve)

    if kind == "logo":
        path([(12, 2), (21, 6), (21, 12), (18, 17), (12, 22), (6, 17), (3, 12), (3, 6), (12, 2)])
        path([(8, 12), (11, 15), (16, 9.5)])
    elif kind == "mail":
        painter.drawRect(QRectF(3, 5, 18, 14))
        path([(3, 6), (12, 13), (21, 6)])
    elif kind == "file":
        path([(6, 3), (14, 3), (19, 8), (19, 21), (6, 21), (6, 3)])
        path([(14, 3), (14, 8), (19, 8)])
    elif kind == "folder":
        path([(3, 19), (3, 6), (9, 6), (11, 8), (21, 8), (21, 19), (3, 19)])
    elif kind == "dot":
        painter.setBrush(QColor(color))
        painter.drawEllipse(QPointF(12, 12), 4, 4)
    elif kind == "info":
        painter.drawEllipse(QPointF(12, 12), 9, 9)
        painter.drawPoint(QPointF(12, 7.5))
        path([(12, 11), (12, 16)])
    painter.end()
    return QIcon(pixmap)
