"""Filter-strip dropdown: painted 34px field + rounded menu card.

Closed form (option 1C): white surface, 1px hairline border, 8px radius,
muted prefix label, value, chevron. The popup is a soft-shadowed card with
36px rows, an accent-soft current row and a check. Thread counts use the
4x8 number grid (option 2C) so 1-32 stays a single click away.

Keyboard: Up/Down/Enter/Space opens; arrows move; Enter/Space commits;
Esc closes. Clicking outside closes without replaying the click.
"""

from __future__ import annotations

from dataclasses import dataclass

from shiboken6 import isValid

from PySide6.QtCore import (
    QEvent, QModelIndex, QPersistentModelIndex, QPoint, QPointF, QRectF,
    QSize, Qt, QTimer, Signal,
)
from PySide6.QtGui import (
    QColor, QFont, QFontMetrics, QGuiApplication, QMouseEvent, QPainter,
    QPainterPath, QPen,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QFrame, QListWidget, QListWidgetItem, QSizePolicy,
    QStyle, QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget,
)

from .tokens import LIGHT, parse_color

FIELD_HEIGHT = 34
FIELD_RADIUS = 8
ROW_HEIGHT = 36
GROUP_HEIGHT = 26
CARD_RADIUS = 10
SHADOW = 12
VISIBLE_ROWS = 8
MAX_CARD_HEIGHT = 300
MIN_POPUP_WIDTH = 196
GRID_COLS = 4
CELL_W, CELL_H, CELL_GAP = 46, 30, 4


@dataclass(frozen=True)
class MenuEntry:
    """One row in a select popup: a group header or a pickable option.

    ``note`` renders right-aligned in 10px muted type — the batch dialog uses
    it to explain why a hardware encoder is disabled.
    """

    text: str
    data: object = None
    group: bool = False
    disabled: bool = False
    note: str = ""

    @property
    def selectable(self) -> bool:
        return not self.group and not self.disabled


class _MenuDelegate(QStyledItemDelegate):
    """Paints a 36px option row: hover tint, accent-soft current row, check."""

    def __init__(self, tokens: dict[str, str], parent: QWidget) -> None:
        super().__init__(parent)
        self._tokens = tokens

    def sizeHint(
        self,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> QSize:
        return QSize(option.rect.width(), ROW_HEIGHT)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        tokens = self._tokens
        owner = self.parent()
        menu = owner if isinstance(owner, _MenuList) else None
        entry = menu.entry_at(index.row()) if menu is not None else None
        rect = QRectF(option.rect)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if entry is None or menu is None:
            painter.restore()
            return

        if entry.group:
            font = QFont(option.font)
            font.setPixelSize(10)
            font.setWeight(QFont.Weight.DemiBold)
            font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.6)
            painter.setFont(font)
            painter.setPen(parse_color(tokens["ink_3"]))
            painter.drawText(
                rect.adjusted(10, 0, -10, -4),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom),
                entry.text,
            )
            painter.restore()
            return

        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = menu.hover_row == index.row() and entry.selectable
        if entry.selectable and (selected or hovered):
            painter.setPen(Qt.PenStyle.NoPen)
            key = "accent_soft" if selected else "row_hover"
            painter.setBrush(parse_color(tokens[key]))
            painter.drawRoundedRect(rect.adjusted(0, 1, 0, -1), 8, 8)

        note_font = QFont(option.font)
        note_font.setPixelSize(10)
        note_font.setWeight(QFont.Weight.Medium)
        note_width = 0.0
        if entry.note:
            note_width = QFontMetrics(note_font).horizontalAdvance(entry.note) + 12
        reserve = 34 + note_width

        font = QFont(option.font)
        font.setPixelSize(13)
        font.setWeight(
            QFont.Weight.Medium if selected and entry.selectable else QFont.Weight.Normal
        )
        painter.setFont(font)
        if not entry.selectable:
            color = tokens["ink_3"]
        elif selected:
            color = tokens["accent"]
        else:
            color = tokens["ink"]
        painter.setPen(parse_color(color))
        metrics = QFontMetrics(font)
        text_rect = rect.adjusted(10, 0, -reserve, 0)
        text = metrics.elidedText(
            entry.text, Qt.TextElideMode.ElideRight, max(0, int(text_rect.width()))
        )
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            text,
        )

        if entry.note:
            painter.setFont(note_font)
            painter.setPen(parse_color(tokens["accent"] if selected else tokens["ink_3"]))
            note_rect = rect.adjusted(10, 0, -34, 0)
            painter.drawText(
                note_rect,
                int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                entry.note,
            )

        if selected and entry.selectable:
            cx, cy = rect.right() - 16, rect.center().y()
            painter.setPen(
                QPen(
                    parse_color(tokens["accent"]),
                    1.8,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.RoundCap,
                    Qt.PenJoinStyle.RoundJoin,
                )
            )
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(QPointF(cx - 5, cy + 1), QPointF(cx - 1, cy + 5))
            painter.drawLine(QPointF(cx - 1, cy + 5), QPointF(cx + 6, cy - 4))
        painter.restore()


