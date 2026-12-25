"""Woodland polygons and dense tree cover."""

from __future__ import annotations

from typing import Any

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely.validation import make_valid

from park_district import _assemble_outers, _way_poly, iter_polys
from site_detail import WOOD

# Two wooded blocks south of the railway: station side and the ATB side.
WEST_WOOD = (293700.0, 5117400.0, 294850.0, 5118050.0)
EAST_WOOD = (294800.0, 5117700.0, 295600.0, 5118200.0)


def _is_wood(tags: dict[str, Any]) -> bool:
    return tags.get("natural") in {"wood", "scrub"} or tags.get("landuse") == "forest"


def wood_polygons(data: dict[str, Any]) -> list[Polygon]:
    ways = {
        el["id"]: el
        for el in data.get("elements") or []
        if el.get("type") == "way" and el.get("geometry")
    }
    found: list[Polygon] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if not _is_wood(tags):
            continue
        polys: list[Polygon] = []
        if el.get("type") == "way":
            poly = _way_poly(el.get("geometry") or [])
            if poly is not None:
                polys.append(poly)
        elif el.get("type") == "relation":
            outers = _assemble_outers(el.get("members") or [], ways)
            if not outers:
                continue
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
            polys.extend(iter_polys(geom))
        for poly in polys:
            if poly.area >= 80:
                found.append(poly)
    return found + _rail_wood_fill(found)


def _in_box(poly: Polygon, bounds: tuple[float, float, float, float]) -> bool:
    x, y = poly.centroid.x, poly.centroid.y
    return bounds[0] < x < bounds[2] and bounds[1] < y < bounds[3]


def _rail_wood_fill(woods: list[Polygon]) -> list[Polygon]:
    extra: list[Polygon] = []
    west = [poly for poly in woods if _in_box(poly, WEST_WOOD)]
    east = [poly for poly in woods if _in_box(poly, EAST_WOOD)]
    if west:
        extra.extend(part for part in iter_polys(unary_union(west).convex_hull) if part.area >= 80)
    if east:
        extra.extend(part for part in iter_polys(unary_union(east).buffer(45, join_style=1)) if part.area >= 80)
    return extra


def clip_woods(
    woods: list[Polygon],
    buildings: list[Polygon],
    roads: list[tuple[LineString, dict[str, str]]],
    road_width,
    water=None,
) -> list[Polygon]:
    blocks = []
    if buildings:
        blocks.append(unary_union(buildings).buffer(0.8))
    if roads:
        blocks.append(
            unary_union(
                [line.buffer(road_width(tags) / 2 + 0.4, cap_style=2, join_style=2) for line, tags in roads]
            )
        )
    if water is not None and not water.is_empty:
        blocks.append(water.buffer(1.2))
    blocked = unary_union(blocks) if blocks else None
    clipped: list[Polygon] = []
    for poly in woods:
        geom = poly if blocked is None else poly.difference(blocked)
        if not geom.is_valid:
            geom = make_valid(geom)
        clipped.extend(part for part in iter_polys(geom) if part.area > 12)
    return clipped


def _hash01(ix: int, iy: int, salt: int = 0) -> float:
    n = (ix * 374761393 + iy * 668265263 + salt * 1442695041) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFFFF) / 4294967296.0


def wood_tree_points(
    woods: list[Polygon],
    buildings: list[Polygon],
    roads: list[tuple[LineString, dict[str, str]]],
    rails: list[LineString],
    road_width,
) -> list[tuple[float, float]]:
    if not woods:
        return []
    cover = unary_union(woods)
    ready = prep(cover.buffer(-1.4) if not cover.buffer(-1.4).is_empty else cover)
    blocked = prep(unary_union(buildings).buffer(2.4)) if buildings else None
    rail_block = prep(unary_union([line.buffer(3.0) for line in rails])) if rails else None
    road_block = None
    if roads:
        road_block = prep(
            unary_union(
                [line.buffer(road_width(tags) / 2 + 1.1, cap_style=2, join_style=2) for line, tags in roads]
            )
        )
    points: list[tuple[float, float]] = []
    cell = 8.0
    buckets: dict[tuple[int, int], list[tuple[float, float]]] = {}

    def remember(x: float, y: float) -> None:
        buckets.setdefault((int(x // cell), int(y // cell)), []).append((x, y))

    def far_enough(x: float, y: float, gap: float) -> bool:
        bx, by = int(x // cell), int(y // cell)
        reach = int(gap // cell) + 1
        for ix in range(bx - reach, bx + reach + 1):
            for iy in range(by - reach, by + reach + 1):
                for px, py in buckets.get((ix, iy), ()):
                    if (x - px) ** 2 + (y - py) ** 2 < gap * gap:
                        return False
        return True

    def allowed(x: float, y: float) -> bool:
        pt = Point(x, y)
        if not ready.contains(pt):
            return False
        if blocked is not None and blocked.contains(pt):
            return False
        if road_block is not None and road_block.contains(pt):
            return False
        if rail_block is not None and rail_block.contains(pt):
            return False
        return True

    minx, miny, maxx, maxy = cover.bounds
    step = 3.7
    row = 0
    y = miny + 1.6
    while y < maxy - 1.2:
        x = minx + 1.6
        col = 0
        while x < maxx - 1.2:
            ix, iy = int(x * 10), int(y * 10)
            if _hash01(ix, iy, 1) > 0.18:
                jx = x + (_hash01(ix, iy, 2) - 0.5) * 4.6
                jy = y + (_hash01(ix, iy, 3) - 0.5) * 4.6
                gap = 2.7 + _hash01(ix, iy, 4) * 2.4
                if allowed(jx, jy) and far_enough(jx, jy, gap):
                    points.append((jx, jy))
                    remember(jx, jy)
                    if _hash01(ix, iy, 5) > 0.72:
                        cx = jx + (_hash01(ix, iy, 6) - 0.5) * 3.4
                        cy = jy + (_hash01(ix, iy, 7) - 0.5) * 3.4
                        if allowed(cx, cy) and far_enough(cx, cy, 2.4):
                            points.append((cx, cy))
                            remember(cx, cy)
            x += step
            col += 1
        y += step * (0.86 + (row % 3) * 0.05)
        row += 1
    return points


WOOD_FILL = WOOD
