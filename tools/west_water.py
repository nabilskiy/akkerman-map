"""Western outskirts lakes, canals, reedbeds and marsh texture."""

from __future__ import annotations

import math
from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely.validation import make_valid

from config import UTM_EPSG
from extrude import extrude_polygon
from park_district import _assemble_outers, _line_from_geom, _way_poly, iter_polys

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

MARSH = ("#6d7d4e", "#5b6a42", "#4b5836")
REED = ("#8a8a48", "#74763c", "#5e6232")
REED_LIGHT = ("#9a9654", "#848248", "#6c6c3a")
POND_SHORE = ("#c2b48a", "#a89870", "#8d7e5c")

LINE_WATER = {
    "canal": 9.0,
    "river": 8.0,
    "stream": 4.5,
    "drain": 3.6,
    "ditch": 3.2,
}


def _ways(data: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {
        el["id"]: el
        for el in data.get("elements") or []
        if el.get("type") == "way" and el.get("geometry")
    }


def _relation_poly(el: dict[str, Any], ways: dict[int, dict[str, Any]]) -> list[Polygon]:
    outers = _assemble_outers(el.get("members") or [], ways)
    if not outers:
        return []
    geom = unary_union(outers)
    holes = []
    for mem in el.get("members") or []:
        if mem.get("role") != "inner":
            continue
        hole = _way_poly(mem.get("geometry") or [])
        if hole is None:
            way = ways.get(mem.get("ref"))
            hole = _way_poly((way or {}).get("geometry") or [])
        if hole is not None:
            holes.append(hole)
    if holes:
        geom = geom.difference(unary_union(holes))
    if not geom.is_valid:
        geom = make_valid(geom)
    return [poly for poly in iter_polys(geom) if poly.area > 20]


def wetland_polygons(data: dict[str, Any], frame: Polygon | None = None) -> list[Polygon]:
    ways = _ways(data)
    found: list[Polygon] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("natural") != "wetland":
            continue
        polys: list[Polygon] = []
        if el.get("type") == "way":
            poly = _way_poly(el.get("geometry") or [])
            if poly is not None:
                polys.append(poly)
        elif el.get("type") == "relation":
            polys.extend(_relation_poly(el, ways))
        for poly in polys:
            geom = poly if frame is None else poly.intersection(frame)
            if not geom.is_valid:
                geom = make_valid(geom)
            found.extend(part for part in iter_polys(geom) if part.area > 20)
    if not found:
        return []
    merged = unary_union(found)
    if not merged.is_valid:
        merged = make_valid(merged)
    return [part for part in iter_polys(merged) if part.area > 20]


def linear_water_polygons(data: dict[str, Any], frame: Polygon | None = None) -> list[tuple[Polygon, dict]]:
    found: list[tuple[Polygon, dict]] = []
    for el in data.get("elements") or []:
        if el.get("type") != "way":
            continue
        tags = el.get("tags") or {}
        kind = tags.get("waterway")
        width = LINE_WATER.get(kind or "")
        if width is None:
            continue
        if tags.get("area") == "yes":
            continue
        line = _line_from_geom(el.get("geometry") or [])
        if line is None or line.length < 4:
            continue
        poly = line.buffer(width / 2, cap_style=2, join_style=2)
        geom = poly if frame is None else poly.intersection(frame)
        for part in iter_polys(geom):
            if part.area > 8:
                found.append((part, tags))
    return found


def clip_wetlands(wetlands: list[Polygon], water) -> list[Polygon]:
    if not wetlands:
        return []
    blocked = None
    if water is not None and not water.is_empty:
        blocked = water.buffer(1.4)
    clipped: list[Polygon] = []
    for poly in wetlands:
        geom = poly if blocked is None else poly.difference(blocked)
        if not geom.is_valid:
            geom = make_valid(geom)
        clipped.extend(part for part in iter_polys(geom) if part.area > 16)
    return clipped


def pond_shores(water_polys: list[Polygon], liman=None) -> list[Polygon]:
    shores: list[Polygon] = []
    for poly in water_polys:
        if poly.area < 80 or poly.area > 80000:
            continue
        if liman is not None and not liman.is_empty and poly.intersects(liman.buffer(8)):
            continue
        band = poly.buffer(3.2, join_style=2).difference(poly.buffer(0.4))
        shores.extend(part for part in iter_polys(band) if part.area > 4)
    return shores


def _hash(x: float, y: float, salt: int) -> float:
    n = math.sin(x * 12.9898 + y * 78.233 + salt * 37.719) * 43758.5453
    return n - math.floor(n)


def reed_points(
    wetlands: list[Polygon],
    water_polys: list[Polygon],
    limit: int = 2800,
) -> list[tuple[float, float]]:
    hosts = list(wetlands)
    for poly in water_polys:
        if 60 < poly.area < 90000:
            hosts.append(poly.buffer(7.5).difference(poly.buffer(0.6)))
    if not hosts:
        return []
    merged = unary_union(hosts)
    if merged.is_empty:
        return []
    prepared = prep(merged)
    minx, miny, maxx, maxy = merged.bounds
    points: list[tuple[float, float]] = []
    step = 11.0
    x = math.floor(minx / step) * step
    while x < maxx and len(points) < limit:
        y = math.floor(miny / step) * step
        while y < maxy and len(points) < limit:
            jx = x + (_hash(x, y, 3) - 0.5) * 8.5
            jy = y + (_hash(x, y, 5) - 0.5) * 8.5
            if _hash(jx, jy, 9) < 0.42 and prepared.contains(Point(jx, jy)):
                points.append((jx, jy))
            y += step
        x += step
    return points


def draw_wetlands(
    wetlands: list[Polygon],
    ox: float,
    oy: float,
    tessellate,
) -> list[tuple[float, str, tuple]]:
    painted: list[tuple[float, str, tuple]] = []
    for poly in wetlands:
        for tile in tessellate(poly, 8.0):
            painted.extend(extrude_polygon(tile, 0.12, ox, oy, MARSH, 0.0))
    return painted


def draw_pond_shores(
    shores: list[Polygon],
    ox: float,
    oy: float,
    tessellate,
) -> list[tuple[float, str, tuple]]:
    painted: list[tuple[float, str, tuple]] = []
    for poly in shores:
        for tile in tessellate(poly, 5.0):
            painted.extend(extrude_polygon(tile, 0.1, ox, oy, POND_SHORE, 0.0))
    return painted


def draw_reed(x: float, y: float, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    scale = 0.75 + _hash(x, y, 11) * 0.55
    lean_x = (_hash(x, y, 13) - 0.5) * 0.5
    lean_y = (_hash(x, y, 17) - 0.5) * 0.5
    stem = Point(x, y).buffer(0.18 * scale, resolution=5)
    crown = Point(x + lean_x, y + lean_y).buffer(0.85 * scale, resolution=6)
    faces = extrude_polygon(stem, 1.15 * scale, ox, oy, REED, 0.05)
    faces.extend(extrude_polygon(crown, 0.7 * scale, ox, oy, REED_LIGHT, 0.95 * scale))
    return faces
