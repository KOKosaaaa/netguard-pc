"""Custom iOS-style controls.

QCheckBox cannot be coerced into looking like an iOS toggle through QSS
alone (no thumb animation, the indicator is always square). So we draw
ours from scratch on a QAbstractButton subclass with a QPropertyAnimation
on the thumb position.
"""
from __future__ import annotations

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
)
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QAbstractButton, QSizePolicy


class IOSToggle(QAbstractButton):
    """A click-to-toggle pill switch.

    Visual: 51x31 px (matches iOS 16+ system spec).  Track changes color
    between gray and systemGreen, thumb is a white circle that slides.
    """

    # Apple system colors used here.
    _COLOR_OFF = QColor(120, 120, 128, int(0.32 * 255))  # systemFill light
    _COLOR_ON = QColor(48, 209, 88)                       # systemGreen dark
    _COLOR_THUMB = QColor(255, 255, 255)
    _COLOR_DISABLED = QColor(60, 60, 67, int(0.18 * 255))

    _W = 51
    _H = 31
    _PAD = 2
    _THUMB_D = _H - 2 * _PAD

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedSize(self._W, self._H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pos = float(self._PAD)
        self._anim = QPropertyAnimation(self, b"thumbPos", self)
        self._anim.setDuration(180)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.toggled.connect(self._on_toggled)

    # ---- animated property ----

    def get_thumb_pos(self) -> float:
        return self._pos

    def set_thumb_pos(self, value: float) -> None:
        self._pos = value
        self.update()

    thumbPos = Property(float, get_thumb_pos, set_thumb_pos)

    # ---- size hint ----

    def sizeHint(self) -> QSize:
        return QSize(self._W, self._H)

    def minimumSizeHint(self) -> QSize:
        return QSize(self._W, self._H)

    # ---- behavior ----

    def _on_toggled(self, checked: bool) -> None:
        end = (self._W - self._PAD - self._THUMB_D) if checked else self._PAD
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(float(end))
        self._anim.start()

    def setChecked(self, checked: bool) -> None:  # noqa: N802 - Qt API
        super().setChecked(checked)
        # Snap thumb without animation when set programmatically before show.
        end = (self._W - self._PAD - self._THUMB_D) if checked else self._PAD
        self._pos = float(end)
        self.update()

    # ---- drawing ----

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt API
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        track = QRectF(0, 0, self._W, self._H)
        radius = self._H / 2
        if not self.isEnabled():
            track_color = self._COLOR_DISABLED
        else:
            track_color = self._COLOR_ON if self.isChecked() else self._COLOR_OFF

        path = QPainterPath()
        path.addRoundedRect(track, radius, radius)
        p.fillPath(path, track_color)

        thumb_rect = QRectF(self._pos, self._PAD, self._THUMB_D, self._THUMB_D)
        thumb_path = QPainterPath()
        thumb_path.addEllipse(thumb_rect)
        # Soft shadow under thumb to read against dark surface
        shadow_rect = thumb_rect.adjusted(0, 1, 0, 1)
        shadow_path = QPainterPath()
        shadow_path.addEllipse(shadow_rect)
        p.fillPath(shadow_path, QColor(0, 0, 0, 60))
        p.fillPath(thumb_path, self._COLOR_THUMB)
        p.end()
