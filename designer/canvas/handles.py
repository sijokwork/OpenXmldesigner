"""
Resize handle items for design-time resizing.
"""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPen
from PySide6.QtWidgets import QGraphicsObject


HANDLE_SIZE = 8.0


class ResizeHandle(QGraphicsObject):
    """
    Small draggable resize handle attached to a DesignItem.
    """

    dragged = Signal(str, float, float)

    def __init__(self, handle_name: str, parent=None) -> None:
        super().__init__(parent)
        self.handle_name = handle_name
        self._rect = QRectF(-HANDLE_SIZE / 2, -HANDLE_SIZE / 2, HANDLE_SIZE, HANDLE_SIZE)
        self._brush = QBrush(QColor("#ffffff"))
        self._pen = QPen(QColor("#2563eb"), 1)
        self.setAcceptedMouseButtons(Qt.LeftButton)
        self.setFlag(QGraphicsObject.ItemIsSelectable, False)

    def boundingRect(self) -> QRectF:
        return self._rect

    def paint(self, painter, option, widget=None) -> None:
        painter.setBrush(self._brush)
        painter.setPen(self._pen)
        painter.drawRect(self._rect)

    def mouseMoveEvent(self, event) -> None:
        parent = self.parentItem()
        if parent is None:
            return
        scene_pos = event.scenePos()
        self._changed = True
        self.dragged.emit(self.handle_name, scene_pos.x(), scene_pos.y())

    def mousePressEvent(self, event) -> None:
        self._changed = False
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        event.accept()
        if self._changed:
            self.parentItem().finish_resize(self.handle_name)
