"""Ancient Tyras excavation east of Akkerman fortress."""

from __future__ import annotations

import math
from typing import Any

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from extrude import extrude_polygon
from park_district import _assemble_outers, iter_polys, tessellate

TYRA_REL = 5417229

EARTH = ("#c4b08a", "#b09a74", "#978360")
EARTH_DARK = ("#a8906c", "#947c5a", "#7e684a")
LOWER = ("#8fa56a", "#7c915a", "#6a7d4c")
TRENCH = ("#8d7354", "#7a6246", "#67523a")
STONE = ("#d2c6b2", "#b7aa96", "#9a8e7c")
STONE_DARK = ("#b7aa96", "#9d917e", "#847868")
SPOIL = ("#b59a72", "#a08660", "#88704f")

# Local metres from the OSM site centroid: +x east, +y north.
# Layout follows the exposed upper-terrace dig: room blocks, a round
# structure, long walls, and scattered foundations toward the east road.
ROOM_BLOCKS = (
    (-34.0, -18.5, 7.2, 5.4),
    (-25.8, -19.2, 6.6, 5.2),
    (-18.2, -17.8, 6.0, 5.6),
    (-34.4, -11.6, 7.0, 5.0),
    (-26.2, -12.4, 6.4, 4.8),
    (-18.6, -10.8, 5.8, 5.2),
    (-33.6, -5.2, 7.6, 4.6),
    (-24.8, -5.6, 6.8, 4.4),
    (-11.2, -18.4, 5.6, 7.8),
    (-10.6, -9.6, 5.4, 6.0),
    (-3.6, -16.8, 6.2, 5.0),
    (-3.2, -10.4, 5.8, 4.6),
    (6.4, -15.2, 6.8, 5.2),
    (14.6, -16.0, 6.0, 4.8),
    (6.8, -8.6, 6.4, 4.4),
    (14.8, -9.2, 5.6, 4.2),
    (23.6, -20.4, 6.2, 5.0),
    (31.2, -23.2, 5.6, 4.6),
    (24.2, -14.0, 5.4, 4.4),
    (-22.4, -26.2, 6.6, 4.8),
    (-20.6, -27.4, 6.0, 4.6),
    (-12.2, -26.2, 5.8, 4.4),
    (4.8, -28.6, 6.4, 4.8),
    (13.6, -30.2, 5.8, 4.6),
    (22.4, -32.4, 6.0, 4.8),
    (30.8, -34.6, 5.4, 4.4),
    (18.0, -38.8, 6.2, 4.6),
    (27.4, -40.2, 5.6, 4.2),
)

LONG_WALLS = (
    ((-38.0, -22.4), (-14.0, -21.2), (10.0, -20.0), (34.0, -23.6)),
    ((-37.0, -2.4), (-16.0, -1.2), (8.0, -0.6), (30.0, -3.2)),
    ((-32.0, -30.6), (-14.0, -29.8), (4.0, -28.4)),
    ((-6.0, -25.6), (10.0, -26.8), (24.0, -29.2), (38.0, -32.4)),
    ((18.0, -6.4), (32.0, -9.2), (42.0, -15.0)),
    ((2.0, -34.8), (16.0, -37.2), (30.0, -41.0), (42.0, -38.6)),
    ((-36.0, 0.4), (-35.2, -24.0)),
    ((-8.0, -2.0), (-7.2, -30.0)),
    ((20.0, -4.0), (21.2, -28.0)),
    ((8.0, -42.0), (22.0, -44.6), (34.0, -46.0)),
    ((36.0, -28.0), (44.0, -34.0), (48.0, -42.0)),
)

LOWER_WALLS = (
    ((-18.0, 18.0), (-4.0, 22.0), (10.0, 20.0)),
    ((-8.0, 28.0), (6.0, 32.0), (16.0, 28.0)),
    ((-22.0, 12.0), (-20.0, 26.0)),
    ((8.0, 14.0), (10.0, 26.0)),
)

CIRCLE = (8.0, -36.5, 4.0)
TRENCHES = (
    (-38.0, -30.0, -8.0, -1.0),
    (-10.0, -30.0, 18.0, -4.0),
    (16.0, -34.0, 38.0, -10.0),
    (2.0, -42.0, 16.0, -31.0),
    (8.0, -46.0, 36.0, -32.0),
)
SPOIL_HEAPS = (
    (38.0, -18.0, 3.4),
    (42.0, -28.0, 2.8),
    (-6.0, 4.0, 2.6),
    (24.0, 2.0, 2.4),
)


