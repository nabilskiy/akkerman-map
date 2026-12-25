#!/usr/bin/env python3
"""Render the 1770-1793 Akkerman reconstruction as an isometric PNG."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from pyproj import Transformer
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from cemetery_detail import draw_cemetery
from config import BBOX_EAST, BBOX_NORTH, BBOX_SOUTH, BBOX_WEST, UTM_EPSG
from extrude import extrude_polygon
from fortress_detail import (
    PATH_FILL as FORT_PATH_FILL,
    draw_battlements,
    draw_citadel,
    draw_minaret,
    draw_moat,
    draw_tower,
    fortress_courtyards,
    fortress_paths,
    fortress_streets_frame_utm,
    fortress_tree_points,
)
from fortress_geom import FORTRESS_PALETTE, build_fortress_parts
from liman_geom import clip_geom, iter_polygons, liman_polygon, shore_band
from ottoman_geom import load_ottoman
from ottoman_house import draw_ottoman_house
from ottoman_landmarks import (
    YARD,
    draw_church,
    draw_civic,
    draw_hammam,
    draw_market,
    draw_mosque,
    draw_pier,
    draw_ruin,
    draw_water_gate,
    draw_well,
)
from ottoman_rampart import gate_post_points, wall_polygon
from iso_math import iso_project
from park_district import Elevation, draw_tree, iter_polys, tessellate
from render_iso import load_osm

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
MODERN_META = ROOT / "output" / "akkerman-modern.json"
OUT_PATH = ROOT / "output" / "akkerman-ottoman.png"
META_PATH = ROOT / "output" / "akkerman-ottoman.json"
FORT_ELEV_PATH = ROOT / "output" / "fortress_elevation.json"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

PALETTE = {
    "field": ("#6f9a58", "#5d864c", "#4e7340"),
    "town": ("#cbb892", "#b7a47e", "#a08d6a"),
    "block": ("#d8c7a2", "#c4b08c", "#b09a78"),
    "street": ("#b9a27c", "#a89070", "#967e62"),
    "house": ("#b08968", "#967256", "#7d5e46"),
    "garden": ("#6aa35a", "#588a4c", "#487540"),
    "wall": ("#6a5e50", "#574c42", "#463d36"),
    "water": ("#4a8fc7", "#3a7ab0", "#2f6898"),
    "shore": ("#c2b48a", "#a89870", "#8d7e5c"),
    "mosque": ("#d8c7a2", "#c4b08c", "#b09a78"),
    "dome": ("#d4b15a", "#b89648", "#9a7c3a"),
    "minaret": ("#cfc3ae", "#b7ab96", "#9c917e"),
}


def _paint_poly(painted, poly: Polygon, height: float, colors, ox: float, oy: float, z: float = 0.0, step: float = 6.0) -> None:
    if poly is None or poly.is_empty:
        return
    for tile in tessellate(poly, step):
        painted.extend(extrude_polygon(tile, height, ox, oy, colors, z))


def _project_ring(coords, ox: float, oy: float, z: float, shift) -> list[tuple[float, float]]:
    return [shift(iso_project(x, y, z, ox, oy)) for x, y in coords]


def _draw_flat(img: Image.Image, geom, color: str, ox: float, oy: float, z: float, shift) -> None:
    """Draw the source polygon itself, without cutting it into square tiles."""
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
        patch = Image.new("RGB", mask.size, color)
        img.paste(patch, (x0, y0), mask)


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
    if not OSM_PATH.exists() or not MODERN_META.exists():
        print("Missing OSM data or modern isometric meta", file=sys.stderr)
        return 1

    data = load_osm(OSM_PATH)
    ottoman = load_ottoman()
    layers = ottoman["layers"]
    town = ottoman["town"]
    modern = json.loads(MODERN_META.read_text(encoding="utf-8"))
    fortress_parts = [part for part in build_fortress_parts(data) if part.kind != "shore"]

    ox, oy = modern["ox"], modern["oy"]
    x0, y0 = _to_utm.transform(BBOX_WEST, BBOX_SOUTH)
    x1, y1 = _to_utm.transform(BBOX_EAST, BBOX_NORTH)
    frame = box(min(x0, x1) - 40, min(y0, y1) - 40, max(x0, x1) + 40, max(y0, y1) + 40)
    liman = clip_geom(liman_polygon(data), frame)
    shore = clip_geom(shore_band(liman_polygon(data)), frame)

    width, height = modern["width"], modern["height"]
    min_sx, min_sy, margin = modern["min_sx"], modern["min_sy"], modern["margin"]

    def shift(pt: tuple[float, float]) -> tuple[float, float]:
        return (pt[0] - min_sx + margin, pt[1] - min_sy + margin)

    Image.MAX_IMAGE_PIXELS = None
    img = Image.new("RGB", (width, height), PALETTE["field"][0])
    land = frame
    if liman is not None and not liman.is_empty:
        land = frame.difference(liman.buffer(2.0))
    _draw_flat(img, land, PALETTE["field"][0], ox, oy, 0.0, shift)
    if town is not None:
        _draw_flat(img, town.intersection(frame), PALETTE["town"][0], ox, oy, 0.0, shift)
    for _name, poly in layers["block"]:
        _draw_flat(img, poly.intersection(frame), PALETTE["block"][0], ox, oy, 0.0, shift)
    for _name, poly in layers["garden"]:
        _draw_flat(img, poly.intersection(frame), PALETTE["garden"][0], ox, oy, 0.0, shift)
    for _name, poly in layers["street"]:
        street = poly.buffer(1.15, join_style=2).intersection(frame)
        _draw_flat(img, street, PALETTE["street"][0], ox, oy, 0.0, shift)
    for _name, poly in layers.get("yard", []):
        _draw_flat(img, poly.intersection(frame), YARD, ox, oy, 0.0, shift)
    for _name, poly in layers.get("glacis", []):
        _draw_flat(img, poly.intersection(frame), "#b7a57a", ox, oy, 0.0, shift)
    for poly in iter_polygons(shore):
        _draw_flat(img, poly, PALETTE["shore"][0], ox, oy, 0.0, shift)
    for poly in iter_polygons(liman):
        _draw_flat(img, poly, PALETTE["water"][0], ox, oy, 0.0, shift)

    painted: list[tuple[float, str, tuple]] = []
    for _name, geom in layers["cemetery"]:
        if liman is not None and not liman.is_empty:
            geom = geom.difference(liman.buffer(1.0))
        for part in iter_polygons(geom):
            if part.area < 8:
                continue
            painted.extend(draw_cemetery({"elements": []}, part, [], ox, oy, lambda _x, _y: 0.0))
    for _name, poly in layers["house"]:
        painted.extend(draw_ottoman_house(poly, ox, oy, 0.18))
    for _name, poly in layers.get("market", []):
        painted.extend(draw_market(poly, ox, oy))
    for _name, poly in layers.get("civic", []):
        painted.extend(draw_civic(poly, ox, oy))
    for _name, poly in layers.get("hammam", []):
        painted.extend(draw_hammam(poly, ox, oy))
    for _name, poly in layers.get("church", []):
        painted.extend(draw_church(poly, ox, oy))
    for _name, poly in layers.get("ruin", []):
        painted.extend(draw_ruin(poly, ox, oy))
    for _name, poly in layers.get("pier", []):
        painted.extend(draw_pier(poly, ox, oy))
    for _name, pt in layers.get("well", []):
        painted.extend(draw_well(pt, ox, oy))
    for _name, pt in layers.get("water_gate", []):
        painted.extend(draw_water_gate(pt, ox, oy))
    for _name, geom in layers["outer_wall"]:
        wall = wall_polygon(geom) if geom.geom_type == "LineString" else geom.buffer(1.7, join_style=2)
        painted.extend(extrude_polygon(wall, 3.6, ox, oy, PALETTE["wall"], 0.1))
    wall_lines = [geom for _name, geom in layers["outer_wall"] if geom.geom_type == "LineString"]
    for _name, pt in layers["gate"]:
        for post_pt in gate_post_points(pt, wall_lines):
            painted.extend(extrude_polygon(post_pt.buffer(2.3, resolution=8), 4.6, ox, oy, PALETTE["wall"], 0.1))

    fort_frame = fortress_streets_frame_utm()
    fort_elev = Elevation(FORT_ELEV_PATH) if FORT_ELEV_PATH.exists() else Elevation()
    courts = fortress_courtyards(fortress_parts)
    fort_paths = fortress_paths(data, courts, fort_frame)

    def _kind_order(kind: str) -> int:
        if kind.startswith("courtyard"):
            return 0
        return {"moat": 0, "shore": 0, "wall": 1, "citadel": 2, "tower": 3, "minaret": 4}.get(kind, 9)

    for part in sorted(fortress_parts, key=lambda p: (_kind_order(p.kind), p.geometry.area)):
        colors = FORTRESS_PALETTE.get(part.kind)
        if colors is None and part.kind.startswith("courtyard"):
            colors = FORTRESS_PALETTE["courtyard"]
        if colors is None:
            colors = FORTRESS_PALETTE["wall"]
        z = fort_elev.ground_z(part.geometry.centroid.x, part.geometry.centroid.y, fort_frame)
        if part.kind.startswith("courtyard"):
            for tile in tessellate(part.geometry, 5.0):
                tz = fort_elev.ground_z(tile.centroid.x, tile.centroid.y, fort_frame)
                painted.extend(extrude_polygon(tile, part.height, ox, oy, colors, tz))
            continue
        if part.kind == "moat":
            for tile in tessellate(part.geometry, 5.0):
                tz = fort_elev.ground_z(tile.centroid.x, tile.centroid.y, fort_frame)
                painted.extend(extrude_polygon(tile, 0.35, ox, oy, FORTRESS_PALETTE["moat"], tz - 1.15))
            painted.extend(draw_moat(part, z, ox, oy))
            continue
        if part.kind == "tower":
            painted.extend(draw_tower(part, z, ox, oy))
            continue
        if part.kind == "minaret":
            painted.extend(draw_minaret(part, z, ox, oy))
            continue
        if part.kind == "citadel":
            painted.extend(draw_citadel(part, z, ox, oy))
            continue
        for tile in tessellate(part.geometry, 8.0):
            tz = fort_elev.ground_z(tile.centroid.x, tile.centroid.y, fort_frame)
            painted.extend(extrude_polygon(tile, part.height, ox, oy, colors, tz))
        painted.extend(
            draw_battlements(
                part.geometry,
                part.height,
                ox,
                oy,
                lambda x, y: fort_elev.ground_z(x, y, fort_frame),
            )
        )
    for path in fort_paths:
        buf = path.buffer(1.45, cap_style=2, join_style=2)
        if buf.is_empty:
            continue
        for tile in tessellate(buf, 4.0):
            pz = fort_elev.ground_z(tile.centroid.x, tile.centroid.y, fort_frame)
            painted.extend(extrude_polygon(tile, 0.08, ox, oy, FORT_PATH_FILL, pz + 0.5))

    for name, pt in layers["mosque"]:
        painted.extend(draw_mosque(pt, ox, oy, name))

    house_union = unary_union([poly for _name, poly in layers["house"]]) if layers["house"] else None
    blocked_parts = []
    if town is not None:
        blocked_parts.append(town)
    if house_union is not None:
        blocked_parts.append(house_union.buffer(2.0))
    if liman is not None:
        blocked_parts.append(liman.buffer(4))
    blocked = unary_union(blocked_parts) if blocked_parts else None

    for _name, garden in layers["garden"]:
        for x, y in _scatter(garden.buffer(-3), 9.5, None):
            painted.extend(draw_tree(x, y, 0.1, ox, oy))
    field = frame
    if town is not None:
        field = frame.difference(town.buffer(8))
    if liman is not None:
        field = field.difference(liman.buffer(6))
    for x, y in _scatter(field, 28.0, blocked):
        if (int(x * 10) + int(y * 7)) % 5 == 0:
            painted.extend(draw_tree(x, y, 0.0, ox, oy))
    for x, y in fortress_tree_points(data, fortress_parts, [], fort_paths, fort_frame):
        painted.extend(draw_tree(x, y, fort_elev.ground_z(x, y, fort_frame), ox, oy))

    painted.sort(key=lambda t: t[0])
    draw = ImageDraw.Draw(img)

    def shift_pts(pts: tuple) -> list[tuple[float, float]]:
        return [shift(p) for p in pts]

    for _sk, col, pts in painted:
        draw.polygon(shift_pts(pts), fill=col)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PATH, optimize=True)
    meta = dict(modern)
    meta["epoch"] = "1770-1793"
    META_PATH.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({width}×{height})", file=sys.stderr)
    print(f"Wrote {META_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
