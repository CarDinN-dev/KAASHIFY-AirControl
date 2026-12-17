"""Native Qt presentation for the tracking feed and desktop surfaces."""

from math import isfinite
from pathlib import Path

import cv2
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from .gestures import EDGES

ASSETS = Path(__file__).with_name("assets")

DARK = {
    "base": "#10131c", "side": "#151925", "panel": "#1a2030", "border": "#637392",
    "ink": "#eef2fc", "muted": "#a6b4ce", "accent": "#a4b4ff", "strong": "#c0cbff",
    "button": "#a7b8ff", "button_ink": "#111832", "hover": "#27334c", "track": "#090f19",
}
LIGHT = {
    "base": "#f1f4fb", "side": "#e7ecf8", "panel": "#ffffff", "border": "#7887a1",
    "ink": "#151f35", "muted": "#485976", "accent": "#344db3", "strong": "#233d9a",
    "button": "#334eb4", "button_ink": "#ffffff", "hover": "#dce5ff", "track": "#e1e8fa",
}


def style(theme):
    p = dict(DARK if theme == "Dark" else LIGHT)
    p["chevron"] = (ASSETS / "chevron.png").as_posix()
    return """
    QWidget { font-family: 'Segoe UI Variable', 'Segoe UI'; font-size: 14px; color: %(ink)s; }
    QMainWindow, #MainArea, #Page, QScrollArea, #KeyboardBody { background: %(base)s; }
    #Navigation, #TopBar { background: %(side)s; }
    #Navigation { border-right: 1px solid %(border)s; }
    #TopBar { border-bottom: 1px solid %(border)s; }
    #Brand { font-size: 23px; font-weight: 700; }
    #Logo { background: #f5f8ff; border-radius: 7px; padding: 4px; }
    #Wordmark { font-size: 10px; letter-spacing: 2px; font-weight: 700; color: %(accent)s; }
    #Heading { font-size: 30px; font-weight: 680; }
    #HeroTitle { font-size: 33px; font-weight: 700; }
    #Section { font-size: 18px; font-weight: 650; }
    #Metric { font-size: 25px; font-weight: 650; color: %(strong)s; }
    #Muted, #Caption { color: %(muted)s; }
    #Caption { font-size: 12px; }
    #State { color: %(accent)s; font-size: 13px; font-weight: 650; }
    QFrame#Card, QFrame#Confirmation { background: %(panel)s; border: 1px solid %(border)s; border-radius: 14px; }
    QFrame#Confirmation { border: 2px solid %(accent)s; }
    QLabel#Approval { color: %(ink)s; background: %(panel)s; padding: 6px; font-size: 14px; }
    QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 24px; }
    QListWidget { outline: none; background: %(panel)s; border: 1px solid %(border)s; border-radius: 8px; padding: 4px; }
    QListWidget#NavList { background: transparent; border: none; padding: 0; }
    QListWidget#NavList::item { padding: 4px 8px; font-size: 13px; }
    QListWidget::item { padding: 6px 10px; margin: 1px 0; border-radius: 6px; }
    QListWidget::item:selected, QListWidget::item:hover { background: %(hover)s; color: %(ink)s; }
    QListWidget::item:selected { border-left: 2px solid %(accent)s; }
    QPushButton, QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
        background: %(side)s; border: 1px solid %(border)s; border-radius: 7px; padding: 6px 10px;
        min-height: 23px; selection-background-color: %(hover)s;
    }
    QPushButton:hover, QComboBox:hover { background: %(hover)s; }
    QPushButton:focus, QCheckBox:focus, QLineEdit:focus, QListWidget:focus, QComboBox:focus,
    QSpinBox:focus, QDoubleSpinBox:focus { border: 1px solid %(accent)s; }
    QPushButton[primary="true"] { background: %(button)s; color: %(button_ink)s; font-weight: 650; }
    QPushButton[primary="true"]:focus { border: 2px solid %(button_ink)s; }
    QPushButton[primary="true"]:hover { background: %(strong)s; }
    QPushButton:disabled, QComboBox:disabled, QLineEdit:disabled { color: %(muted)s; background: %(base)s; }
    QComboBox { padding-right: 23px; }
    QComboBox::drop-down { border: none; width: 21px; }
    QComboBox::down-arrow { image: url("%(chevron)s"); width: 10px; height: 6px; }
    QComboBox QAbstractItemView, QMenu, QDialog { background: %(side)s; color: %(ink)s; selection-background-color: %(hover)s; }
    QScrollArea { border: 0; }
    QScrollBar:vertical { background: %(base)s; width: 10px; margin: 2px; }
    QScrollBar::handle:vertical { background: %(border)s; min-height: 24px; border-radius: 4px; }
    QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
    QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
    QToolTip { background: %(side)s; color: %(ink)s; border: 1px solid %(border)s; padding: 4px; }
    """ % p


def label(value, role="", wrap=False):
    widget = QLabel(value)
    widget.setObjectName(role)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setWordWrap(wrap)
    return widget


def logo(icon, size):
    widget = label("", "Logo")
    widget.setPixmap(icon.pixmap(size, size))
    widget.setAccessibleName("KAASHIFY")
    widget.setFixedSize(size + 8, size + 8)
    return widget


