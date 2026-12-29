"""
Design-time graphics item for a node.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPen
from PySide6.QtWidgets import QGraphicsObject, QGraphicsSimpleTextItem

from designer.canvas.handles import ResizeHandle


class DesignItem(QGraphicsObject):
    """
    Basic design-time rectangle with a caption, selection outline and resize handles.
    """

    moved = Signal(str, float, float)
    resized = Signal(str, float, float, float, float)

    def __init__(
        self,
        node_id: str,
        title: str,
        x: float,
        y: float,
        width: float,
        height: float,
        background: str = "#DBEAFE",
        foreground: str = "#111827",
    ) -> None:
        super().__init__()

        self.preview = False
        self.model_state = None
        self.node_id = node_id
        self._rect = QRectF(0, 0, width, height)
        self._brush = QBrush(QColor(background))
        self._pen = QPen(QColor("#2563eb"), 1)
        self._selected_pen = QPen(QColor("#1d4ed8"), 2, Qt.DashLine)
        self._min_width = 20.0
        self._min_height = 20.0
        self._suspend_emit = False

        self.setPos(x, y)
        self.setFlag(QGraphicsObject.ItemIsMovable, True)
        self.setFlag(QGraphicsObject.ItemIsSelectable, True)
        self.setFlag(QGraphicsObject.ItemSendsGeometryChanges, True)
        self.setFlag(QGraphicsObject.ItemIsFocusable, True)

        self.label = QGraphicsSimpleTextItem(title, self)
        self.label.setBrush(QBrush(QColor(foreground)))
        self.label.setPos(8, 8)

        self.handles: dict[str, ResizeHandle] = {}


    def boundingRect(self) -> QRectF:
        return self._rect.adjusted(-6, -6, 6, 6)

    def paint(self, painter, option, widget=None) -> None:
        painter.setBrush(self._brush)
        painter.setPen(Qt.NoPen if self.preview else self._pen)
        kind = self.node.type_name.split(":")[-1] if hasattr(self, "node") else ""
        if kind in ("Card", "Chip", "DialogHost", "Button", "TextBox"):
            radius = self._rect.height()/2 if kind == "Chip" else 6
            painter.drawRoundedRect(self._rect, radius, radius)
        elif kind == "ProgressBar":
            from designer.canvas.layout import number
            props = self.node.properties
            low = number(props.get("Minimum"))
            fraction = (number(props.get("Value"))-low)/max(.001, number(props.get("Maximum"), 100)-low)
            painter.drawRect(self._rect)
            painter.fillRect(QRectF(0, 0, self._rect.width()*max(0, min(1, fraction)), self._rect.height()), QColor("#356ad4"))
        else:
            painter.drawRect(self._rect)

        if self.isSelected():
            painter.setBrush(Qt.NoBrush)
            painter.setPen(self._selected_pen)
            painter.drawRect(self._rect)

    def itemChange(self, change, value):
        if change == QGraphicsObject.ItemSelectedHasChanged:
            self._update_handle_visibility()
            self.update()
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        self._start_pos = self.pos()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        if self._suspend_emit or self.pos() == getattr(self, "_start_pos", None):
            return
        pos = self.pos()
        self.moved.emit(self.node_id, pos.x(), pos.y())

    def keyPressEvent(self, event) -> None:
        if not self.flags() & self.ItemIsMovable:
            return super().keyPressEvent(event)
        step = 10 if (event.modifiers() & Qt.ShiftModifier) else 1
        if getattr(self.scene(), "snap", True):
            step = self.scene().grid_size()
        pos = self.pos()

        if event.key() == Qt.Key_Left:
            self.setPos(max(0, pos.x() - step), pos.y())
        elif event.key() == Qt.Key_Right:
            self.setPos(pos.x() + step, pos.y())
        elif event.key() == Qt.Key_Up:
            self.setPos(pos.x(), max(0, pos.y() - step))
        elif event.key() == Qt.Key_Down:
            self.setPos(pos.x(), pos.y() + step)
        else:
            super().keyPressEvent(event)
            return

        new_pos = self.pos()
        self.moved.emit(self.node_id, new_pos.x(), new_pos.y())
        event.accept()

    def apply_model_state(
        self,
        *,
        x: float,
        y: float,
        width: float,
        height: float,
        title: str,
        background: str,
        foreground: str,
    ) -> None:
        """
        Update the item in place from model values.
        """
        self._suspend_emit = True
        try:
            self.prepareGeometryChange()
            self.setPos(x, y)
            self._rect = QRectF(0, 0, width, height)
            self._brush = QBrush(QColor(background))
            self.label.setText(title)
            self.label.setBrush(QBrush(QColor(foreground)))
            self.label.setPos(8, 8)
            self._update_handles()
            self.update()
        finally:
            self._suspend_emit = False

    def _create_handles(self) -> None:
        for name in ("nw", "n", "ne", "e", "se", "s", "sw", "w"):
            handle = ResizeHandle(name, self)
            handle.dragged.connect(self._resize_from_handle)
            handle.setZValue(1e8)
            self.handles[name] = handle

    def _update_handles(self) -> None:
        if not self.handles:
            return
        r = self._rect
        positions = {
            "nw": (r.left(), r.top()),
            "n": (r.center().x(), r.top()),
            "ne": (r.right(), r.top()),
            "e": (r.right(), r.center().y()),
            "se": (r.right(), r.bottom()),
            "s": (r.center().x(), r.bottom()),
            "sw": (r.left(), r.bottom()),
            "w": (r.left(), r.center().y()),
        }

        for name, handle in self.handles.items():
            x, y = positions[name]
            handle.setPos(x, y)

    def _update_handle_visibility(self) -> None:
        visible = self.isSelected() and not getattr(self, "locked", False)
        if visible and not self.handles:
            self._create_handles()
            self._update_handles()
        for handle in self.handles.values():
            handle.setVisible(visible)

    def _resize_from_handle(self, handle_name: str, scene_x: float, scene_y: float) -> None:
        item_pos = self.pos()
        point = self.mapFromScene(scene_x, scene_y)
        local_x, local_y = point.x(), point.y()

        left = self._rect.left()
        top = self._rect.top()
        right = self._rect.right()
        bottom = self._rect.bottom()

        if "w" in handle_name:
            left = min(local_x, right - self._min_width)
        if "e" in handle_name:
            right = max(local_x, left + self._min_width)
        if "n" in handle_name:
            top = min(local_y, bottom - self._min_height)
        if "s" in handle_name:
            bottom = max(local_y, top + self._min_height)

        new_x = item_pos.x() + left
        new_y = item_pos.y() + top
        new_width = right - left
        new_height = bottom - top

        self.prepareGeometryChange()
        self.setPos(new_x, new_y)
        self._rect = QRectF(0, 0, new_width, new_height)
        self.label.setPos(8, 8)
        self._update_handles()
        self.update()

    def finish_resize(self, handle):
        x, y = self.pos().toTuple()
        w, h = self._rect.width(), self._rect.height()
        if getattr(self.scene(), "snap", True):
            grid = self.scene().grid_size()
            if "e" in handle or "w" in handle:
                size = max(grid, round(w/grid)*grid)
                if "w" in handle:
                    x += w-size
                w = size
            if "s" in handle or "n" in handle:
                size = max(grid, round(h/grid)*grid)
                if "n" in handle:
                    y += h-size
                h = size
        self.resized.emit(self.node_id, x, y, w, h)
