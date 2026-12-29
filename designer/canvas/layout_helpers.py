"""
Layout helper functions for design-time placement.
"""

from __future__ import annotations


def snap_to_grid(value: float, grid_size: int = 10) -> float:
    """
    Snap a numeric position or size to the nearest grid line.
    """
    if grid_size <= 0:
        return value

    return round(value / grid_size) * grid_size


def snap_point(x: float, y: float, grid_size: int = 10) -> tuple[float, float]:
    """
    Snap a point to the nearest grid intersection.
    """
    return snap_to_grid(x, grid_size), snap_to_grid(y, grid_size)