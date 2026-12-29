"""
Core UI model objects for the designer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class UiNode:
    """
    Framework-neutral UI node used as the internal designer model.
    """

    id: str
    type_name: str
    properties: dict[str, Any] = field(default_factory=dict)
    children: list["UiNode"] = field(default_factory=list)
    parent_id: str | None = None
    extra_attributes: dict[str, Any] = field(default_factory=dict)

    fragments: list[tuple[int, str]] = field(default_factory=list)

    xml_context: dict = field(default_factory=dict)

    def add_child(self, child: "UiNode") -> None:
        child.parent_id = self.id
        self.children.append(child)

    def remove_child(self, child_id: str) -> bool:
        for index, child in enumerate(self.children):
            if child.id == child_id:
                del self.children[index]
                return True
        return False

    def find_by_id(self, node_id: str) -> "UiNode | None":
        if self.id == node_id:
            return self

        for child in self.children:
            found = child.find_by_id(node_id)
            if found is not None:
                return found

        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type_name": self.type_name,
            "properties": self.properties,
            "children": [child.to_dict() for child in self.children],
            "parent_id": self.parent_id,
            "fragments": self.fragments,
            "xml_context": self.xml_context,
            "extra_attributes": self.extra_attributes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "UiNode":
        node = cls(
            id=data["id"],
            type_name=data["type_name"],
            properties=data.get("properties", {}),
            xml_context=data.get("xml_context", {}),
            fragments=data.get("fragments", []),
            parent_id=data.get("parent_id"),
            extra_attributes=data.get("extra_attributes", {}),
        )

        for child_data in data.get("children", []):
            child = cls.from_dict(child_data)
            node.add_child(child)

        return node