#!/usr/bin/env python3
"""Render the digitized 1793 Kauffer sheet as a north-up plan."""

from __future__ import annotations

import json
import sys

from PIL import Image, ImageDraw
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from kauffer_geom import load_kauffer
from kauffer_scan import m_to_crop
from kauffer_style import STREET_EDGE_M, complete_house, union_streets
from ottoman_house import PLAN_RIDGE, house_style
from park_district import tree_plan_style, _ridge_axis
from place_modern_fortress import fortress_block, load_fitted_fortress

ROOT_OUT = __import__("pathlib").Path(__file__).resolve().parent.parent / "output"
OUT_PATH = ROOT_OUT / "akkerman-ottoman-topdown.png"
META_PATH = ROOT_OUT / "akkerman-ottoman-topdown.json"

PALETTE = {
    "field": "#cbb892",
    "garden": "#6aa35a",
    "yard": "#7eae62",
    "street": "#8d7048",
    "street_edge": "#6a5234",
    "courtyard": "#c4b08c",
    "moat": "#3d4a52",
    "wall": "#5c5146",
    "citadel": "#8a4a3a",
    "water": "#4a8fc7",
    "shore": "#c2b48a",
    "tower": "#5a4e42",
    "gate": "#efe6d2",
    "minaret": "#d8cbb0",
    "house_edge": "#6d3a28",
}

FORT_FILL = {
    "moat": PALETTE["moat"],
    "courtyard": PALETTE["courtyard"],
    "courtyard_civil": PALETTE["courtyard"],
    "courtyard_military": "#b7a57e",
    "courtyard_citadel": "#d2c09a",
    "wall": PALETTE["wall"],
    "tower": PALETTE["tower"],
    "citadel": PALETTE["citadel"],
    "minaret": PALETTE["minaret"],
}

FORT_ORDER = {
    "moat": 0,
    "courtyard": 1,
    "courtyard_civil": 1,
    "courtyard_military": 1,
    "courtyard_citadel": 1,
    "wall": 2,
    "citadel": 3,
    "tower": 4,
    "minaret": 5,
}


def _draw_poly(img: Image.Image, poly: Polygon, color: str, tx) -> None:
    if poly is None or poly.is_empty or poly.geom_type != "Polygon":
        return
    exterior = [tx(x, y) for x, y in poly.exterior.coords]
    if len(exterior) < 3:
        return
    if not poly.interiors:
        ImageDraw.Draw(img).polygon(exterior, fill=color)
        return
    xs = [p[0] for p in exterior]
    ys = [p[1] for p in exterior]
    x0 = max(0, int(min(xs)) - 1)
    y0 = max(0, int(min(ys)) - 1)
    x1 = min(img.size[0], int(max(xs)) + 2)
    y1 = min(img.size[1], int(max(ys)) + 2)
    if x1 <= x0 or y1 <= y0:
        return
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon([(x - x0, y - y0) for x, y in exterior], fill=255)
    for hole in poly.interiors:
        draw.polygon([(tx(x, y)[0] - x0, tx(x, y)[1] - y0) for x, y in hole.coords], fill=0)
    img.paste(Image.new("RGB", mask.size, color), (x0, y0), mask)


def _draw_geom(img: Image.Image, geom, color: str, tx) -> None:
    if geom is None or geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        _draw_poly(img, geom, color, tx)
    elif geom.geom_type == "MultiPolygon":
        for part in geom.geoms:
            _draw_poly(img, part, color, tx)


def _draw_tree(img: Image.Image, x: float, y: float, tx) -> None:
    radius, color = tree_plan_style(x, y, None)
    _draw_poly(img, Point(x, y).buffer(radius, resolution=8), color, tx)


