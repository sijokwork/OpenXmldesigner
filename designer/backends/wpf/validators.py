"""
Validation helpers for restricted WPF designer content.
"""

from __future__ import annotations

from designer.core.document import DesignerDocument


class WpfValidator:
    """
    Basic document validation for the WPF backend.
    """

    def validate(self, document: DesignerDocument) -> list[str]:
        """
        Return a list of validation errors.
        """
        errors: list[str] = []

        if document.root.type_name not in {"Canvas", "Grid", "StackPanel", "Border"}:
            errors.append("Root element should be a supported container.")

        self._validate_node(document.root, errors)
        return errors

    def _validate_node(self, node, errors: list[str]) -> None:
        if not node.id:
            errors.append(f"{node.type_name} is missing an id.")

        for child in node.children:
            self._validate_node(child, errors)