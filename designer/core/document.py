"""
Document model for the designer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import copy
import json
import uuid

from designer.core.model import UiNode


@dataclass
class DesignerDocument:
    """
    Represents the current editable document.
    """

    root: UiNode = field(default_factory=lambda: UiNode(
        id="root_canvas",
        type_name="Canvas",
        properties={
            "Width": 1280,
            "Height": 720,
            "Background": "#FFFFFF",
            "Name": "RootCanvas",
        },
    ))
    file_path: str | None = None
    is_dirty: bool = False

    def create_node(self, type_name: str, properties: dict[str, Any] | None = None) -> UiNode:
        node_id = f"{type_name.lower()}_{uuid.uuid4().hex[:8]}"

        normalized_properties = dict(properties or {})
        if "Name" not in normalized_properties:
            normalized_properties["Name"] = node_id.replace(":", "_")

        return UiNode(
            id=node_id,
            type_name=type_name,
            properties=normalized_properties,
        )

    def clone_node_with_new_ids(self, node: UiNode) -> UiNode:
        """
        Deep clone a node tree and assign fresh ids and names.
        """
        cloned = copy.deepcopy(node)
        self._regenerate_node_ids(cloned)
        return cloned

    def _regenerate_node_ids(self, node: UiNode) -> None:
        new_id = f"{node.type_name.lower()}_{uuid.uuid4().hex[:8]}"
        node.id = new_id
        node.properties["Name"] = new_id.replace(":", "_")

        for child in node.children:
            child.parent_id = node.id
            self._regenerate_node_ids(child)

    def add_node(self, parent_id: str, node: UiNode) -> bool:
        parent = self.root.find_by_id(parent_id)
        if parent is None:
            return False

        if not self.can_accept_child(parent, node.type_name):
            return False

        parent.add_child(node)
        self.is_dirty = True
        return True

    def can_accept_child(self, parent: UiNode, child_type_name: str) -> bool:
        """
        Basic container rules.
        """
        if parent.type_name in {"Border", "Window", "Page", "UserControl", "ScrollViewer", "materialDesign:Card"}:
            return len(parent.children) == 0

        if parent.type_name in {"Canvas", "Grid", "StackPanel", "DockPanel", "UniformGrid", "WrapPanel"}:
            return True


        return False

    def remove_node(self, node_id: str) -> bool:
        if self.root.id == node_id:
            return False

        removed = self._remove_node_recursive(self.root, node_id)
        if removed:
            self.is_dirty = True
        return removed

    def _remove_node_recursive(self, parent: UiNode, node_id: str) -> bool:
        for index, child in enumerate(parent.children):
            if child.id == node_id:
                del parent.children[index]
                return True

            if self._remove_node_recursive(child, node_id):
                return True

        return False

    def find_node(self, node_id: str | None) -> UiNode | None:
        if not node_id:
            return None
        return self.root.find_by_id(node_id)

    def find_parent_of(self, node_id: str) -> UiNode | None:
        """
        Find a node's parent.
        """
        if self.root.id == node_id:
            return None
        return self._find_parent_recursive(self.root, node_id)

    def _find_parent_recursive(self, parent: UiNode, node_id: str) -> UiNode | None:
        for child in parent.children:
            if child.id == node_id:
                return parent

            found = self._find_parent_recursive(child, node_id)
            if found is not None:
                return found

        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "file_path": self.file_path,
            "is_dirty": self.is_dirty,
            "root": self.root.to_dict(),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=4)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DesignerDocument":
        return cls(
            root=UiNode.from_dict(data["root"]),
            file_path=data.get("file_path"),
            is_dirty=data.get("is_dirty", False),
        )

    @classmethod
    def from_json(cls, json_text: str) -> "DesignerDocument":
        return cls.from_dict(json.loads(json_text))