"""Load digitized Kauffer 1793 layers in the sheet metric frame."""

from __future__ import annotations

import json

from shapely.geometry import Point, shape

from kauffer_scan import GEOJSON_PATH, LABELS_PATH, load_meta, m_to_crop, scan_to_m


def load_kauffer() -> dict:
    data = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    layers: dict[str, list] = {}
    for feat in data.get("features") or []:
        kind = (feat.get("properties") or {}).get("kind") or ""
        geom = shape(feat["geometry"])
        if geom.is_empty:
            continue
        layers.setdefault(kind, []).append(geom)
    return {"layers": layers, "meta": load_meta()}


def load_sheet_labels() -> list[dict]:
    if not LABELS_PATH.exists():
        return []
    payload = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
    return list(payload.get("labels") or [])


def label_meters(label: dict, meta: dict) -> tuple[float, float]:
    return scan_to_m(float(label["sx"]), float(label["sy"]), meta)


def label_crop(label: dict, meta: dict) -> tuple[float, float]:
    x, y = label_meters(label, meta)
    return m_to_crop(x, y, meta)


def as_point(geom) -> Point | None:
    if geom is None or geom.is_empty:
        return None
    if geom.geom_type == "Point":
        return geom
    return geom.centroid
