"""Shared isometric projection helpers."""

from __future__ import annotations

import config


def iso_project(x: float, y: float, z: float, ox: float, oy: float) -> tuple[float, float]:
    lx = x - ox
    ly = y - oy
    s = config.ISO_SCALE
    sx = (lx - ly) * s
    # Screen Y grows downward. Negating the ground axis keeps north toward the
    # top and preserves left/right, so the isometric map is not mirrored.
    sy = -(lx + ly) * s * 0.5 - z * s
    return sx, sy


def depth_key(x: float, y: float, z: float = 0) -> float:
    # Smaller x+y is closer to the camera after the Y flip, so paint it later.
    return -(x + y) + z