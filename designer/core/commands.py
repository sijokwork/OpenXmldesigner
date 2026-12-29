"""
Command classes for undoable document actions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from designer.core.document import DesignerDocument
from designer.core.model import UiNode


class DesignerCommand:
    """
    Base command interface.
    """

    def execute(self) -> bool:
        raise NotImplementedError

    def undo(self) -> bool:
        raise NotImplementedError


@dataclass
class AddNodeCommand(DesignerCommand):
    """
    Command to add a node to the document.
    """

    document: DesignerDocument
    parent_id: str
    node: UiNode

    def execute(self) -> bool:
        return self.document.add_node(self.parent_id, self.node)

    def undo(self) -> bool:
        return self.document.remove_node(self.node.id)


@dataclass
class RemoveNodeCommand(DesignerCommand):
    """
    Command to remove a node from the document.
    """

    document: DesignerDocument
    node_id: str
    _removed_node: UiNode | None = None
    _removed_parent_id: str | None = None

    def execute(self) -> bool:
        if self.document.root.id == self.node_id:
            return False

        parent, node = self._find_parent_and_node(self.document.root, self.node_id)
        if parent is None or node is None:
            return False

        self._index = parent.children.index(node)
        self._removed_parent_id = parent.id
        self._removed_node = node
        return self.document.remove_node(self.node_id)

    def undo(self) -> bool:
        if self._removed_node is None or self._removed_parent_id is None:
            return False
        parent = self.document.find_node(self._removed_parent_id)
        if not parent:
            return False
        parent.children.insert(self._index, self._removed_node)
        self.document.is_dirty = True
        return True

    def _find_parent_and_node(self, parent: UiNode, node_id: str) -> tuple[UiNode | None, UiNode | None]:
        for child in parent.children:
            if child.id == node_id:
                return parent, child

            found_parent, found_node = self._find_parent_and_node(child, node_id)
            if found_node is not None:
                return found_parent, found_node

        return None, None


@dataclass
class UpdateNodePropertyCommand(DesignerCommand):
    """
    Command to update a single node property.
    """

    document: DesignerDocument
    node_id: str
    property_name: str
    new_value: Any


    def execute(self):
        self.change = UpdateProperties(self.document, self.node_id, {self.property_name: self.new_value})
        return self.change.execute()

    def undo(self):
        return self.change.undo()


@dataclass
class UpdateProperties(DesignerCommand):
    document: DesignerDocument
    node_id: str
    values: dict
    initial_node: UiNode | None = None

    def execute(self):
        # Canvas already resolved the item. Redo resolves against the restored tree.
        node = self.initial_node or self.document.find_node(self.node_id)
        self.initial_node = None
        if node is None:
            return False
        self.before = node.properties.copy()
        for key, value in self.values.items():
            if value is None:
                node.properties.pop(key, None)
            else:
                node.properties[key] = value
        if self.before == node.properties:
            return False
        self.document.is_dirty = True
        return True

    def undo(self):
        node = self.document.find_node(self.node_id)
        if node is None:
            return False
        node.properties = self.before.copy()
        self.document.is_dirty = True
        return True


@dataclass
class ReplaceRoot(DesignerCommand):
    document: DesignerDocument
    root: UiNode

    def execute(self):
        self.previous = self.document.root
        self.document.root = self.root
        self.document.is_dirty = True
        return True

    def undo(self):
        self.document.root = self.previous
        self.document.is_dirty = True
        return True


@dataclass
class ReorderChild(DesignerCommand):
    document: DesignerDocument
    parent: UiNode
    child: UiNode
    index: int

    def execute(self):
        self.previous = self.parent.children.index(self.child)
        if self.previous == self.index:
            return False
        self.parent.children.insert(self.index, self.parent.children.pop(self.previous))
        self.document.is_dirty = True
        return True

    def undo(self):
        self.parent.children.insert(self.previous, self.parent.children.pop(self.index))
        self.document.is_dirty = True
        return True
