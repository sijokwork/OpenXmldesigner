"""
Hierarchy panel showing the visual tree.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal, QSignalBlocker
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from designer.core.document import DesignerDocument
from designer.core.model import UiNode


class HierarchyPanel(QWidget):
    """
    Panel displaying a simple hierarchy of items in the document.
    """

    node_selected = Signal(object)
    dropped = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)

        self.tree = QTreeWidget()
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setDragDropMode(QTreeWidget.InternalMove)
        self.tree.dropEvent = self.drop
        self.tree.setColumnCount(3)
        self.tree.setHeaderLabels(["Element", "Type", "NodeId"])
        self.tree.setColumnHidden(2, True)

        layout = QVBoxLayout(self)
        layout.addWidget(self.tree)

        self.tree.itemSelectionChanged.connect(self._on_selection_changed)

    def load_document(self, document: DesignerDocument, selected_node_id: str | None = None) -> None:
        blocker = QSignalBlocker(self.tree)
        self.by_id = {}
        self.tree.clear()

        root_item = self._build_tree_item(document.root)
        self.tree.addTopLevelItem(root_item)
        self.tree.expandAll()

        self.select_node(selected_node_id)

    def select_node(self, node_id: str | None) -> None:
        with QSignalBlocker(self.tree):
            self.tree.clearSelection()
            for key in node_id if isinstance(node_id, list) else [node_id]:
                if key in self.by_id:
                    self.by_id[key].setSelected(True)

    def drop(self, event):
        target = self.tree.itemAt(event.position().toPoint())
        event.ignore()
        if target:
            self.dropped.emit(target.text(2))

    def _build_tree_item(self, node: UiNode) -> QTreeWidgetItem:
        display_name = str(node.properties.get("Name", node.type_name))
        item = QTreeWidgetItem([display_name, node.type_name, node.id])

        self.by_id[node.id] = item
        for child in node.children:
            item.addChild(self._build_tree_item(child))

        return item

    def _on_selection_changed(self):
        self.node_selected.emit([item.text(2) for item in self.tree.selectedItems()])