def _scatter(poly: Polygon, step: float) -> list[tuple[float, float]]:
    if poly is None or poly.is_empty:
        return []
    minx, miny, maxx, maxy = poly.bounds
    pts: list[tuple[float, float]] = []
    x = minx + step * 0.5
    row = 0
    while x < maxx:
        y = miny + step * 0.5
        while y < maxy:
            pt = Point(x + (1.1 if row % 2 else -0.7), y)
            if poly.contains(pt):
                pts.append((pt.x, pt.y))
            y += step
        x += step
        row += 1
    return pts


def _draw_house(img: Image.Image, poly: Polygon, tx) -> None:
    house = complete_house(poly)
    if house is None:
        return
    style = house_style(house)
    wall = house.buffer(-0.18, join_style=2)
    if wall.geom_type != "Polygon" or wall.is_empty:
        wall = house
    roof = house.buffer(0.22, join_style=2)
    if roof.geom_type != "Polygon" or roof.is_empty:
        roof = house
    _draw_geom(img, wall, style["plan_wall"], tx)
    _draw_geom(img, roof, style["plan_roof"], tx)
    outline = [tx(x, y) for x, y in roof.exterior.coords]
    if len(outline) >= 3:
        ImageDraw.Draw(img).line(outline + [outline[0]], fill=PALETTE["house_edge"], width=1)
    ridge, _half_w = _ridge_axis(house)
    if ridge.is_empty or ridge.length < 1.2:
        return
    x0, y0 = tx(*ridge.coords[0])
    x1, y1 = tx(*ridge.coords[-1])
    ImageDraw.Draw(img).line([(x0, y0), (x1, y1)], fill=PLAN_RIDGE, width=2)


def main() -> int:
    packed = load_kauffer()
    layers = packed["layers"]
    meta = packed["meta"]
    fitted = load_fitted_fortress()
    fort_parts = fitted["parts"]
    width, height = int(meta["width"]), int(meta["height"])

    def tx(x: float, y: float) -> tuple[float, float]:
        return m_to_crop(x, y, meta)

    Image.MAX_IMAGE_PIXELS = None
    img = Image.new("RGB", (width, height), PALETTE["field"])

    for poly in layers.get("garden", []):
        _draw_poly(img, poly, PALETTE["garden"], tx)
    for poly in layers.get("yard", []):
        _draw_poly(img, poly, PALETTE["yard"], tx)

    block = fortress_block(fort_parts)
    water = unary_union(layers.get("water", [])) if layers.get("water") else None
    streets = union_streets(layers.get("street", []), meta, blocked=block, water=water)
    for poly in streets:
        _draw_poly(img, poly.buffer(STREET_EDGE_M, join_style=1), PALETTE["street_edge"], tx)
    for poly in streets:
        _draw_poly(img, poly, PALETTE["street"], tx)

    for poly in layers.get("house", []):
        _draw_house(img, poly, tx)
    for garden in layers.get("garden", []):
        for x, y in _scatter(garden.buffer(-2.0), 11.0):
            _draw_tree(img, x, y, tx)
    water = unary_union(layers.get("water", [])) if layers.get("water") else None
    if water is not None and not water.is_empty:
        shore = water.buffer(7.5, join_style=2).difference(water)
        _draw_geom(img, shore, PALETTE["shore"], tx)
        _draw_geom(img, water, PALETTE["water"], tx)

    for part in sorted(fort_parts, key=lambda p: (FORT_ORDER.get(p.kind, 9), p.geometry.area)):
        geom = part.geometry
        if part.kind == "moat" and water is not None and not water.is_empty:
            geom = geom.difference(water)
        _draw_geom(img, geom, FORT_FILL.get(part.kind, PALETTE["wall"]), tx)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PATH, optimize=True)
    META_PATH.write_text(
        json.dumps(
            {
                "crs": "kauffer-1793-sheet",
                "width": width,
                "height": height,
                "px_per_m": meta["px_per_m"],
                "crop": meta["crop"],
                "north_up": True,
                "epoch": "1770-1793",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {OUT_PATH} ({width}×{height})", file=sys.stderr)
    print(f"Wrote {META_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
