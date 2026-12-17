"""Non-activating on-screen English keyboard and optional dwell."""

from time import perf_counter as monotonic

from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QHBoxLayout, QProgressBar, QPushButton, QVBoxLayout, QWidget

from . import PRODUCT
from .pages import button
from .visuals import label, logo

ROWS = (
    "`1234567890-=", "qwertyuiop[]\\", "asdfghjkl;'", "zxcvbnm,./",
)
SHIFT = dict(zip("`1234567890-=[]\\;',./", '~!@#$%^&*()_+{}|:"<>?'))


class Keyboard(QWidget):
    def __init__(self, app):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint |
                         Qt.WindowType.WindowDoesNotAcceptFocus)
        self.app = app
        self.setObjectName("KeyboardBody")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle(f"{PRODUCT} Keyboard")
        self.setWindowIcon(app.windowIcon())
        self.modifiers = {}
        self.letters = {}
        self.hover = None
        self.hover_time = 0.0
        self.dwelled = False
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(12, 10, 12, 11)
        top = QHBoxLayout()
        top.addWidget(logo(self.windowIcon(), 20))
        top.addWidget(label(self.windowTitle(), "Section"), 1)
        top.addWidget(button("Hide", self.hide))
        self.layout.addLayout(top)
        self.progress = QProgressBar()
        self.progress.setAccessibleName("Dwell progress")
        self.progress.setFixedHeight(7)
        self.progress.setTextVisible(False)
        self.layout.addWidget(self.progress)
        self.destination = label("Focus a target app · Move away to cancel dwell", "Caption")
        self.layout.addWidget(self.destination)
        for index, chars in enumerate(ROWS):
            row = QHBoxLayout()
            for char in chars:
                key = button(char, lambda checked=False, value=char: self.press(value))
                self.letters[char] = key
                row.addWidget(key)
            if index == 0:
                row.addWidget(button("Backspace", lambda: self.press("BACKSPACE")))
            if index == 2:
                row.addWidget(button("Enter", lambda: self.press("ENTER")))
            self.layout.addLayout(row)
        row = QHBoxLayout()
        for name in ("CTRL", "ALT", "SHIFT", "WIN"):
            item = button(name.title(), self.update_labels)
            item.setCheckable(True)
            self.modifiers[name] = item
            row.addWidget(item)
        row.addWidget(button("Space", lambda: self.press("SPACE")), 2)
        row.addWidget(button("Tab", lambda: self.press("TAB")))
        row.addWidget(button("Esc", lambda: self.press("ESC")))
        self.layout.addLayout(row)

    def update_labels(self):
        shift = self.modifiers["SHIFT"].isChecked()
        for char, button_widget in self.letters.items():
            value = SHIFT.get(char, char.upper()) if shift else char
            button_widget.setText(value)
            button_widget.setAccessibleName(value)

    def press(self, key):
        if not self.app.keyboard_target():
            return
        modifiers = [name for name, item in self.modifiers.items() if item.isChecked()]
        try:
            if len(key) == 1 and not set(modifiers) - {"SHIFT"}:
                value = SHIFT.get(key, key.upper()) if "SHIFT" in modifiers else key
                self.app.output.type_character(value)
            elif key.isalnum() or key in {"-", "="}:
                key = {"-": "MINUS", "=": "PLUS"}.get(key, key.upper())
                self.app.output.shortcut("+".join((*modifiers, key)))
            else:
                self.app.notify("Use printable symbols without Ctrl, Alt or Win.")
        except (ValueError, OSError) as error:
            self.app.controller.state_to(self.app.standby_or_disabled(), str(error))
            self.app.notify(str(error))
        finally:
            for widget in self.modifiers.values():
                widget.setChecked(False)
            self.update_labels()

    def place(self):
        limit = self.screen().availableGeometry()
        scale = self.app.settings["keyboard_size"] / 100
        for item in self.findChildren(QPushButton):
            item.setMinimumWidth(round(22 * scale))
            item.setMinimumHeight(round(28 * scale))
        self.resize(min(limit.width() - 24, round(735 * scale)), self.sizeHint().height())
        position = self.app.settings["keyboard_position"]
        if position.endswith("left"):
            x = limit.left() + 12
        elif position.endswith("right"):
            x = limit.right() - self.width() - 12
        else:
            x = limit.center().x() - self.width() // 2
        y = limit.top() + 12 if position.startswith("Top") else limit.bottom() - self.height() - 12
        self.move(x, y)

    def tick(self, active):
        dwell = self.app.settings["dwell"]
        if self.isVisible() and monotonic() - getattr(self, "last_name", 0) > .4:
            self.last_name = monotonic()
            self.destination.setText(f"Target · {self.app.output.foreground_exe() or 'Unavailable'}   ·   Move away to cancel dwell")
        if not self.isVisible() or not active or not dwell:
            self.progress.setValue(0)
            self.hover, self.dwelled = None, False
            return
        key = self.childAt(self.mapFromGlobal(QCursor.pos()))
        now = monotonic()
        target = self.app.output.foreground()
        self.progress.setValue(min(100, int((now-self.hover_time)*100000/max(350, dwell))) if key and key == self.hover else 0)
        if key != self.hover or target != getattr(self, "hover_target", None):
            self.hover_target = target
            self.hover, self.hover_time, self.dwelled = key, now, False
        elif isinstance(key, QPushButton) and not self.dwelled and now - self.hover_time >= max(350, dwell) / 1000:
            self.dwelled = True
            key.click()

    def hideEvent(self, event):
        self.clear()
        super().hideEvent(event)

    def clear(self):
        self.progress.setValue(0)
        self.hover, self.dwelled = None, False
        for widget in self.modifiers.values():
            widget.setChecked(False)
        self.update_labels()