def card(title=None):
    frame = QFrame()
    frame.setObjectName("Card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 15, 18, 15)
    layout.setSpacing(8)
    if title:
        layout.addWidget(label(title, "Section"))
    return frame, layout


ILLUSTRATION = (
    (.46, .83), (.38, .73), (.33, .62), (.27, .56), (.22, .54),
    (.46, .54), (.41, .40), (.38, .30), (.36, .21),
    (.51, .51), (.50, .36), (.50, .24), (.50, .15),
    (.56, .53), (.59, .39), (.61, .29), (.63, .21),
    (.61, .58), (.66, .48), (.70, .40), (.73, .34),
)


class Preview(QWidget):
    def __init__(self, artwork=False, landmarks_only=False):
        super().__init__()
        self.artwork = artwork
        self.landmarks_only = landmarks_only
        self.image = None
        self.hands = ()
        self.bounds = None
        self.message = "Camera disabled"
        self.theme = "Dark"
        self.setMinimumHeight(78 if landmarks_only else 164 if artwork else 280)
        self.setAccessibleName("Hand illustration" if artwork else "Hand tracking camera preview")

    def show_snapshot(self, snapshot, skeleton, message, bounds=None):
        if snapshot is None:
            self.hands, self.image = (), None
        else:
            frame = cv2.cvtColor(snapshot.frame, cv2.COLOR_BGR2RGB)
            height, width = frame.shape[:2]
            self.image = QImage(frame.data, width, height, frame.strides[0], QImage.Format.Format_RGB888).copy()
            self.hands = snapshot.hands if skeleton else ()
        self.message, self.bounds = message, bounds
        self.update()

    def draw_hand(self, painter, points, rect, color, thickness=2):
        coords = [QPointF(rect.x() + x * rect.width(), rect.y() + y * rect.height()) for x, y, *_ in points]
        painter.setPen(QPen(QColor(color), thickness, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        for a, b in EDGES:
            painter.drawLine(coords[a], coords[b])
        painter.setBrush(QColor(color))
        painter.setPen(Qt.PenStyle.NoPen)
        for i, point in enumerate(coords):
            radius = thickness * (1.65 if i in {0, 4, 8, 12, 16, 20} else 1.05)
            painter.drawEllipse(point, radius, radius)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = DARK if self.theme == "Dark" else LIGHT
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)
        painter.setClipPath(path)
        painter.fillRect(rect, QColor(palette["track"]))
        if self.artwork:
            side = min(rect.width(), rect.height())
            region = QRectF(rect.center().x() - side / 2, rect.center().y() - side / 2, side, side)
            grid = QColor(palette["accent"])
            grid.setAlpha(42)
            painter.setPen(QPen(grid, 1))
            for tick in range(0, 11):
                offset = side * tick / 10
                painter.drawLine(QPointF(region.x() + offset, region.y()),
                                 QPointF(region.x() + offset, region.bottom()))
                painter.drawLine(QPointF(region.x(), region.y() + offset),
                                 QPointF(region.right(), region.y() + offset))
            for radius in (.31, .42):
                painter.drawEllipse(region.center(), side * radius, side * radius)
            self.draw_hand(painter, ILLUSTRATION, region, palette["accent"])
            return
        if self.landmarks_only:
            for hand in self.hands:
                self.draw_hand(painter, hand.points, rect,
                               palette["accent"] if hand.side == "Right" else "#49b9a2", 1.5)
            return
        if self.image is not None:
            size = self.image.size().scaled(rect.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRectF(rect.center().x() - size.width() / 2, rect.center().y() - size.height() / 2,
                            size.width(), size.height())
            painter.drawImage(target, self.image)
            for hand in self.hands:
                self.draw_hand(painter, hand.points, target, "#aebaff" if hand.side == "Right" else "#a0f1df")
                x, y = hand.points[0][:2]
                tag = QRectF(target.x()+max(0, min(target.width()-55, x*target.width()-27)),
                             target.y()+max(0, min(target.height()-24, y*target.height())), 55, 24)
                painter.fillRect(tag, QColor("#10131c"))
                painter.setPen(QColor("#ffffff"))
                painter.drawText(tag, Qt.AlignCenter, hand.side)
            if self.bounds:
                l, t, r, b = self.bounds
                painter.setPen(QPen(QColor("#ccdeff"), 2, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(QRectF(target.x() + l * target.width(), target.y() + t * target.height(),
                                        (r - l) * target.width(), (b - t) * target.height()))
        else:
            painter.setPen(QColor(palette["muted"]))
            painter.setFont(QFont("Segoe UI", 11))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.message)


class RateChart(QWidget):
    def __init__(self):
        super().__init__()
        self.values = []
        self.theme = "Dark"
        self.setMinimumHeight(150)
        self.setAccessibleName("Camera and inference frame rate over the last minute")

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        p = DARK if self.theme == "Dark" else LIGHT
        region = QRectF(self.rect()).adjusted(43, 12, -13, -24)
        highest = max(30, max((v for row in self.values for v in row if isfinite(v)), default=0))
        top = 15 * (1 + int(highest / 15))
        for index in range(4):
            y = region.top() + index * region.height() / 3
            painter.setPen(QPen(QColor(p["border"]), 1))
            painter.drawLine(QPointF(region.left(), y), QPointF(region.right(), y))
            painter.setPen(QColor(p["muted"]))
            painter.drawText(QPointF(3, y + 4), f"{round(top * (1 - index / 3))}")
        for column, color in enumerate((p["accent"], "#38a992")):
            path = QPainterPath()
            for index, row in enumerate(self.values):
                point = QPointF(region.left() + index * region.width() / 59,
                                region.bottom() - row[column] / top * region.height())
                (path.moveTo if index == 0 else path.lineTo)(point)
            painter.setPen(QPen(QColor(color), 2, Qt.PenStyle.DashLine if column else Qt.PenStyle.SolidLine))
            painter.drawPath(path)
        painter.setPen(QColor(p["muted"]))
        painter.drawText(QPointF(region.left(), region.bottom() + 19),
                         "Camera (solid)  /  Inference (dashed)  ·  FPS" if self.values else "Start tracking to collect a rate history.")
