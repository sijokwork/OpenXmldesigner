"""
Toolbox panel for available controls.
"""

from __future__ import annotations

from PySide6.QtCore import QMimeData, QPoint, Signal, Qt
from designer.backends.wpf.metadata import WPF_CONTROL_METADATA
from PySide6.QtGui import QDrag
from PySide6.QtWidgets import QListWidget, QListWidgetItem, QVBoxLayout, QWidget


class ToolboxPanel(QWidget):
    """
    Panel showing controls that can be added to the designer.
    """

    control_double_clicked = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.control_list = QListWidget()
        self.control_list.setDragEnabled(True)
        self._drag_start_position = QPoint()

        self._populate_controls()

        layout = QVBoxLayout(self)
        layout.addWidget(self.control_list)

        self.control_list.itemDoubleClicked.connect(self._on_item_double_clicked)

        # attach mouse handlers
        self.control_list.mousePressEvent = self._mouse_press_event_wrapper(self.control_list.mousePressEvent)
        self.control_list.mouseMoveEvent = self._mouse_move_event_wrapper(self.control_list.mouseMoveEvent)

    def _populate_controls(self) -> None:
        for control_name in WPF_CONTROL_METADATA:
            QListWidgetItem(control_name, self.control_list)

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        self.control_double_clicked.emit(item.text())

    def _mouse_press_event_wrapper(self, original_handler):
        def handler(event):
            if event.button() == Qt.LeftButton:
                self._drag_start_position = event.pos()
            original_handler(event)
        return handler

    def _mouse_move_event_wrapper(self, original_handler):
        def handler(event):
            if not (event.buttons() & Qt.LeftButton):
                original_handler(event)
                return

            if (event.pos() - self._drag_start_position).manhattanLength() < 4:
                original_handler(event)
                return

            item = self.control_list.currentItem()
            if item is None:
                original_handler(event)
                return

            mime_data = QMimeData()
            mime_data.setData("application/x-designer-control", item.text().encode("utf-8"))

            drag = QDrag(self.control_list)
            drag.setMimeData(mime_data)
            drag.exec(Qt.CopyAction)

            original_handler(event)
        return handler