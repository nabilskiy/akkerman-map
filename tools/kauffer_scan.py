"""Shared frame for the 1793 Kauffer sheet of Akkerman."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCAN_PATH = ROOT / "docs" / "maps_1700" / "Топографічна_карта_Аккерману_(1793).jpg"
CROP_PATH = ROOT / "output" / "kauffer-scan.png"
META_PATH = ROOT / "output" / "kauffer-scan.json"
GEOJSON_PATH = ROOT / "data" / "kauffer-1793.geojson"
LABELS_PATH = ROOT / "data" / "kauffer-1793-labels.json"
PREVIEW_PATH = ROOT / "output" / "kauffer-digitize-preview.png"

# Map drawing on the scan: town, fortress, liman. Empty corner and legend stay out.
MAP_CROP = (80, 30, 4720, 2400)
TOISE_M = 1.949036
SCALE_TOISES = 200.0
# Measured on the scan: left divided hundred and the right hundred of the bar.
SCALE_PX = (2686, 3440)


def load_meta() -> dict:
    return json.loads(META_PATH.read_text(encoding="utf-8"))


def scan_to_m(sx: float, sy: float, meta: dict) -> tuple[float, float]:
    x0, _y0, _x1, y1 = meta["crop"]
    ppm = meta["px_per_m"]
    return (sx - x0) / ppm, (y1 - sy) / ppm


def m_to_scan(x: float, y: float, meta: dict) -> tuple[float, float]:
    x0, _y0, _x1, y1 = meta["crop"]
    ppm = meta["px_per_m"]
    return x0 + x * ppm, y1 - y * ppm


def m_to_crop(x: float, y: float, meta: dict) -> tuple[float, float]:
    sx, sy = m_to_scan(x, y, meta)
    x0, y0, _x1, _y1 = meta["crop"]
    return sx - x0, sy - y0
