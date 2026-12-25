"""Load the 1770-1793 Akkerman reconstruction geometry."""

from __future__ import annotations

import json
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

from config import UTM_EPSG
from liman_geom import liman_polygon

ROOT = Path(__file__).resolve().parent.parent
GEOJSON_PATH = ROOT / "data" / "akkerman-1770.geojson"
OSM_PATH = ROOT / "output" / "osm.json"
WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)


def _poly(geom) -> Polygon | None:
    if geom is None or geom.is_empty:
        return None
    if not geom.is_valid:
        geom = make_valid(geom)
    if geom.geom_type == "Polygon":
        return geom
    if geom.geom_type == "MultiPolygon":
        return max(geom.geoms, key=lambda g: g.area)
    return None


def _to_utm_geom(geom):
    if geom.geom_type == "Point":
        x, y = _to_utm.transform(geom.x, geom.y)
        return Point(x, y)
    if geom.geom_type == "Polygon":
        return Polygon([_to_utm.transform(x, y) for x, y in geom.exterior.coords])
    if geom.geom_type == "LineString":
        return LineString([_to_utm.transform(x, y) for x, y in geom.coords])
    return None


def load_ottoman() -> dict:
    data = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    layers: dict[str, list] = {
        "town": [],
        "street": [],
        "block": [],
        "house": [],
        "garden": [],
        "cemetery": [],
        "outer_wall": [],
        "gate": [],
        "mosque": [],
        "yard": [],
        "church": [],
        "hammam": [],
        "market": [],
        "civic": [],
        "pier": [],
        "ruin": [],
        "well": [],
        "mahalle": [],
        "glacis": [],
        "water_gate": [],
    }
    point_kinds = {"mosque", "gate", "well", "mahalle", "water_gate"}
    for feat in data.get("features") or []:
        kind = (feat.get("properties") or {}).get("kind")
        if kind not in layers:
            continue
        geom = _to_utm_geom(shape(feat["geometry"]))
        if geom is None:
            continue
        if kind in point_kinds:
            fallback = {
                "mosque": "Мечеть",
                "gate": "Міські ворота",
                "well": "Колодязь",
                "mahalle": "Махала",
                "water_gate": "Водяні ворота",
            }[kind]
            layers[kind].append((feat["properties"].get("name") or fallback, geom))
            continue
        if kind == "outer_wall" and geom.geom_type == "LineString":
            if geom.length > 12:
                layers[kind].append((feat["properties"].get("name") or "Вал", geom))
            continue
        poly = _poly(geom)
        min_area = 4 if kind in {"yard", "pier", "ruin", "hammam"} else 8
        if poly is None or poly.area < min_area:
            continue
        layers[kind].append((feat["properties"].get("name") or "", poly))
    liman = None
    if OSM_PATH.exists():
        liman = liman_polygon(json.loads(OSM_PATH.read_text(encoding="utf-8")))
    if liman is not None and not liman.is_empty:
        kept = []
        for name, poly in layers["cemetery"]:
            if liman.contains(poly.centroid) or poly.intersection(liman).area > poly.area * 0.45:
                continue
            clipped = _poly(poly.difference(liman.buffer(1.5)))
            if clipped is None or clipped.area < 8:
                continue
            kept.append((name, clipped))
        layers["cemetery"] = kept
    town = unary_union([poly for _name, poly in layers["town"]]) if layers["town"] else None
    return {"layers": layers, "town": town}
