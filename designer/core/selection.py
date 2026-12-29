"""
Selection state management for the designer.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class SelectionState:
    """
    Tracks the currently selected node ids.
    """

    selected_ids: list[str] = field(default_factory=list)

    def set_single(self, node_id: str) -> None:
        """
        Replace selection with one node.
        """
        self.selected_ids = [node_id]

    def set_many(self, node_ids: list[str]) -> None:
        """
        Replace selection with multiple ids.
        """
        self.selected_ids = list(dict.fromkeys(node_ids))

    def clear(self) -> None:
        """
        Clear all selection.
        """
        self.selected_ids.clear()

    def is_selected(self, node_id: str) -> bool:
        """
        Check whether a node is selected.
        """
        return node_id in self.selected_ids

    @property
    def primary_id(self) -> str | None:
        """
        Return the primary selected id.
        """
        return self.selected_ids[0] if self.selected_ids else None