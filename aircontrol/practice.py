"""Local practice surface. It has no desktop output device."""

from math import hypot

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget


class Practice(QWidget):
    practice = True

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(265)
        self.setAccessibleName("Gesture practice target and simulated windows")
        self.reset()

    def reset(self):
        self.cursor = (.5, .5)
        self.target = (.25, .45)
        self.center = (.72, .50)
        self.size = (.32, .55)
        self.grabbed = self.dragging = False
        self.offset = (0., 0.)
        self.origin = self.previous = None
        self.message = "Point to the circle and pinch to click. Hold and drag it to the window."
        self.update()

    def foreground(self):
        return 1

    def destination(self, right):
        return "Right practice display" if right else "Left practice display"

    def position(self):
        return self.cursor

    def move(self, point):
        self.cursor = point
        if self.dragging:
            self.target = tuple(a+b for a,b in zip(point, self.offset))
        self.update()

    def hit(self):
        dx, dy = (a-b for a,b in zip(self.cursor, self.target))
        return hypot(dx*self.width(), dy*self.height()) <= self.height()*.1

    def click(self, button):
        if self.hit() and button == "left":
            self.message = "Target hit! Now hold a pinch on the circle and drag it into the window."
        else:
            self.message = f"{button.title()} click · aim at the circle to score."
        self.update()

    def hold(self, button):
        self.dragging = self.hit()
        self.offset = tuple(a-b for a,b in zip(self.target, self.cursor))
        self.message = "Drag to the window." if self.dragging else "Point inside the circle before holding."

    def release(self):
        if self.dragging:
            self.dragging = False
            inside = all(abs(a-b) <= length/2 for a,b,length in zip(self.target, self.center, self.size))
            self.message = "Drop complete!" if inside else "Dropped outside. Try again."
            self.update()
        return True

    def scroll(self, value):
        self.message = f"Scroll · {value[0]} · {value[1]}"

    def preview(self, value, steps):
        self.message = "Would run " + value + " · " + " → ".join(s["value"] for s in steps)

    def action(self, value):
        if value == "Grab window":
            self.origin = (self.center, self.size)
            self.size = (.22, .35)
            self.grabbed = True
        elif value == "Restore window" and self.origin:
            self.center, self.size = self.origin
            self.grabbed = False
        elif value.startswith("Move window"):
            self.previous = self.origin if self.grabbed else (self.center, self.size)
            self.center = (.25 if value.endswith("left") else .75, .5)
            if self.grabbed:
                self.size = (.46, .8)
            self.grabbed = False
        elif value == "Undo window" and self.previous:
            self.center, self.size = self.previous
            self.previous = None
        self.message = value
        self.update()

    def arrange(self, x, y, scale, layout=None):
        if self.grabbed:
            self.center = (x, y)
            self.size = (.22*scale, .35*scale)
            if layout:
                self.center = (.25 if x < .5 else .75, .5 if layout == "Halves" else .25 if y < .5 else .75)
                self.size = (.48, .9 if layout == "Halves" else .45)
                self.previous = self.origin
                self.grabbed = False
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#0c1425"))
        p.setPen(QPen(QColor("#71809e"), 2, Qt.DashLine))
        p.drawLine(w//2, 0, w//2, h)
        x, y = self.center
        a, b = self.size
        rect = QRectF((x-a/2)*w, (y-b/2)*h, a*w, b*h)
        p.setPen(QPen(QColor("#a4b4ff"), 2))
        p.setBrush(QColor("#25365b"))
        p.drawRoundedRect(rect, 9, 9)
        p.drawText(rect, Qt.AlignCenter, "Grabbed" if self.grabbed else "Drop here")
        p.setBrush(QColor("#69e3c1" if self.hit() else "#a4b4ff"))
        p.drawEllipse(QPointF(self.target[0]*w, self.target[1]*h), .1*h, .1*h)
        p.setPen(QPen(QColor("#ffffff"), 3))
        p.setBrush(QColor("#172139"))
        p.drawEllipse(QPointF(self.cursor[0]*w, self.cursor[1]*h), 8, 8)
