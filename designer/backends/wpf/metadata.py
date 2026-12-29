"""
WPF control metadata used by the designer.
"""

from __future__ import annotations


WPF_CONTROL_METADATA: dict[str, dict] = {
    "Canvas": {
        "allowed_children": "many",
        "default_properties": {
            "Width": 1280,
            "Height": 720,
            "Background": "#FFFFFF",
        },
    },
    "Grid": {
        "allowed_children": "many",
        "default_properties": {
            "Width": 300,
            "Height": 200,
            "Background": "#FFFFFF",
        },
    },
    "StackPanel": {
        "allowed_children": "many",
        "default_properties": {
            "Width": 240,
            "Height": 180,
            "Background": "#FFFFFF",
        },
    },
    "Border": {
        "allowed_children": 1,
        "default_properties": {
            "Width": 200,
            "Height": 100,
            "Background": "#FFFFFF",
        },
    },
    "Button": {
        "allowed_children": 0,
        "default_properties": {
            "Width": 120,
            "Height": 40,
            "Content": "Button",
            "FontSize": 12,
            "Background": "#E5E7EB",
            "Foreground": "#111827",
        },
    },
    "TextBlock": {
        "allowed_children": 0,
        "default_properties": {
            "Width": 120,
            "Height": 32,
            "Text": "TextBlock",
            "FontSize": 12,
            "Foreground": "#111827",
        },
    },
    "TextBox": {
        "allowed_children": 0,
        "default_properties": {
            "Width": 160,
            "Height": 32,
            "Text": "",
            "FontSize": 12,
            "Background": "#FFFFFF",
            "Foreground": "#111827",
        },
    },
    "Image": {
        "allowed_children": 0,
        "default_properties": {
            "Width": 120,
            "Height": 120,
        },
    },
}

MATERIAL_NS = "http://materialdesigninxaml.net/winfx/xaml/themes"


def register_control(prefix, namespace, name, defaults):
    import re
    for part in (prefix, name):
        if not re.fullmatch(r"[A-Za-z_][\w.-]*", part) or part.lower() in {"xml", "xmlns", "x"}:
            raise ValueError("Invalid or reserved XML prefix or control name")
    if not namespace.strip() or not isinstance(defaults, dict):
        raise ValueError("Expected a namespace and a property map")
    for key, value in defaults.items():
        if not re.fullmatch(r"[A-Za-z_][\w.-]*", key) or key.startswith("xmlns") or not isinstance(value, (str, int, float)):
            raise ValueError("Invalid default property")
    qualified = prefix + ":" + name
    WPF_CONTROL_METADATA[qualified] = {
        "default_properties": {**defaults, "xmlns:" + prefix: namespace}
    }
    return qualified


register_control("materialDesign", MATERIAL_NS, "Card", {"Width": 260, "Height": 160, "Padding": 12, "Background": "#FFFFFF"})
register_control("materialDesign", MATERIAL_NS, "PackIcon", {"Width": 32, "Height": 32, "Kind": "Home"})

for control in ("CheckBox", "RadioButton"):
    WPF_CONTROL_METADATA[control] = {
        "default_properties": {"Content": control, "IsChecked": False, "Width": 120, "Height": 28}
    }

for panel in ("DockPanel", "UniformGrid", "WrapPanel"):
    WPF_CONTROL_METADATA[panel] = {
        "allowed_children": "many",
        "default_properties": {"Width": 300, "Height": 200, "Background": "#FFFFFF"}
    }

WPF_CONTROL_METADATA["ScrollViewer"] = {"allowed_children": 1, "default_properties": {"Width": 320, "Height": 240}}

WPF_CONTROL_METADATA["ProgressBar"] = {"allowed_children": 0, "default_properties": {
    "Width": 200, "Height": 12, "Minimum": 0, "Maximum": 100, "Value": 40}}