class _MenuList(QListWidget):
    """Option list inside the popup card; tracks hover for the delegate."""

    chosen = Signal(int)

    def __init__(
        self, entries: list[MenuEntry], current: int, tokens: dict[str, str]
    ) -> None:
        super().__init__()
        self.hover_row = -1
        self._entries = entries
        self.setObjectName("MenuList")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setUniformItemSizes(False)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setItemDelegate(_MenuDelegate(tokens, self))
        self.setStyleSheet(
            "QListWidget { background: transparent; border: none; outline: none; }"
            "QListWidget::item { background: transparent; border: none; }"
            "QScrollBar:vertical { background: transparent; width: 6px;"
            " margin: 2px 1px; }"
            "QScrollBar::handle:vertical { background: "
            f"{tokens['scroll']}; border-radius: 3px; min-height: 24px; }}"
            "QScrollBar::add-line, QScrollBar::sub-line { height: 0; }"
            "QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }"
        )
        for entry in entries:
            item = QListWidgetItem(entry.text)
            item.setSizeHint(
                QSize(10, GROUP_HEIGHT if entry.group else ROW_HEIGHT)
            )
            self.addItem(item)
        # Keyboard Enter emits `chosen` directly; mouse clicks need this.
        # Without it a single click only moved the highlight, so every
        # SelectField (container, output, filters) appeared unresponsive.
        self.itemClicked.connect(self._pick)
        row = current if self._selectable(current) else self._first_selectable()
        if row >= 0:
            self.setCurrentRow(row)

    def entry_at(self, row: int) -> MenuEntry | None:
        if 0 <= row < len(self._entries):
            return self._entries[row]
        return None

    def _selectable(self, row: int) -> bool:
        entry = self.entry_at(row)
        return bool(entry and entry.selectable)

    def _first_selectable(self) -> int:
        for row, entry in enumerate(self._entries):
            if entry.selectable:
                return row
        return -1

    def _step(self, delta: int) -> None:
        if not self._entries:
            return
        row = self.currentRow()
        for _ in range(len(self._entries)):
            row = (row + delta) % len(self._entries)
            if self._selectable(row):
                self.setCurrentRow(row)
                self.viewport().update()
                return

    def _pick(self, item: QListWidgetItem) -> None:
        row = self.row(item)
        if self._selectable(row):
            self.chosen.emit(row)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        row = self.indexAt(event.position().toPoint()).row()
        if row != self.hover_row:
            self.hover_row = row
            self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self.hover_row != -1:
            self.hover_row = -1
            self.viewport().update()
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            self._step(1 if key == Qt.Key.Key_Down else -1)
            event.accept()
            return
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            if self._selectable(self.currentRow()):
                self.chosen.emit(self.currentRow())
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self.window().close()
            event.accept()
            return
        super().keyPressEvent(event)


