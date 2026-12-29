"""
Shared color parsing helpers.
"""

from __future__ import annotations


def normalize_hex_color(value: object) -> str:
    """
    Normalize a color string to uppercase hex when possible.
    """
    text = str(value or "").strip()
    if not text:
        return "#000000"

    if text.startswith("#"):
        return text.upper()

    return text