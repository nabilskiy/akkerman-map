#!/usr/bin/env python3
"""Place named 1770-1793 Akkerman landmarks on the Ottoman GeoJSON."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import Point, Polygon, mapping, shape
from shapely.ops import nearest_points, unary_union

from liman_geom import liman_polygon

ROOT = Path(__file__).resolve().parent.parent
GEOJSON_PATH = ROOT / "data" / "akkerman-1770.geojson"
META_PATH = ROOT / "output" / "akkerman-topdown.json"
OSM_PATH = ROOT / "output" / "osm.json"

WGS84 = "EPSG:4326"
UTM = "EPSG:32636"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)
_to_ll = Transformer.from_crs(UTM, WGS84, always_xy=True)

LANDMARK_KINDS = {
    "church",
    "hammam",
    "market",
    "civic",
    "pier",
    "ruin",
    "well",
    "mahalle",
    "glacis",
    "water_gate",
}

# Overlay pixels on the Fig. 1 / top-down frame, except the two surviving churches.
LANDMARKS = (
    {"kind": "civic", "name": "Будинок паші", "px": 8971.0, "py": 1845.7, "w": 16.0, "h": 11.0, "angle": 8},
    {"kind": "civic", "name": "Яничарський будинок", "px": 9077.7, "py": 1423.5, "w": 14.0, "h": 10.0, "angle": -12},
    {"kind": "hammam", "name": "Хамам Торгового двору", "px": 8914.0, "py": 1634.7, "w": 12.0, "h": 9.0, "angle": 6},
    {"kind": "water_gate", "name": "Водяні ворота", "px": 9098.4, "py": 1616.0},
    {"kind": "ruin", "name": "Руїни мечеті", "px": 9127.8, "py": 1727.6, "w": 11.0, "h": 8.0, "angle": 10},
    {"kind": "pier", "name": "Стамбульська пристань", "px": 9296.0, "py": 1455.7, "w": 28.0, "h": 7.0},
    {"kind": "civic", "name": "Митниця", "px": 9242.9, "py": 1520.0, "w": 15.0, "h": 10.0, "angle": 18},
    {"kind": "hammam", "name": "Хамам Султан Селім", "px": 9308.0, "py": 1727.0, "w": 16.0, "h": 12.0, "angle": 22},
    {"kind": "ruin", "name": "Хан-Джамі", "px": 9335.1, "py": 1754.6, "w": 12.0, "h": 10.0, "angle": 16},
    {"kind": "market", "name": "Ринок", "px": 9268.4, "py": 1864.4, "w": 28.0, "h": 16.0, "angle": 14},
    {"kind": "market", "name": "Місцеві лавки", "px": 9244.8, "py": 1902.6, "w": 22.0, "h": 8.0, "angle": 12},
    {"kind": "church", "name": "Грецька церква", "lon": 30.355909, "lat": 46.199081, "w": 16.0, "h": 10.0, "angle": 18},
    {"kind": "church", "name": "Вірменська церква", "lon": 30.355574, "lat": 46.198056, "w": 15.0, "h": 10.0, "angle": 12},
    {"kind": "pier", "name": "Очаківська пристань", "px": 9716.0, "py": 1831.6, "w": 26.0, "h": 6.5},
    {"kind": "pier", "name": "Пристань Джебі-оглу", "px": 10083.4, "py": 2209.1, "w": 26.0, "h": 6.5},
    {"kind": "glacis", "name": "Гласіс", "px": 9221.4, "py": 1669.6, "w": 70.0, "h": 42.0, "angle": 28},
    {"kind": "civic", "name": "Будинок суду", "px": 9469.3, "py": 2046.2, "w": 14.0, "h": 10.0, "angle": 8},
    {"kind": "civic", "name": "Адміністративний будинок", "px": 9400.1, "py": 2096.2, "w": 15.0, "h": 10.0, "angle": 4},
    {"kind": "market", "name": "Вірменський базар", "px": 9570.0, "py": 2107.7, "w": 20.0, "h": 8.0, "angle": 10},
    {"kind": "well", "name": "Колодязь", "px": 7574.1, "py": 2602.5},
    {"kind": "garden", "name": "Сад Торгового двору", "px": 8987.7, "py": 1789.2, "w": 36.0, "h": 24.0, "angle": 8},
    {"kind": "cemetery", "name": "Кладовище Грецької церкви", "px": 9708.0, "py": 1896.0, "w": 28.0, "h": 22.0, "angle": 16},
    {"kind": "cemetery", "name": "Кладовище Вірменської церкви", "px": 9664.0, "py": 2088.0, "w": 26.0, "h": 20.0, "angle": 12},
    {"kind": "mahalle", "name": "Водна махала", "px": 7860.9, "py": 2184.8},
    {"kind": "mahalle", "name": "Зміїна махала", "px": 8280.0, "py": 2280.0},
    {"kind": "mahalle", "name": "Махала Кечкек", "px": 8680.0, "py": 2720.0},
    {"kind": "mahalle", "name": "Майдан махала", "px": 9050.0, "py": 2920.0},
    {"kind": "mahalle", "name": "Вірменська махала", "px": 9540.0, "py": 2140.0},
    {"kind": "mahalle", "name": "Грецька махала", "px": 9560.0, "py": 1860.0},
    {"kind": "mahalle", "name": "Циганська махала", "px": 9620.0, "py": 2680.0},
    {"kind": "mahalle", "name": "Махала Хаджі Мустафа", "px": 8780.0, "py": 2140.0},
)


def _px_to_utm(px: float, py: float, meta: dict) -> tuple[float, float]:
    return meta["minx"] + px / meta["px_per_m"], meta["maxy"] - py / meta["px_per_m"]


def _utm_to_px(x: float, y: float, meta: dict) -> tuple[float, float]:
    return (x - meta["minx"]) * meta["px_per_m"], (meta["maxy"] - y) * meta["px_per_m"]


def _rect(cx: float, cy: float, width: float, height: float, angle_deg: float = 0.0) -> Polygon:
    poly = Polygon(
        [
            (cx - width / 2, cy - height / 2),
            (cx + width / 2, cy - height / 2),
            (cx + width / 2, cy + height / 2),
            (cx - width / 2, cy + height / 2),
        ]
    )
    if abs(angle_deg) < 0.1:
        return poly
    from shapely.affinity import rotate

    return rotate(poly, angle_deg, origin=(cx, cy), use_radians=False)


def _pier(cx: float, cy: float, length: float, width: float, liman) -> Polygon:
    if liman is None or liman.is_empty:
        return _rect(cx, cy, length, width, 20)
    shore = nearest_points(Point(cx, cy), liman.boundary)[1]
    dx, dy = shore.x - cx, shore.y - cy
    if abs(dx) + abs(dy) < 0.4:
        # Already on the water: push further along the local shore normal.
        nearest = nearest_points(Point(cx, cy), liman.centroid)[1]
        dx, dy = nearest.x - cx, nearest.y - cy
    norm = max((dx * dx + dy * dy) ** 0.5, 0.1)
    ux, uy = dx / norm, dy / norm
    px, py = -uy, ux
    inland = (cx - ux * 4.0, cy - uy * 4.0)
    water = (cx + ux * (length - 4.0), cy + uy * (length - 4.0))
    hw = width / 2
    return Polygon(
        [
            (inland[0] + px * hw, inland[1] + py * hw),
            (water[0] + px * hw, water[1] + py * hw),
            (water[0] - px * hw, water[1] - py * hw),
            (inland[0] - px * hw, inland[1] - py * hw),
        ]
    )


def _feature(kind: str, name: str, geom) -> dict:
    if geom.geom_type == "Point":
        lon, lat = _to_ll.transform(geom.x, geom.y)
        geometry = {"type": "Point", "coordinates": [lon, lat]}
    else:
        geometry = mapping(Polygon([_to_ll.transform(x, y) for x, y in geom.exterior.coords]))
    return {"type": "Feature", "properties": {"kind": kind, "name": name}, "geometry": geometry}


def _utm_poly(feat) -> Polygon | None:
    geom = shape(feat["geometry"])
    if geom.geom_type != "Polygon":
        return None
    return Polygon([_to_utm.transform(x, y) for x, y in geom.exterior.coords])


def main() -> int:
    if not GEOJSON_PATH.exists() or not META_PATH.exists():
        print("Missing Ottoman GeoJSON or top-down meta", file=sys.stderr)
        return 1
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    data = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    liman = liman_polygon(json.loads(OSM_PATH.read_text(encoding="utf-8"))) if OSM_PATH.exists() else None

    kept = []
    for feat in data.get("features") or []:
        props = feat.get("properties") or {}
        kind = props.get("kind")
        name = props.get("name") or ""
        if kind in LANDMARK_KINDS:
            continue
        if kind == "mosque" and "Хан" in name:
            continue
        if kind == "garden" and name == "Сад Торгового двору":
            continue
        if kind == "cemetery" and name in {"Кладовище Грецької церкви", "Кладовище Вірменської церкви"}:
            continue
        kept.append(feat)

    placed = []
    blockers = []
    for spec in LANDMARKS:
        if "lon" in spec:
            cx, cy = _to_utm.transform(spec["lon"], spec["lat"])
        else:
            cx, cy = _px_to_utm(spec["px"], spec["py"], meta)
        kind = spec["kind"]
        name = spec["name"]
        if kind in {"well", "mahalle", "water_gate"}:
            geom = Point(cx, cy)
        elif kind == "pier":
            geom = _pier(cx, cy, spec["w"], spec["h"], liman)
        else:
            geom = _rect(cx, cy, spec["w"], spec["h"], spec.get("angle", 0.0))
        placed.append(_feature(kind, name, geom))
        if kind in {"church", "hammam", "market", "civic", "ruin", "pier"}:
            blockers.append(geom.buffer(3.0) if geom.geom_type != "Point" else geom.buffer(6.0))
        if kind == "water_gate":
            blockers.append(Point(cx, cy).buffer(8.0))

    blocked = unary_union(blockers) if blockers else None
    cleaned = []
    dropped_house = 0
    dropped_yard = 0
    for feat in kept:
        kind = (feat.get("properties") or {}).get("kind")
        if kind not in {"house", "yard"}:
            cleaned.append(feat)
            continue
        poly = _utm_poly(feat)
        if poly is None:
            continue
        if liman is not None and liman.contains(poly.centroid):
            if kind == "house":
                dropped_house += 1
            else:
                dropped_yard += 1
            continue
        if blocked is not None and blocked.intersects(poly):
            if kind == "house":
                dropped_house += 1
            else:
                dropped_yard += 1
            continue
        cleaned.append(feat)

    features = cleaned + placed
    GEOJSON_PATH.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")
    counts: dict[str, int] = {}
    for feat in features:
        kind = (feat.get("properties") or {}).get("kind") or "?"
        counts[kind] = counts.get(kind, 0) + 1
    print(f"Dropped houses={dropped_house} yards={dropped_yard}", file=sys.stderr)
    print("Kinds " + " ".join(f"{k}={v}" for k, v in sorted(counts.items())), file=sys.stderr)
    print(f"Wrote {GEOJSON_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
