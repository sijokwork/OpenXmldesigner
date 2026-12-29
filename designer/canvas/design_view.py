"""
Design view widget for the XAML Designer.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QPainter
from PySide6.QtWidgets import QGraphicsView

from designer.canvas.design_item import DesignItem
from designer.canvas.design_scene import DesignScene
from designer.canvas.layout_helpers import snap_point
from designer.core.document import DesignerDocument


class DesignView(QGraphicsView):
    """
    Graphics view hosting the design scene.
    """

    item_selected = Signal(object)
    item_moved = Signal(str, float, float)
    item_resized = Signal(str, float, float, float, float)
    control_dropped = Signal(str, int, int, object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.scene_ref = DesignScene(self)
        self.setScene(self.scene_ref)
        self._snap_enabled = True

        self._configure_view()
        self.scene_ref.selectionChanged.connect(self._on_scene_selection_changed)
        self.scene_ref.item_moved.connect(self.item_moved.emit)
        self.scene_ref.item_resized.connect(self.item_resized.emit)

    def _configure_view(self) -> None:
        self.setRenderHint(QPainter.Antialiasing, False)
        self.setRenderHint(QPainter.TextAntialiasing, True)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setAlignment(Qt.AlignCenter)
        self.setAcceptDrops(True)
        self.setViewportUpdateMode(QGraphicsView.BoundingRectViewportUpdate)
        self.setCacheMode(QGraphicsView.CacheBackground)

    def load_document(self, document: DesignerDocument, selected_node_id: str | None = None) -> None:
        self.scene_ref.load_document(document)
        QTimer.singleShot(0, self, self.fit_canvas)
        self.scene_ref.select_node(selected_node_id)

    def fit_canvas(self):
        self.fitInView(self.scene_ref.canvas_item.rect().adjusted(-20, -20, 20, 20), Qt.KeepAspectRatio)

    def refresh_document(self, document: DesignerDocument, selected_node_id: str | None = None) -> None:
        if self.scene_ref._document is not document:
            self.load_document(document, selected_node_id)
            return
        self.scene_ref.refresh_from_document()
        self.scene_ref.select_node(selected_node_id)

    def select_node(self, node_id: str | None) -> None:
        self.scene_ref.select_node(node_id)

    def set_grid_visible(self, visible: bool) -> None:
        self.scene_ref.set_grid_visible(visible)
        self.viewport().update()

    def set_snap_enabled(self, enabled: bool) -> None:
        self.scene_ref.snap = self._snap_enabled = enabled

    def is_snap_enabled(self) -> bool:
        return self._snap_enabled

    def snap_point(self, x: float, y: float) -> tuple[int, int]:
        sx, sy = snap_point(x, y, self.scene_ref.grid_size())
        return int(round(sx)), int(round(sy))

    def _on_scene_selection_changed(self) -> None:
        items = self.scene_ref.selectedItems()
        ids = [item.node_id for item in items if isinstance(item, DesignItem)]
        self.item_selected.emit(ids if len(ids) > 1 else next(iter(ids), None))

    def mousePressEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self.pan = event.position()
            self.setCursor(Qt.ClosedHandCursor)
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if getattr(self, "pan", None) is not None:
            delta = self.pan - event.position()
            self.pan = event.position()
            for bar, d in ((self.horizontalScrollBar(), delta.x()), (self.verticalScrollBar(), delta.y())):
                bar.setValue(bar.value()+round(d))
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MiddleButton:
            self.pan = None
            self.unsetCursor()
            return
        super().mouseReleaseEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasFormat("application/x-designer-control"):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasFormat("application/x-designer-control"):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasFormat("application/x-designer-control"):
            control_type = bytes(event.mimeData().data("application/x-designer-control")).decode("utf-8")
            scene_pos = self.mapToScene(event.position().toPoint())

            x = max(0, int(round(scene_pos.x())))
            y = max(0, int(round(scene_pos.y())))


            target_node_id = self.scene_ref.item_at_scene_pos(scene_pos.x(), scene_pos.y())
            self.control_dropped.emit(control_type, x, y, target_node_id)
            event.acceptProposedAction()
            return

        super().dropEvent(event)

    def wheelEvent(self, event) -> None:
        zoom_in_factor = 1.15
        zoom_out_factor = 1 / zoom_in_factor

        factor = zoom_in_factor if event.angleDelta().y() > 0 else zoom_out_factor
        if not 0.1 <= self.transform().m11()*factor <= 8:
            return
        if event.angleDelta().y() > 0:
            self.scale(zoom_in_factor, zoom_in_factor)
        else:
            self.scale(zoom_out_factor, zoom_out_factor)