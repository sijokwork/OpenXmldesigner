"""
Helpers to convert model data into design-time drawing settings.
"""

from __future__ import annotations

from designer.backends.shared.color_parser import normalize_hex_color


class WpfDesignRenderer:
    """
    Basic design-time renderer abstraction.
    """

    def get_display_text(self, type_name: str, properties: dict) -> str:
        if type_name in ("ProgressBar", "Grid", "Canvas", "StackPanel", "DockPanel", "UniformGrid", "WrapPanel", "Border", "materialDesign:Card"):
            return ""
        if type_name.endswith(":Card"):
            return ""
        if type_name.endswith(":PackIcon"):
            kind = str(properties.get("Kind", "Icon"))
            return {"Home": "⌂", "Check": "✓", "Close": "×", "Menu": "☰", "Plus": "+"}.get(kind, kind)
        if type_name == "Button":
            return str(properties.get("Content", "Button"))

        if type_name == "TextBlock":
            return str(properties.get("Text", "TextBlock"))

        if type_name == "TextBox":
            text = str(properties.get("Text", ""))
            hint = next((v for k,v in properties.items() if k.endswith("HintAssist.Hint")), None)
            return text or str(hint or "TextBox")

        return str(properties.get("Content", properties.get("Text", type_name)))

    def get_background(self, type_name: str, properties: dict) -> str:
        default_map = {
            "TextBlock": "transparent",
            "Button": "#DBEAFE",
            "TextBox": "#FFFFFF",
            "Canvas": "#FFFFFF",
            "Grid": "#FFFFFF",
            "StackPanel": "#FFFFFF",
            "Border": "#FFFFFF",
        }
        fallback = default_map.get(type_name, "#F6F8FD" if type_name.endswith(":Card") else "#DBEAFE")
        color = properties.get("Background", fallback)
        return normalize_hex_color(fallback if str(color).startswith("{") else color)

    def get_foreground(self, type_name: str, properties: dict) -> str:
        return normalize_hex_color(properties.get("Foreground", "#111827"))