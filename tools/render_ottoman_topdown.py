#!/usr/bin/env python3
"""Render the 1770-1793 Akkerman reconstruction as a north-up plan."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from pyproj import Transformer
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from cemetery_detail import draw_cemetery_plan
from config import BBOX_EAST, BBOX_NORTH, BBOX_SOUTH, BBOX_WEST, UTM_EPSG
from fortress_detail import fortress_courtyards, fortress_mass, fortress_paths, fortress_streets_frame_utm, fortress_tree_points
from fortress_geom import FORTRESS_PALETTE, build_fortress_parts
from liman_geom import clip_geom, iter_polygons, liman_polygon, shore_band
from ottoman_geom import load_ottoman
from ottoman_house import draw_ottoman_house_plan
from ottoman_landmarks import (
    draw_church_plan,
    draw_civic_plan,
    draw_glacis_plan,
    draw_hammam_plan,
    draw_market_plan,
    draw_mosque_plan,
    draw_pier_plan,
    draw_ruin_plan,
    draw_water_gate_plan,
    draw_well_plan,
    draw_yard_plan,
)
from ottoman_rampart import gate_post_points, wall_polygon
from park_district import tree_plan_style
from render_iso import load_osm
from render_topdown import PAD_M, PX_PER_M, _draw_geom, _draw_poly, _frame, _kind_order

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
OUT_PATH = ROOT / "output" / "akkerman-ottoman-topdown.png"
META_PATH = ROOT / "output" / "akkerman-ottoman-topdown.json"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

PALETTE = {
    "field": "#6f9a58",
    "town": "#cbb892",
    "block": "#d8c7a2",
    "street": "#c4b08c",
    "house": "#b08968",
    "garden": "#6aa35a",
    "wall": "#6a5e50",
    "water": "#4a8fc7",
    "shore": "#c2b48a",
    "mosque": "#d8c7a2",
    "dome": "#d4b15a",
    "tree": "#3f7a3c",
}


def _draw_tree(img: Image.Image, x: float, y: float, tx) -> None:
    radius, color = tree_plan_style(x, y, None)
    _draw_geom(img, Point(x, y).buffer(radius, resolution=8), color, tx)


def _scatter(poly: Polygon, step: float, blocked) -> list[tuple[float, float]]:
    if poly is None or poly.is_empty:
        return []
    minx, miny, maxx, maxy = poly.bounds
    pts: list[tuple[float, float]] = []
    x = minx + step * 0.5
    row = 0
    while x < maxx:
        y = miny + step * 0.5
        while y < maxy:
            jx = x + (1.3 if row % 2 else -0.8)
            jy = y + (0.9 if row % 2 else -1.1)
            pt = Point(jx, jy)
            if poly.contains(pt) and (blocked is None or not blocked.contains(pt)):
                pts.append((jx, jy))
            y += step
        x += step
        row += 1
    return pts


def main() -> int:
    if not OSM_PATH.exists():
        print("Missing output/osm.json", file=sys.stderr)
        return 1

    data = load_osm(OSM_PATH)
    ottoman = load_ottoman()
    layers = ottoman["layers"]
    town = ottoman["town"]
    fortress_parts = [part for part in build_fortress_parts(data) if part.kind != "shore"]

    minx, miny, maxx, maxy = _frame()
    width = int(round((maxx - minx) * PX_PER_M))
    height = int(round((maxy - miny) * PX_PER_M))

    def tx(x: float, y: float) -> tuple[float, float]:
        return (x - minx) * PX_PER_M, (maxy - y) * PX_PER_M

    img = Image.new("RGB", (width, height), PALETTE["field"])
    clip = box(minx, miny, maxx, maxy)
    liman_full = liman_polygon(data)
    shore = clip_geom(shore_band(liman_full), clip)
    liman = clip_geom(liman_full, clip)

    if town is not None:
        _draw_geom(img, town.intersection(clip), PALETTE["town"], tx)
    for _name, poly in layers["block"]:
        _draw_geom(img, poly.intersection(clip), PALETTE["block"], tx)
    for _name, poly in layers["garden"]:
        _draw_geom(img, poly.intersection(clip), PALETTE["garden"], tx)
    for _name, geom in layers["cemetery"]:
        if liman is not None and not liman.is_empty:
            geom = geom.difference(liman.buffer(1.0))
        for part in iter_polygons(geom):
            if part.area < 8:
                continue
            draw_cemetery_plan(img, {"elements": []}, part, [], clip, tx, _draw_geom)
    for _name, poly in layers["street"]:
        _draw_geom(img, poly.intersection(clip), PALETTE["street"], tx)
    for _name, poly in layers.get("yard", []):
        draw_yard_plan(img, poly, clip, tx, _draw_geom)
    for _name, poly in layers.get("glacis", []):
        draw_glacis_plan(img, poly, clip, tx, _draw_geom)
    for _name, poly in layers["house"]:
        draw_ottoman_house_plan(img, poly, clip, tx, _draw_geom)
    for _name, poly in layers.get("market", []):
        draw_market_plan(img, poly, clip, tx, _draw_geom)
    for _name, poly in layers.get("civic", []):
        draw_civic_plan(img, poly, clip, tx, _draw_geom)
    for _name, poly in layers.get("hammam", []):
        draw_hammam_plan(img, poly, clip, tx, _draw_geom)
    for _name, poly in layers.get("church", []):
        draw_church_plan(img, poly, clip, tx, _draw_geom)
    for _name, poly in layers.get("ruin", []):
        draw_ruin_plan(img, poly, clip, tx, _draw_geom)
    for _name, pt in layers.get("well", []):
        draw_well_plan(img, pt, clip, tx, _draw_geom)
    for _name, pt in layers.get("water_gate", []):
        draw_water_gate_plan(img, pt, clip, tx, _draw_geom)
    for _name, geom in layers["outer_wall"]:
        wall = wall_polygon(geom) if geom.geom_type == "LineString" else geom.buffer(1.6, join_style=2)
        _draw_geom(img, wall.intersection(clip), PALETTE["wall"], tx)
    wall_lines = [geom for _name, geom in layers["outer_wall"] if geom.geom_type == "LineString"]
    for _name, pt in layers["gate"]:
        for post_pt in gate_post_points(pt, wall_lines):
            _draw_geom(img, post_pt.buffer(2.1, resolution=8).intersection(clip), PALETTE["wall"], tx)

    for poly in iter_polygons(shore):
        _draw_geom(img, poly, PALETTE["shore"], tx)
    for poly in iter_polygons(liman):
        _draw_geom(img, poly, PALETTE["water"], tx)
    for _name, poly in layers.get("pier", []):
        draw_pier_plan(img, poly, clip, tx, _draw_geom)

    fort_frame = fortress_streets_frame_utm()
    mass = fortress_mass(fortress_parts)
    courts = fortress_courtyards(fortress_parts)
    fort_paths = fortress_paths(data, courts, fort_frame)
    for path in fort_paths:
        buf = path.buffer(1.45, cap_style=2, join_style=2)
        _draw_geom(img, buf.intersection(clip), "#d8c7a2", tx)
    for part in sorted(fortress_parts, key=lambda p: (_kind_order(p.kind), p.geometry.area)):
        color = FORTRESS_PALETTE.get(part.kind, FORTRESS_PALETTE["wall"])[0]
        if part.kind.startswith("courtyard"):
            color = FORTRESS_PALETTE.get(part.kind, FORTRESS_PALETTE["courtyard"])[0]
        _draw_geom(img, part.geometry.intersection(clip), color, tx)

    interior = unary_union(courts) if courts else mass
    if interior is not None:
        for _name, poly in layers.get("yard", []):
            if interior.contains(poly.centroid):
                draw_yard_plan(img, poly, clip, tx, _draw_geom)
        for _name, garden in layers["garden"]:
            if interior.contains(garden.centroid):
                _draw_geom(img, garden.intersection(clip), PALETTE["garden"], tx)
        for _name, poly in layers["house"]:
            if interior.contains(poly.centroid):
                draw_ottoman_house_plan(img, poly, clip, tx, _draw_geom)
        for _name, poly in layers.get("civic", []):
            if interior.contains(poly.centroid):
                draw_civic_plan(img, poly, clip, tx, _draw_geom)
        for _name, poly in layers.get("hammam", []):
            if interior.contains(poly.centroid):
                draw_hammam_plan(img, poly, clip, tx, _draw_geom)
        for _name, poly in layers.get("ruin", []):
            if interior.contains(poly.centroid):
                draw_ruin_plan(img, poly, clip, tx, _draw_geom)
        for _name, pt in layers.get("water_gate", []):
            draw_water_gate_plan(img, pt, clip, tx, _draw_geom)

    for name, pt in layers["mosque"]:
        draw_mosque_plan(img, pt, clip, tx, _draw_geom, name)

    blocked = None
    parts = []
    if town is not None:
        parts.append(town)
    if mass is not None:
        parts.append(mass.buffer(6))
    house_union = unary_union([poly for _name, poly in layers["house"]]) if layers["house"] else None
    if house_union is not None:
        parts.append(house_union.buffer(2.0))
    if liman is not None:
        parts.append(liman.buffer(4))
    if parts:
        blocked = unary_union(parts)

    for _name, garden in layers["garden"]:
        for x, y in _scatter(garden.buffer(-3), 9.5, None):
            _draw_tree(img, x, y, tx)
    field = clip
    if town is not None:
        field = clip.difference(town.buffer(8))
    if liman is not None:
        field = field.difference(liman.buffer(6))
    for x, y in _scatter(field, 28.0, blocked):
        if (int(x * 10) + int(y * 7)) % 5 == 0:
            _draw_tree(img, x, y, tx)
    for x, y in fortress_tree_points(data, fortress_parts, [], fort_paths, fort_frame):
        _draw_tree(img, x, y, tx)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PATH, optimize=True)
    META_PATH.write_text(
        json.dumps(
            {
                "crs": UTM,
                "width": width,
                "height": height,
                "px_per_m": PX_PER_M,
                "minx": minx,
                "miny": miny,
                "maxx": maxx,
                "maxy": maxy,
                "north_up": True,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {OUT_PATH} ({width}×{height})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