def tyra_site(data: dict[str, Any]) -> Polygon | None:
    ways = {
        el["id"]: el
        for el in data.get("elements") or []
        if el.get("type") == "way" and el.get("geometry")
    }
    for el in data.get("elements") or []:
        if el.get("type") != "relation" or el.get("id") != TYRA_REL:
            continue
        outers = _assemble_outers(el.get("members") or [], ways)
        if not outers:
            return None
        site = unary_union(outers)
        if site.geom_type == "Polygon":
            return site
        parts = [part for part in iter_polys(site) if part.area > 200]
        return max(parts, key=lambda part: part.area) if parts else None
    return None


def _local(site: Polygon, dx: float, dy: float) -> tuple[float, float]:
    return site.centroid.x + dx, site.centroid.y + dy


def _clip(geom, site: Polygon):
    if geom is None or geom.is_empty:
        return geom
    return geom.intersection(site.buffer(-1.2))


def tyra_upper(site: Polygon) -> Polygon:
    return site.difference(tyra_lower(site))


def tyra_lower(site: Polygon) -> Polygon:
    # Lower terrace sits toward the liman, north of the upper dig.
    cx, cy = site.centroid.x, site.centroid.y
    band = Polygon(
        [
            (cx - 80, cy + 8),
            (cx + 80, cy + 18),
            (cx + 80, cy + 90),
            (cx - 80, cy + 90),
        ]
    )
    return site.intersection(band)


def _room_walls(site: Polygon, cx: float, cy: float, w: float, h: float) -> list[Polygon]:
    x, y = _local(site, cx, cy)
    outer = box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    inner = box(x - w / 2 + 0.55, y - h / 2 + 0.55, x + w / 2 - 0.55, y + h / 2 - 0.55)
    ring = outer.difference(inner)
    return [part for part in iter_polys(_clip(ring, site)) if part.area > 0.25]


def _line_walls(site: Polygon, points: tuple[tuple[float, float], ...], width: float) -> list[Polygon]:
    line = LineString([_local(site, dx, dy) for dx, dy in points])
    buf = line.buffer(width / 2, cap_style=2, join_style=2)
    return [part for part in iter_polys(_clip(buf, site)) if part.area > 0.3]


def tyra_foundations(site: Polygon) -> list[tuple[Polygon, float, tuple[str, str, str]]]:
    pieces: list[tuple[Polygon, float, tuple[str, str, str]]] = []
    for cx, cy, w, h in ROOM_BLOCKS:
        for part in _room_walls(site, cx, cy, w, h):
            pieces.append((part, 0.62, STONE))
    for wall in LONG_WALLS:
        for part in _line_walls(site, wall, 0.85):
            pieces.append((part, 0.78, STONE_DARK))
    for wall in LOWER_WALLS:
        for part in _line_walls(site, wall, 0.7):
            pieces.append((part, 0.48, STONE))
    cx, cy, radius = CIRCLE
    x, y = _local(site, cx, cy)
    ring = Point(x, y).buffer(radius, resolution=16).difference(Point(x, y).buffer(radius - 0.7, resolution=16))
    for part in iter_polys(_clip(ring, site)):
        if part.area > 0.3:
            pieces.append((part, 0.7, STONE_DARK))
    return pieces