class _NumberGrid(QWidget):
    """4x8 grid of 1..32 for the thread-count field."""

    chosen = Signal(int)

    def __init__(self, count: int, current: int, tokens: dict[str, str]) -> None:
        super().__init__()
        self._count = count
        self._tokens = tokens
        self._selected = current
        self._cursor = current if current >= 0 else 0
        self._hover = -1
        rows = (count + GRID_COLS - 1) // GRID_COLS
        self.setFixedSize(
            GRID_COLS * CELL_W + (GRID_COLS - 1) * CELL_GAP,
            rows * CELL_H + (rows - 1) * CELL_GAP,
        )
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _cell_rect(self, index: int) -> QRectF:
        row, col = divmod(index, GRID_COLS)
        return QRectF(
            col * (CELL_W + CELL_GAP),
            row * (CELL_H + CELL_GAP),
            CELL_W,
            CELL_H,
        )

    def _index_at(self, pos: QPoint) -> int:
        point = QPointF(pos)
        for i in range(self._count):
            if self._cell_rect(i).contains(point):
                return i
        return -1

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        tokens = self._tokens
        for i in range(self._count):
            rect = self._cell_rect(i)
            selected = i == self._selected
            if selected or i == self._hover:
                painter.setPen(Qt.PenStyle.NoPen)
                key = "accent_soft" if selected else "row_hover"
                painter.setBrush(parse_color(tokens[key]))
                painter.drawRoundedRect(rect, 6, 6)
            font = QFont(self.font())
            font.setPixelSize(13)
            font.setWeight(
                QFont.Weight.DemiBold if selected else QFont.Weight.Normal
            )
            painter.setFont(font)
            painter.setPen(
                parse_color(tokens["accent"] if selected else tokens["ink"])
            )
            painter.drawText(
                rect, int(Qt.AlignmentFlag.AlignCenter), str(i + 1)
            )
            if self.hasFocus() and i == self._cursor and not selected:
                painter.setPen(QPen(parse_color(tokens["accent"]), 1))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRoundedRect(
                    rect.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6
                )
        painter.end()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        index = self._index_at(event.position().toPoint())
        if index != self._hover:
            self._hover = index
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        if self._hover != -1:
            self._hover = -1
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._index_at(event.position().toPoint())
            if index >= 0:
                self.chosen.emit(index)
                event.accept()
                return
        super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.chosen.emit(self._cursor)
            event.accept()
            return
        if key == Qt.Key.Key_Escape:
            self.window().close()
            event.accept()
            return
        if key == Qt.Key.Key_Left:
            cursor = max(0, self._cursor - 1)
        elif key == Qt.Key.Key_Right:
            cursor = min(self._count - 1, self._cursor + 1)
        elif key == Qt.Key.Key_Up:
            cursor = max(0, self._cursor - GRID_COLS)
        elif key == Qt.Key.Key_Down:
            cursor = min(self._count - 1, self._cursor + GRID_COLS)
        elif key == Qt.Key.Key_Home:
            cursor = 0
        elif key == Qt.Key.Key_End:
            cursor = self._count - 1
        else:
            super().keyPressEvent(event)
            return
        if cursor != self._cursor:
            self._cursor = cursor
            self.update()
        event.accept()


