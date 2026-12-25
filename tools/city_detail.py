"""Citywide parks, railway, markets, port piers, barracks and street trees."""

from __future__ import annotations

import math
from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely.validation import make_valid

from config import (
    BBOX_EAST,
    BBOX_NORTH,
    BBOX_SOUTH,
    BBOX_WEST,
    UTM_EPSG,
)
from extrude import extrude_polygon
from park_district import _way_poly, iter_polys

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

BALLAST = ("#8a8174", "#736b60", "#5e574e")
RAIL = ("#4a453e", "#3a3630", "#2c2924")
PLATFORM = ("#cfc3ae", "#b3a890", "#968c78")
PIER = ("#b7a48a", "#9a8870", "#7e6e5a")
MARKET = ("#cbb892", "#b09a78", "#968266")
STALL = ("#d8c7a2", "#c4b08c", "#b09a78")
RUIN_WALL = ("#b7aa98", "#9a8d7c", "#7e7366")
RUIN_TOWER = ("#c4b8aa", "#a39688", "#877c70")

RAIL_GAUGE_M = 1.52
RAIL_WIDTH_M = 0.28


def city_frame_utm() -> Polygon:
    x0, y0 = _to_utm.transform(BBOX_WEST, BBOX_SOUTH)
    x1, y1 = _to_utm.transform(BBOX_EAST, BBOX_NORTH)
    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def _line_from_geom(geom: list[dict[str, float]]) -> LineString | None:
    if len(geom) < 2:
        return None
    coords = [_to_utm.transform(pt["lon"], pt["lat"]) for pt in geom]
    line = LineString(coords)
    return None if line.is_empty else line


def railway_lines(data: dict[str, Any], clip: Polygon) -> list[LineString]:
    lines: list[LineString] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("railway") != "rail":
            continue
        line = _line_from_geom(el.get("geometry") or [])
        if line is None or not line.intersects(clip):
            continue
        clipped = line.intersection(clip)
        if clipped.geom_type == "LineString" and clipped.length > 2:
            lines.append(clipped)
        elif clipped.geom_type == "MultiLineString":
            lines.extend(part for part in clipped.geoms if part.length > 2)
    return lines


def rail_polygons(line: LineString) -> list[Polygon]:
    rails: list[Polygon] = []
    for side in ("left", "right"):
        offset = line.parallel_offset(RAIL_GAUGE_M / 2, side, join_style=2)
        if offset.is_empty:
            continue
        parts = list(offset.geoms) if offset.geom_type == "MultiLineString" else [offset]
        for part in parts:
            if part.is_empty or part.geom_type != "LineString":
                continue
            buf = part.buffer(RAIL_WIDTH_M / 2, cap_style=2, join_style=2)
            rails.extend(p for p in iter_polys(buf) if p.area > 0.2)
    return rails


def platform_polygons(data: dict[str, Any], clip: Polygon) -> list[Polygon]:
    found: list[Polygon] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way":
            continue
        if tags.get("railway") != "platform" and tags.get("public_transport") != "platform":
            continue
        poly = _way_poly(el.get("geometry") or [])
        if poly is None:
            line = _line_from_geom(el.get("geometry") or [])
            if line is None:
                continue
            poly = line.buffer(2.2, cap_style=2, join_style=2)
        clipped = poly.intersection(clip)
        found.extend(p for p in iter_polys(clipped) if p.area > 4)
    return found


def pier_polygons(data: dict[str, Any], clip: Polygon) -> list[Polygon]:
    found: list[Polygon] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("man_made") not in ("pier", "quay", "breakwater"):
            continue
        geom = el.get("geometry") or []
        poly = _way_poly(geom) if len(geom) >= 4 and geom[0] == geom[-1] else None
        if poly is None:
            line = _line_from_geom(geom)
            if line is None:
                continue
            width = 4.2 if tags.get("man_made") == "pier" else 3.4
            poly = line.buffer(width / 2, cap_style=2, join_style=2)
        clipped = poly.intersection(clip.buffer(20))
        found.extend(p for p in iter_polys(clipped) if p.area > 3)
    return found


def market_polygons(data: dict[str, Any], clip: Polygon) -> list[Polygon]:
    found: list[Polygon] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way":
            continue
        name = (tags.get("name") or "").lower()
        is_market = tags.get("amenity") == "marketplace" or (
            tags.get("landuse") == "retail" and ("ринок" in name or "рынок" in name or "базар" in name)
        )
        if not is_market:
            continue
        if tags.get("building"):
            continue
        poly = _way_poly(el.get("geometry") or [])
        if poly is None:
            continue
        clipped = poly.intersection(clip)
        found.extend(p for p in iter_polys(clipped) if p.area > 20)
    return found


def market_stalls(market: Polygon, blocked=None) -> list[Polygon]:
    stalls: list[Polygon] = []
    minx, miny, maxx, maxy = market.bounds
    x = minx + 8
    row = 0
    while x < maxx - 7:
        y = miny + 8
        while y < maxy - 7:
            stall = box(x, y, x + 3.2, y + 2.0)
            if (
                market.contains(stall.centroid)
                and market.contains(stall)
                and (blocked is None or not stall.intersects(blocked))
            ):
                stalls.append(stall)
            y += 13.5
        x += 15.0 if row % 2 == 0 else 16.5
        row += 1
    return stalls


