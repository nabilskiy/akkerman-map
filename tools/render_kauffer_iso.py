#!/usr/bin/env python3
"""Render the digitized 1793 Kauffer sheet as an isometric PNG."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from config import ISO_SCALE
from extrude import extrude_polygon
from iso_math import iso_project
from kauffer_geom import load_kauffer
from kauffer_style import complete_house, union_streets
from ottoman_house import draw_ottoman_house
from park_district import draw_tree, iter_polys
from place_modern_fortress import fortress_block, load_fitted_fortress

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "output" / "akkerman-ottoman.png"
META_PATH = ROOT / "output" / "akkerman-ottoman.json"

PALETTE = {
    "field": ("#cbb892", "#b7a47e", "#a08d6a"),
    "garden": ("#6aa35a", "#588a4c", "#487540"),
    "yard": ("#7eae62", "#6a9854", "#587f46"),
    "street": ("#8d7048", "#7a6040", "#685234"),
    "courtyard": ("#c4b08c", "#b09a78", "#9c8768"),
    "moat": ("#3d4a52", "#323c44", "#283138"),
    "wall": ("#5c5146", "#4c433a", "#3d362f"),
    "citadel": ("#8a4a3a", "#743e32", "#5e3228"),
    "water": ("#4a8fc7", "#3a7ab0", "#2f6898"),
    "shore": ("#c2b48a", "#a89870", "#8d7e5c"),
    "tower": ("#5a4e42", "#4a4038", "#3a322c"),
    "gate": ("#d8c7a2", "#c4b08c", "#b09a78"),
    "minaret": ("#d8cbb0", "#c4b79a", "#b0a386"),
}

FORT_FILL = {
    "moat": PALETTE["moat"],
    "courtyard": PALETTE["courtyard"],
    "courtyard_civil": PALETTE["courtyard"],
    "courtyard_military": ("#b7a57e", "#a3926c", "#8f7e5c"),
    "courtyard_citadel": ("#d2c09a", "#beac86", "#aa9874"),
    "wall": PALETTE["wall"],
    "tower": PALETTE["tower"],
    "citadel": PALETTE["citadel"],
    "minaret": PALETTE["minaret"],
}


def _project_ring(coords, ox: float, oy: float, z: float, shift) -> list[tuple[float, float]]:
    return [shift(iso_project(x, y, z, ox, oy)) for x, y in coords]


def _draw_flat(img: Image.Image, geom, color: str, ox: float, oy: float, z: float, shift) -> None:
    if geom is None or geom.is_empty:
        return
    draw = ImageDraw.Draw(img)
    for poly in iter_polys(geom):
        exterior = _project_ring(poly.exterior.coords, ox, oy, z, shift)
        if len(exterior) < 3:
            continue
        if not poly.interiors:
            draw.polygon(exterior, fill=color)
            continue
        xs = [p[0] for p in exterior]
        ys = [p[1] for p in exterior]
        x0 = max(0, int(min(xs)) - 1)
        y0 = max(0, int(min(ys)) - 1)
        x1 = min(img.size[0], int(max(xs)) + 2)
        y1 = min(img.size[1], int(max(ys)) + 2)
        if x1 <= x0 or y1 <= y0:
            continue
        mask = Image.new("L", (x1 - x0, y1 - y0), 0)
        mask_draw = ImageDraw.Draw(mask)
        mask_draw.polygon([(x - x0, y - y0) for x, y in exterior], fill=255)
        for hole in poly.interiors:
            hole_pts = _project_ring(hole.coords, ox, oy, z, shift)
            mask_draw.polygon([(x - x0, y - y0) for x, y in hole_pts], fill=0)
        img.paste(Image.new("RGB", mask.size, color), (x0, y0), mask)


def _house_faces(poly: Polygon, ox: float, oy: float):
    house = complete_house(poly)
    if house is None:
        return []
    return draw_ottoman_house(house, ox, oy, 0.18)


def _sheet_box(meta: dict):
    width_m = float(meta["width"]) / float(meta["px_per_m"])
    height_m = float(meta["height"]) / float(meta["px_per_m"])
    return box(0.0, 0.0, width_m, height_m)


def main() -> int:
    packed = load_kauffer()
    layers = packed["layers"]
    meta = packed["meta"]
    fitted = load_fitted_fortress()
    fort_parts = fitted["parts"]
    sheet = _sheet_box(meta)
    minx, miny, maxx, maxy = sheet.bounds
    ox = (minx + maxx) * 0.5
    oy = (miny + maxy) * 0.5

    corners = [
        iso_project(x, y, z, ox, oy)
        for x, y in ((minx, miny), (minx, maxy), (maxx, miny), (maxx, maxy))
        for z in (0.0, 18.0)
    ]
    min_sx = min(p[0] for p in corners)
    max_sx = max(p[0] for p in corners)
    min_sy = min(p[1] for p in corners)
    max_sy = max(p[1] for p in corners)
    margin = 48
    width = int(max_sx - min_sx + margin * 2)
    height = int(max_sy - min_sy + margin * 2)

    def shift(pt: tuple[float, float]) -> tuple[float, float]:
        return (pt[0] - min_sx + margin, pt[1] - min_sy + margin)

    Image.MAX_IMAGE_PIXELS = None
    img = Image.new("RGB", (width, height), PALETTE["field"][0])
    water = unary_union(layers.get("water", [])) if layers.get("water") else None
    land = sheet
    if water is not None and not water.is_empty:
        land = sheet.difference(water.buffer(0.6))
        shore = water.buffer(8.0, join_style=2).difference(water).intersection(sheet)
    else:
        shore = None
    _draw_flat(img, land, PALETTE["field"][0], ox, oy, 0.0, shift)
    for poly in layers.get("garden", []):
        _draw_flat(img, poly, PALETTE["garden"][0], ox, oy, 0.0, shift)
    for poly in layers.get("yard", []):
        _draw_flat(img, poly, PALETTE["yard"][0], ox, oy, 0.0, shift)
    if shore is not None:
        _draw_flat(img, shore, PALETTE["shore"][0], ox, oy, 0.0, shift)
    if water is not None:
        _draw_flat(img, water, PALETTE["water"][0], ox, oy, 0.0, shift)

    block = fortress_block(fort_parts)
    streets = union_streets(layers.get("street", []), meta, blocked=block, water=water)
    painted: list[tuple[float, str, tuple]] = []
    for poly in streets:
        painted.extend(extrude_polygon(poly, 0.22, ox, oy, PALETTE["street"], 0.02))

    for part in fort_parts:
        if part.kind != "moat":
            continue
        geom = part.geometry
        if water is not None and not water.is_empty:
            geom = geom.difference(water)
        _draw_flat(img, geom, PALETTE["moat"][0], ox, oy, -0.15, shift)

    for part in fort_parts:
        if not part.kind.startswith("courtyard"):
            continue
        _draw_flat(img, part.geometry, FORT_FILL.get(part.kind, PALETTE["courtyard"])[0], ox, oy, 0.04, shift)

    for poly in layers.get("house", []):
        painted.extend(_house_faces(poly, ox, oy))
    for part in fort_parts:
        if part.kind in ("moat",) or part.kind.startswith("courtyard"):
            continue
        colors = FORT_FILL.get(part.kind, PALETTE["wall"])
        base = 0.12 if part.kind == "citadel" else 0.1
        for poly in iter_polys(part.geometry):
            painted.extend(extrude_polygon(poly, part.height, ox, oy, colors, base))
    fort_block = block
    for garden in layers.get("garden", []):
        for x, y in _scatter(garden.buffer(-2.0), 12.0):
            if fort_block is not None and fort_block.contains(Point(x, y)):
                continue
            painted.extend(draw_tree(x, y, 0.1, ox, oy))

    painted.sort(key=lambda t: t[0])
    draw = ImageDraw.Draw(img)
    for _sk, col, pts in painted:
        draw.polygon([shift(p) for p in pts], fill=col)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PATH, optimize=True)
    META_PATH.write_text(
        json.dumps(
            {
                "crs": "kauffer-1793-sheet",
                "width": width,
                "height": height,
                "ox": ox,
                "oy": oy,
                "min_sx": min_sx,
                "min_sy": min_sy,
                "margin": margin,
                "iso_scale": ISO_SCALE,
                "epoch": "1770-1793",
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"Wrote {OUT_PATH} ({width}×{height})", file=sys.stderr)
    print(f"Wrote {META_PATH}", file=sys.stderr)
    return 0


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


if __name__ == "__main__":
    raise SystemExit(main())