class _MenuPopup(QWidget):
    """Frameless popup card; owns either a list or the number grid."""

    selected = Signal(int)
    closed = Signal()

    def __init__(
        self,
        items: list[MenuEntry],
        current: int,
        tokens: dict[str, str],
        anchor_width: int,
        grid: bool = False,
        min_width: int = MIN_POPUP_WIDTH,
        width_override: int | None = None,
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay, True)
        self._tokens = tokens
        self._dark = parse_color(tokens["surface"]).lightness() < 128
        self._list: _MenuList | None = None
        self._grid: _NumberGrid | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        outer.setSpacing(0)

        card = QFrame(self)
        card.setObjectName("MenuCard")
        card.setStyleSheet(
            f"QFrame#MenuCard {{ background: {tokens['surface']}; "
            f"border: 1px solid {tokens['line_strong']}; "
            f"border-radius: {CARD_RADIUS}px; }}"
        )
        outer.addWidget(card)

        inner = QVBoxLayout(card)
        if grid:
            inner.setContentsMargins(8, 8, 8, 8)
            self._grid = _NumberGrid(len(items), current, tokens)
            self._grid.chosen.connect(self._pick)
            inner.addWidget(self._grid)
            card_w = self._grid.width() + 16
            card_h = self._grid.height() + 16
        else:
            inner.setContentsMargins(6, 6, 6, 6)
            card_w = width_override or max(anchor_width, min_width)
            total = sum(
                GROUP_HEIGHT if entry.group else ROW_HEIGHT for entry in items
            )
            visible = min(total, MAX_CARD_HEIGHT - 12)
            self._list = _MenuList(items, current, tokens)
            self._list.setFixedSize(card_w - 12, visible)
            self._list.chosen.connect(self._pick)
            inner.addWidget(self._list)
            card_h = visible + 12

        self._card_w = card_w
        self._card_h = card_h
        self.setFixedSize(card_w + SHADOW * 2, card_h + SHADOW * 2)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        layers = ((10, 25), (6, 35), (3, 45)) if self._dark else (
            (10, 9), (6, 14), (3, 20)
        )
        base = QColor(0, 0, 0) if self._dark else QColor(20, 35, 44)
        for spread, alpha in layers:
            color = QColor(base)
            color.setAlpha(alpha)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(
                QRectF(
                    SHADOW - spread / 2,
                    SHADOW - spread / 3 + 3,
                    self._card_w + spread,
                    self._card_h + spread,
                ),
                CARD_RADIUS + spread / 3,
                CARD_RADIUS + spread / 3,
            )
        painter.end()

    def show_at(self, anchor: QWidget) -> None:
        origin = anchor.mapToGlobal(QPoint(0, 0))
        screen = QGuiApplication.screenAt(
            anchor.mapToGlobal(QPoint(anchor.width() // 2, anchor.height() // 2))
        ) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        below = origin.y() + anchor.height() + 6
        above = origin.y() - 6 - self._card_h
        card_y = below if below + self._card_h <= area.bottom() + 1 else above
        card_x = max(
            area.left(), min(origin.x(), area.right() - self._card_w + 1)
        )
        card_y = max(
            area.top(), min(card_y, area.bottom() - self._card_h + 1)
        )
        self.move(card_x - SHADOW, card_y - SHADOW)
        self.show()
        if self._list is not None:
            self._list.setFocus(Qt.FocusReason.PopupFocusReason)
            item = self._list.currentItem()
            if item is not None:
                self._list.scrollToItem(
                    item, QAbstractItemView.ScrollHint.EnsureVisible
                )
        elif self._grid is not None:
            self._grid.setFocus(Qt.FocusReason.PopupFocusReason)

    def _pick(self, index: int) -> None:
        # Close first. The value signal rebuilds the batch form, which drops
        # the field that owns this popup; closing afterwards used to touch a
        # popup that was already being torn down and crashed Qt natively.
        self.close()
        self.selected.emit(index)

    def hideEvent(self, event) -> None:
        self.closed.emit()
        super().hideEvent(event)


class SelectField(QWidget):
    """Painted dropdown with QComboBox-like value API."""

    currentIndexChanged = Signal(int)

    def __init__(self, label: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._label = label
        self._items: list[MenuEntry] = []
        self._index = -1
        self._tokens: dict[str, str] = LIGHT
        self._hover = False
        self._open = False
        self._grid = False
        self._opened_by_mouse = False
        self._popup: _MenuPopup | None = None
        self._suppress_open = False
        self._suppress_timer = QTimer(self)
        self._suppress_timer.setSingleShot(True)
        self._suppress_timer.setInterval(220)
        self._suppress_timer.timeout.connect(self._clear_suppress)
        self._min_popup_width = MIN_POPUP_WIDTH
        self._popup_width: int | None = None
        self._a11y_label = ""
        self.setFixedHeight(FIELD_HEIGHT)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._sync_a11y()

    # -- theming ---------------------------------------------------------

    def set_tokens(self, tokens: dict[str, str]) -> None:
        self._tokens = tokens
        self.update()

    def setLabel(self, text: str) -> None:
        self._label = text
        self.update()
        self._sync_a11y()

    def label(self) -> str:
        return self._label

    def set_number_grid(self, enabled: bool) -> None:
        self._grid = enabled

    def set_popup_min_width(self, width: int) -> None:
        self._min_popup_width = width

    def set_popup_width(self, width: int) -> None:
        """Pin the popup card width (used by wide dialog fields)."""
        self._popup_width = width

    def set_accessible_label(self, text: str) -> None:
        self._a11y_label = text
        self._sync_a11y()

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        """Preferred width for the rendered label + value + chevron.

        The filter strip pins narrow widths for Chinese; longer translations
        (e.g. "Threads") use this hint to widen only when needed.
        """
        label_width = 12.0
        if self._label:
            label_font = QFont(self.font())
            label_font.setPixelSize(11)
            label_font.setWeight(QFont.Weight.Medium)
            label_width = (
                11 + QFontMetrics(label_font).horizontalAdvance(self._label) + 12
            )
        value_font = QFont(self.font())
        value_font.setPixelSize(13)
        value_font.setWeight(QFont.Weight.Medium)
        value_width = QFontMetrics(value_font).horizontalAdvance(self.currentText())
        return QSize(int(label_width + value_width + 36), FIELD_HEIGHT)

    # -- value API (QComboBox subset) ------------------------------------

    def addItem(
        self,
        text: str,
        data: object = None,
        *,
        disabled: bool = False,
        note: str = "",
    ) -> None:
        self._items.append(MenuEntry(text, data, disabled=disabled, note=note))
        if self._index < 0 and not disabled:
            self._index = len(self._items) - 1
        self.update()
        self._sync_a11y()

    def addGroup(self, text: str) -> None:
        """Insert a non-selectable header row above the next options."""
        self._items.append(MenuEntry(text, group=True))
        self.update()

    def addItems(self, texts) -> None:
        for text in texts:
            self.addItem(text)

    def clear(self) -> None:
        self._items.clear()
        self._index = -1
        self.update()
        self._sync_a11y()

    def count(self) -> int:
        return len(self._items)

    def currentIndex(self) -> int:
        return self._index

    def currentEntry(self) -> MenuEntry | None:
        if 0 <= self._index < len(self._items):
            return self._items[self._index]
        return None

    def currentText(self) -> str:
        entry = self.currentEntry()
        return entry.text if entry is not None and not entry.group else ""

    def currentData(self) -> object:
        entry = self.currentEntry()
        return entry.data if entry is not None else None

    def findText(self, text: str) -> int:
        for i, entry in enumerate(self._items):
            if not entry.group and entry.text == text:
                return i
        return -1

    def findData(self, data: object) -> int:
        for i, entry in enumerate(self._items):
            if not entry.group and entry.data == data:
                return i
        return -1

    def setCurrentIndex(self, index: int) -> None:
        if index < 0 or index >= len(self._items):
            index = -1
        elif not self._items[index].selectable:
            return
        if index == self._index:
            self.update()
            return
        self._index = index
        self.update()
        self._sync_a11y()
        if not self.signalsBlocked():
            self.currentIndexChanged.emit(index)

    def setCurrentText(self, text: str) -> None:
        index = self.findText(text)
        if index >= 0:
            self.setCurrentIndex(index)

    def _sync_a11y(self) -> None:
        label = self._a11y_label or self._label
        text = f"{label} {self.currentText()}".strip() or "Select"
        self.setAccessibleName(text)

    # -- painting --------------------------------------------------------

    def paintEvent(self, event) -> None:
        tokens = self._tokens
        enabled = self.isEnabled()
        focused = self.hasFocus()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        if enabled and (self._open or focused):
            border = tokens["accent"]
        elif enabled and self._hover:
            border = tokens["ink_3"]
        elif enabled:
            border = tokens["line_strong"]
        else:
            border = tokens["line"]
        ring = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(parse_color(border), 1))
        painter.setBrush(
            parse_color(tokens["surface"] if enabled else tokens["canvas"])
        )
        painter.drawRoundedRect(ring, FIELD_RADIUS, FIELD_RADIUS)

        text_x = 12.0
        if self._label:
            label_font = QFont(self.font())
            label_font.setPixelSize(11)
            label_font.setWeight(QFont.Weight.Medium)
            painter.setFont(label_font)
            painter.setPen(parse_color(tokens["ink_3"]))
            metrics = QFontMetrics(label_font)
            painter.drawText(
                QRectF(11, 0, metrics.horizontalAdvance(self._label), self.height()),
                int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                self._label,
            )
            text_x = 11 + metrics.horizontalAdvance(self._label) + 12

        value_font = QFont(self.font())
        value_font.setPixelSize(13)
        value_font.setWeight(QFont.Weight.Medium)
        painter.setFont(value_font)
        painter.setPen(parse_color(tokens["ink"] if enabled else tokens["ink_3"]))
        metrics = QFontMetrics(value_font)
        width = self.width() - text_x - 30
        value = metrics.elidedText(
            self.currentText(), Qt.TextElideMode.ElideRight, max(0, int(width))
        )
        painter.drawText(
            QRectF(text_x, 0, width, self.height()),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            value,
        )

        chevron_color = tokens["accent"] if enabled and (self._open or focused) else tokens["ink_3"]
        center = QPointF(self.width() - 16, self.height() / 2 + 0.5)
        path = QPainterPath()
        path.moveTo(center.x() - 4, center.y() - 1.5)
        path.lineTo(center.x(), center.y() + 2)
        path.lineTo(center.x() + 4, center.y() - 1.5)
        painter.setPen(
            QPen(
                parse_color(chevron_color),
                1.5,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()

    # -- interaction -----------------------------------------------------

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def focusInEvent(self, event) -> None:
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event) -> None:
        self.update()
        super().focusOutEvent(event)

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.EnabledChange:
            self.update()
        super().changeEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            if self._suppress_open:
                # The press that closed the menu is replayed onto the field
                # by Qt; swallow it so the second click only retracts.
                self._suppress_open = False
                event.accept()
                return
            if self._open and self._popup is not None:
                self._popup.close()
                event.accept()
                return
            self.setFocus(Qt.FocusReason.MouseFocusReason)
            self._opened_by_mouse = True
            self.open_popup()
            event.accept()
            return
        super().mousePressEvent(event)

    def _clear_suppress(self) -> None:
        self._suppress_open = False

    def keyPressEvent(self, event) -> None:
        if event.key() in (
            Qt.Key.Key_Down,
            Qt.Key.Key_Up,
            Qt.Key.Key_Return,
            Qt.Key.Key_Enter,
            Qt.Key.Key_Space,
        ):
            self._opened_by_mouse = False
            self.open_popup()
            event.accept()
            return
        super().keyPressEvent(event)

    def is_popup_open(self) -> bool:
        return self._popup is not None

    def open_popup(self) -> None:
        if self._popup is not None or not self._items or not self.isEnabled():
            return
        popup = _MenuPopup(
            list(self._items),
            self._index,
            self._tokens,
            self.width(),
            grid=self._grid,
            min_width=self._min_popup_width,
            width_override=self._popup_width,
        )
        popup.selected.connect(self._choose)
        popup.closed.connect(self._popup_closed)
        self._popup = popup
        self._open = True
        self.update()
        popup.show_at(self)

    def _choose(self, index: int) -> None:
        self.setCurrentIndex(index)
        # The value signal may rebuild the form and delete this field before
        # the call returns (batch dialog rebuilds on every select change).
        if not isValid(self):
            return
        if self._opened_by_mouse:
            self.clearFocus()
        else:
            self.setFocus(Qt.FocusReason.OtherFocusReason)

    def _popup_closed(self) -> None:
        if not isValid(self):
            return
        self._suppress_open = True
        self._suppress_timer.start()
        popup = self._popup
        self._popup = None
        self._open = False
        if self._opened_by_mouse:
            self.clearFocus()
        self.update()
        if popup is not None:
            popup.deleteLater()