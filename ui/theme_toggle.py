#/ui/theme_toggle.py

from PySide6.QtCore import Qt, QRectF, QEasingCurve, Property, QPropertyAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QBrush, QPen, QFont
from PySide6.QtWidgets import QFrame

class ThemeToggle(QFrame):
    toggled = Signal(bool)

    def __init__(self, parent=None, start_light=False):
        super().__init__(parent)
        self.setFixedSize(72, 32)
        self._light_mode = start_light
        self._pos = 1.0 if start_light else 0.0

        self.anim = QPropertyAnimation(self, b"pos", self)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.InOutQuad)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        self._light_mode = not self._light_mode
        self.anim.stop()
        self.anim.setStartValue(self._pos)
        self.anim.setEndValue(1.0 if self._light_mode else 0.0)
        self.anim.start()
        self.toggled.emit(self._light_mode)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        r = h / 2

        if self._light_mode:
            track = QColor("#eee")
            knob = QColor("#FFD83B")
            text = "☀"
        else:
            track = QColor("#444")
            knob = QColor("#999")
            text = "☾"

        # трек
        p.setBrush(QBrush(track))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(0, 0, w, h), r, r)

        # круг
        x = 2 + (w - h - 4) * self._pos
        rect = QRectF(x, 2, h - 4, h - 4)
        p.setBrush(QBrush(knob))
        p.drawEllipse(rect)

        # іконка
        p.setPen(QPen(Qt.black if self._light_mode else Qt.white))
        font = QFont()
        font.setPointSizeF(h * 0.45)
        p.setFont(font)
        p.drawText(rect, Qt.AlignCenter, text)
        p.end()

    # властивість pos, щоб анімація крутила повзунок
    def get_pos(self): 
        return self._pos

    def set_pos(self, v: float):
        self._pos = v
        self.update()

    pos = Property(float, get_pos, set_pos)

    # щоб ззовні можна було насильно синхронізувати стан
    def set_theme_state(self, light: bool):
        self._light_mode = light
        self._pos = 1.0 if light else 0.0
        self.update()