def draw_ruins(poly: Polygon, base_z: float, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    if not poly.is_valid:
        poly = make_valid(poly)
    faces = extrude_polygon(poly, 5.4, ox, oy, RUIN_WALL, base_z)
    # Remaining corner tower on the barracks complex.
    if poly.area > 1800:
        corners = list(poly.minimum_rotated_rectangle.exterior.coords)[:4]
        tx, ty = corners[0]
        tower = Point(tx, ty).buffer(3.1, resolution=8).intersection(poly.buffer(1.2))
        for piece in iter_polys(tower):
            faces.extend(extrude_polygon(piece, 8.6, ox, oy, RUIN_TOWER, base_z))
    return faces


def city_tree_points(
    data: dict[str, Any],
    buildings: list[Polygon],
    roads: list[tuple[LineString, dict[str, str]]],
    parks,
    water,
    rails: list[LineString],
    occupied: list[tuple[float, float]],
    road_width,
) -> list[tuple[float, float]]:
    frame = city_frame_utm()
    blocked = prep(unary_union(buildings).buffer(2.6)) if buildings else None
    park_union = prep(unary_union([geom for _name, geom in parks]).buffer(1.5)) if parks else None
    rail_block = prep(unary_union([line.buffer(3.2) for line in rails])) if rails else None
    water_block = prep(water.buffer(4.0)) if water is not None and not water.is_empty else None
    markets = market_polygons(data, frame)
    market_block = prep(unary_union(markets).buffer(1.2)) if markets else None
    from church_stadium import stadium_polygons

    stadiums = stadium_polygons(data)
    stadium_block = prep(unary_union(stadiums).buffer(1.0)) if stadiums else None
    road_block = None
    if roads:
        road_block = prep(
            unary_union(
                [line.buffer(road_width(tags) / 2 + 0.6, cap_style=2, join_style=2) for line, tags in roads]
            )
        )
    points = list(occupied)
    cell = 12.0
    buckets: dict[tuple[int, int], list[tuple[float, float]]] = {}

    def _bucket(x: float, y: float) -> tuple[int, int]:
        return int(x // cell), int(y // cell)

    def _remember(x: float, y: float) -> None:
        buckets.setdefault(_bucket(x, y), []).append((x, y))

    for px, py in points:
        _remember(px, py)

    def free(x: float, y: float, gap: float) -> bool:
        pt = Point(x, y)
        if not frame.contains(pt):
            return False
        if blocked is not None and blocked.contains(pt):
            return False
        if park_union is not None and park_union.contains(pt):
            return False
        if water_block is not None and water_block.contains(pt):
            return False
        if rail_block is not None and rail_block.contains(pt):
            return False
        if road_block is not None and road_block.contains(pt):
            return False
        if market_block is not None and market_block.contains(pt):
            return False
        if stadium_block is not None and stadium_block.contains(pt):
            return False
        bx, by = _bucket(x, y)
        reach = int(gap // cell) + 1
        for ix in range(bx - reach, bx + reach + 1):
            for iy in range(by - reach, by + reach + 1):
                for px, py in buckets.get((ix, iy), ()):
                    if math.hypot(x - px, y - py) <= gap:
                        return False
        return True

    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("natural") not in ("tree", "tree_row"):
            continue
        candidates: list[tuple[float, float]] = []
        if el.get("type") == "node" and "lat" in el:
            candidates.append(_to_utm.transform(el["lon"], el["lat"]))
        elif el.get("geometry"):
            geom = el["geometry"]
            if tags.get("natural") == "tree_row" and len(geom) >= 2:
                line = _line_from_geom(geom)
                if line is not None:
                    dist = 0.0
                    while dist <= line.length:
                        pt = line.interpolate(dist)
                        candidates.append((pt.x, pt.y))
                        dist += 7.5
            else:
                for pt in geom:
                    candidates.append(_to_utm.transform(pt["lon"], pt["lat"]))
        for x, y in candidates:
            if free(x, y, 4.8):
                points.append((x, y))
                _remember(x, y)

    for line, tags in roads:
        hw = tags.get("highway", "residential")
        if hw in ("service",):
            continue
        step = 18.0 if hw in ("primary", "secondary", "tertiary") else 22.0
        offset = road_width(tags) / 2 + 2.6
        dist = 8.0
        side_flip = 1
        while dist < line.length - 6:
            pt = line.interpolate(dist)
            ahead = line.interpolate(min(line.length, dist + 1.2))
            dx, dy = ahead.x - pt.x, ahead.y - pt.y
            length = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / length, dx / length
            for side in (side_flip, -side_flip):
                x = pt.x + nx * offset * side
                y = pt.y + ny * offset * side
                if free(x, y, 9.5):
                    points.append((x, y))
                    _remember(x, y)
            dist += step
            side_flip *= -1
    return points[len(occupied) :]
