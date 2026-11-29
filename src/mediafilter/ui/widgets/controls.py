"""Shared controls used by more than one dialog.

``CheckRow`` lives here so the batch dialog, settings and future dialogs draw
the same 16px checkbox. UI_SPEC §7 keeps this module on the component
whitelist.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from ..tokens import parse_color

# The regular B4 settings page is the 900x570 prototype enlarged by 1.15.
# First-run keeps the original roomier metrics, so every scaled value below
# is only used on the tabbed page.
SETTINGS_SCALE = 1.15


def scaled(value: float) -> int:
    return int(round(value * SETTINGS_SCALE))


class CheckRow(QAbstractButton):
    """16px rounded checkbox + 11px label, painted to match the prototype."""

    def __init__(self, text: str, tokens: dict[str, str],
                 parent: QWidget | None = None, compact: bool = False) -> None:
        super().__init__(parent)
        self._tokens = tokens
        self._text = text
        self._box = scaled(16) if compact else 16
        self._text_left = scaled(24) if compact else 24
        self._height = scaled(20) if compact else 20
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(self._height)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        font = QFont(self.font())
        font.setPixelSize(scaled(10) if compact else 11)
        self.setFont(font)
        self.toggled.connect(lambda _checked: self.update())

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802 - Qt API
        super().setEnabled(enabled)
        self.setCursor(
            Qt.CursorShape.PointingHandCursor
            if enabled
            else Qt.CursorShape.ForbiddenCursor
        )
        self.update()

    def sizeHint(self) -> QSize:
        metrics = QFontMetrics(self.font())
        trailing = scaled(4) if self._box != 16 else 4
        return QSize(
            self._text_left + metrics.horizontalAdvance(self._text) + trailing,
            self._height,
        )

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if not self.isEnabled():
            painter.setOpacity(0.45)
        tokens = self._tokens
        box = self._box
        k = box / 16
        top = (self.height() - box) / 2
        inset = 0.75 * k
        rect = (inset, top + inset, box - 2 * inset, box - 2 * inset)
        if self.isChecked():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(parse_color(tokens["accent"]))
        else:
            painter.setPen(QPen(parse_color(tokens["line_strong"]), 1.5 * k))
            painter.setBrush(parse_color(tokens["surface"]))
        painter.drawRoundedRect(QRectF(*rect), 4 * k, 4 * k)
        if self.isChecked():
            path = QPainterPath()
            path.moveTo(4.2 * k, top + 8.4 * k)
            path.lineTo(6.8 * k, top + 11.0 * k)
            path.lineTo(11.9 * k, top + 4.6 * k)
            painter.setPen(QPen(parse_color(tokens["on_accent"]), 1.7 * k,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)
        painter.setPen(parse_color(tokens["ink_2"]))
        painter.setFont(self.font())
        painter.drawText(
            QRectF(self._text_left, 0, self.width() - self._text_left,
                   self.height()),
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            self._text,
        )
        painter.end()