def tyra_trenches(site: Polygon) -> list[Polygon]:
    trenches: list[Polygon] = []
    for x0, y0, x1, y1 in TRENCHES:
        ax, ay = _local(site, x0, y0)
        bx, by = _local(site, x1, y1)
        trench = box(min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
        for part in iter_polys(_clip(trench, site)):
            if part.area > 8:
                trenches.append(part)
    return trenches


def tyra_spoils(site: Polygon) -> list[Polygon]:
    heaps: list[Polygon] = []
    for dx, dy, radius in SPOIL_HEAPS:
        x, y = _local(site, dx, dy)
        heap = Point(x, y).buffer(radius, resolution=8)
        for part in iter_polys(_clip(heap, site)):
            if part.area > 2:
                heaps.append(part)
    return heaps


def tyra_tree_block(site: Polygon):
    cores = [poly.buffer(1.6) for poly, _h, _c in tyra_foundations(site)]
    cores.extend(trench.buffer(0.8) for trench in tyra_trenches(site))
    if not cores:
        return site.buffer(-8)
    return unary_union(cores)


def tyra_tree_points(site: Polygon) -> list[tuple[float, float]]:
    blocked = tyra_tree_block(site)
    area = site.buffer(-3.5)
    points: list[tuple[float, float]] = []
    minx, miny, maxx, maxy = site.bounds
    # Northern lower terrace and the edges keep the trees seen on the satellite.
    seeds = (
        (-28.0, 36.0),
        (-16.0, 42.0),
        (-4.0, 38.0),
        (8.0, 34.0),
        (-36.0, 22.0),
        (-40.0, 8.0),
        (22.0, 18.0),
        (34.0, 8.0),
        (40.0, -8.0),
        (28.0, -36.0),
        (8.0, -46.0),
        (-18.0, 8.0),
        (14.0, 8.0),
        (-8.0, 48.0),
        (4.0, 44.0),
    )
    for dx, dy in seeds:
        x, y = _local(site, dx, dy)
        pt = Point(x, y)
        if area.contains(pt) and not blocked.contains(pt):
            points.append((x, y))
    # A few extra trees along the northern rim.
    x = minx + 8
    while x < maxx - 6:
        y = maxy - 10
        pt = Point(x, y)
        if area.contains(pt) and not blocked.contains(pt):
            if all(math.hypot(x - px, y - py) > 8 for px, py in points):
                points.append((x, y))
        x += 11
    return points


def blocks_tyra_tree(site: Polygon | None, x: float, y: float) -> bool:
    if site is None:
        return False
    return tyra_tree_block(site).contains(Point(x, y))


def draw_tyra(
    site: Polygon,
    ox: float,
    oy: float,
    ground_z,
) -> list[tuple[float, str, tuple]]:
    faces: list[tuple[float, str, tuple]] = []
    upper = tyra_upper(site)
    lower = tyra_lower(site)
    for part in iter_polys(upper):
        for tile in tessellate(part, 5.0):
            z = ground_z(tile.centroid.x, tile.centroid.y)
            faces.extend(extrude_polygon(tile, 0.14, ox, oy, EARTH, z))
    for part in iter_polys(lower):
        for tile in tessellate(part, 5.0):
            z = ground_z(tile.centroid.x, tile.centroid.y)
            faces.extend(extrude_polygon(tile, 0.12, ox, oy, LOWER, z))
    for trench in tyra_trenches(site):
        for tile in tessellate(trench, 4.0):
            z = ground_z(tile.centroid.x, tile.centroid.y)
            faces.extend(extrude_polygon(tile, 0.05, ox, oy, TRENCH, z + 0.14))
    for heap in tyra_spoils(site):
        z = ground_z(heap.centroid.x, heap.centroid.y)
        faces.extend(extrude_polygon(heap, 0.55, ox, oy, SPOIL, z + 0.12))
    for poly, height, colors in tyra_foundations(site):
        z = ground_z(poly.centroid.x, poly.centroid.y)
        faces.extend(extrude_polygon(poly, height, ox, oy, colors, z + 0.16))
    rim = site.buffer(0.7, join_style=2).difference(site.buffer(-0.45, join_style=2))
    for part in iter_polys(rim):
        for tile in tessellate(part, 3.5):
            z = ground_z(tile.centroid.x, tile.centroid.y)
            faces.extend(extrude_polygon(tile, 0.28, ox, oy, EARTH_DARK, z))
    return faces


def draw_tyra_plan(img, site: Polygon, clip, tx, draw_geom) -> None:
    draw_geom(img, tyra_upper(site).intersection(clip), EARTH[0], tx)
    draw_geom(img, tyra_lower(site).intersection(clip), LOWER[0], tx)
    for trench in tyra_trenches(site):
        draw_geom(img, trench.intersection(clip), TRENCH[0], tx)
    for heap in tyra_spoils(site):
        draw_geom(img, heap.intersection(clip), SPOIL[0], tx)
    for poly, _height, colors in tyra_foundations(site):
        draw_geom(img, poly.intersection(clip), colors[0], tx)
    rim = site.buffer(0.55, join_style=2).difference(site.buffer(-0.35, join_style=2))
    draw_geom(img, rim.intersection(clip), EARTH_DARK[0], tx)
