"""Churches, cathedrals and the central city stadium."""

from __future__ import annotations

import math
from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely.validation import make_valid

from config import UTM_EPSG
from extrude import extrude_polygon
from park_district import _assemble_outers, _way_poly, draw_church_openings, iter_polys
from school_detail import pitch_marks
from site_detail import fit_pitch_rect

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

CHURCH_WALL = ("#efe6d2", "#d4c8ae", "#b8ab90")
CHURCH_ROOF = ("#6f8f78", "#5b7764", "#496152")
CATHEDRAL_WALL = ("#f3ead6", "#d8ccb0", "#bcb094")
CATHEDRAL_ROOF = ("#4f7ea8", "#3f678c", "#325474")
ARMENIAN_WALL = ("#d8c4a4", "#bba686", "#9c886c")
ARMENIAN_ROOF = ("#8a5a3a", "#71482e", "#5a3a24")
SYN_WALL = ("#e4d8c0", "#c8bca4", "#aa9e88")
SYN_ROOF = ("#6a6258", "#564f48", "#443e38")
DOME = ("#d4b15a", "#b89442", "#967832")
DOME_BLUE = ("#4f86b5", "#3d6d96", "#31587a")
CROSS = ("#f2efe6", "#ddd6c6", "#c8c0b0")
STAND = ("#c8c2b6", "#aaa498", "#8c867c")
STAND_SEAT = ("#3f6f9a", "#345c80", "#2a4b68")
STAND_SEAT_GREY = ("#8d97a3", "#767f8a", "#616872")
STAND_SEAT_YELLOW = ("#d4b24a", "#b89638", "#967a2c")
TRACK = ("#c45a3a", "#a4482e", "#863824")
PITCH = ("#3f9a46", "#34823a", "#2a6c30")
SMALL_PITCH = ("#3f8f78", "#347868", "#2a6254")
MARK = ("#f2efe6", "#e4e0d4", "#d4cfc2")
GROUND = ("#8d8a78", "#767462", "#616050")
APRON = ("#b7b1a2", "#9c9688", "#827c70")
GOAL = ("#f4f1e8", "#e0dccf", "#ccc7ba")
GATE = ("#d8c7a2", "#c0ae88", "#a89470")

SKIP_NAMES = ("скіфська могила", "скифская могила")
WORSHIP_BUILDINGS = {
    "church",
    "cathedral",
    "chapel",
    "synagogue",
    "mosque",
    "temple",
    "kingdom_hall",
}


def _name(tags: dict[str, str]) -> str:
    return (tags.get("name") or tags.get("name:uk") or tags.get("name:ru") or "").lower()


def is_worship_tags(tags: dict[str, str]) -> bool:
    name = _name(tags)
    if any(skip in name for skip in SKIP_NAMES):
        return False
    if tags.get("amenity") == "place_of_worship":
        return True
    return tags.get("building") in WORSHIP_BUILDINGS


def is_stand_tags(tags: dict[str, str]) -> bool:
    return tags.get("building") in ("grandstand", "stand")


def worship_kind(tags: dict[str, str]) -> str:
    name = _name(tags)
    if "собор" in name or tags.get("building") == "cathedral":
        return "cathedral"
    if tags.get("building") == "synagogue" or "синагог" in name:
        return "synagogue"
    if tags.get("denomination") == "armenian_apostolic" or "вірмен" in name:
        return "armenian"
    if tags.get("building") in ("kingdom_hall",) or tags.get("denomination") in (
        "baptist",
        "presbyterian",
        "seventh_day_adventist",
        "jehovahs_witness",
    ):
        return "chapel"
    return "church"


def _ways(data: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {
        el["id"]: el
        for el in data.get("elements") or []
        if el.get("type") == "way" and el.get("geometry")
    }


def worship_buildings(data: dict[str, Any]) -> list[tuple[Polygon, dict[str, str]]]:
    ways = _ways(data)
    found: list[tuple[Polygon, dict[str, str]]] = []
    seen: set[tuple[str, int]] = set()
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if not is_worship_tags(tags):
            continue
        polys: list[Polygon] = []
        if el.get("type") == "way":
            poly = _way_poly(el.get("geometry") or [])
            if poly is not None:
                polys.append(poly)
        elif el.get("type") == "relation":
            outers = _assemble_outers(el.get("members") or [], ways)
            if outers:
                geom = unary_union(outers)
                if not geom.is_valid:
                    geom = make_valid(geom)
                polys.extend(poly for poly in iter_polys(geom) if poly.area > 8)
        for poly in polys:
            key = (el["type"], el["id"])
            if key in seen:
                continue
            seen.add(key)
            found.append((poly, tags))
    return found


def extra_worship_buildings(data: dict[str, Any]) -> list[tuple[Polygon, dict[str, str]]]:
    extra: list[tuple[Polygon, dict[str, str]]] = []
    ways = _ways(data)
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if not is_worship_tags(tags):
            continue
        if el.get("type") == "way":
            if tags.get("building"):
                continue
            poly = _way_poly(el.get("geometry") or [])
            if poly is not None:
                extra.append((poly, tags))
        elif el.get("type") == "relation":
            for poly in _assemble_outers(el.get("members") or [], ways):
                extra.append((poly, tags))
    return extra


def stadium_polygons(data: dict[str, Any]) -> list[Polygon]:
    found: list[Polygon] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("leisure") != "stadium":
            continue
        poly = _way_poly(el.get("geometry") or [])
        if poly is not None and poly.area > 40:
            found.append(poly)
    return found


def stadium_tracks(data: dict[str, Any], stadiums: list[Polygon]) -> list[Polygon]:
    found: list[Polygon] = []
    host = unary_union(stadiums).buffer(8) if stadiums else None
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("leisure") != "track":
            continue
        if tags.get("sport") not in ("athletics", "running", None):
            continue
        geom = el.get("geometry") or []
        poly = _way_poly(geom)
        if poly is None:
            line = None
            if len(geom) >= 2:
                coords = [_to_utm.transform(pt["lon"], pt["lat"]) for pt in geom]
                line = LineString(coords)
            if line is None:
                continue
            poly = line.buffer(4.2, cap_style=2, join_style=2)
        if host is not None and not poly.intersects(host):
            continue
        found.extend(part for part in iter_polys(poly) if part.area > 20)
    return found


def stadium_pitches(data: dict[str, Any], stadiums: list[Polygon]) -> list[Polygon]:
    found: list[Polygon] = []
    host = unary_union(stadiums).buffer(6) if stadiums else None
    if host is None:
        return found
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("leisure") != "pitch":
            continue
        poly = _way_poly(el.get("geometry") or [])
        if poly is None or not poly.intersects(host):
            continue
        found.append(poly)
    return found


def stadium_stands(data: dict[str, Any]) -> list[tuple[Polygon, dict[str, str]]]:
    found: list[tuple[Polygon, dict[str, str]]] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or not is_stand_tags(tags):
            continue
        poly = _way_poly(el.get("geometry") or [])
        if poly is not None:
            found.append((poly, tags))
    return found


def draw_church(
    poly: Polygon,
    tags: dict[str, str],
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    kind = worship_kind(tags)
    if kind == "cathedral":
        wall, roof, dome, height = CATHEDRAL_WALL, CATHEDRAL_ROOF, DOME_BLUE, 9.4
    elif kind == "armenian":
        wall, roof, dome, height = ARMENIAN_WALL, ARMENIAN_ROOF, DOME, 8.2
    elif kind == "synagogue":
        wall, roof, dome, height = SYN_WALL, SYN_ROOF, DOME, 7.4
    elif kind == "chapel":
        wall, roof, dome, height = CHURCH_WALL, CHURCH_ROOF, DOME, 6.2
    else:
        wall, roof, dome, height = CHURCH_WALL, CHURCH_ROOF, DOME, 7.6
    faces = extrude_polygon(poly, height, ox, oy, wall, base_z)
    faces.extend(draw_church_openings(poly, height, base_z, ox, oy))
    roof_poly = poly.buffer(0.35, join_style=2)
    faces.extend(extrude_polygon(roof_poly, 0.55, ox, oy, roof, base_z + height))
    cx, cy = poly.centroid.x, poly.centroid.y
    if kind in ("church", "cathedral", "armenian"):
        radius = 3.4 if kind == "cathedral" else 2.5 if kind == "church" else 2.1
        drum = Point(cx, cy).buffer(radius, resolution=12)
        faces.extend(extrude_polygon(drum, 2.2, ox, oy, wall, base_z + height + 0.4))
        cupola = Point(cx, cy).buffer(radius + 0.35, resolution=12)
        faces.extend(extrude_polygon(cupola, 1.5, ox, oy, dome, base_z + height + 2.4))
        cap = Point(cx, cy).buffer(radius * 0.45, resolution=10)
        faces.extend(extrude_polygon(cap, 1.1, ox, oy, dome, base_z + height + 3.7))
        cross_z = base_z + height + 4.7
    else:
        cross_z = base_z + height + 0.7
    shaft = Point(cx, cy).buffer(0.18, resolution=6)
    arm = LineString([(cx - 0.7, cy), (cx + 0.7, cy)]).buffer(0.12, cap_style=2)
    faces.extend(extrude_polygon(shaft, 1.5, ox, oy, CROSS, cross_z))
    faces.extend(extrude_polygon(arm, 0.18, ox, oy, CROSS, cross_z + 0.95))
    return faces


def draw_stand(
    poly: Polygon,
    tags: dict[str, str],
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    height = 4.8 if tags.get("building") == "grandstand" else 3.6
    faces = extrude_polygon(poly, height, ox, oy, STAND, base_z)
    seats = poly.buffer(-0.6, join_style=2)
    if not seats.is_empty:
        for part in iter_polys(seats):
            faces.extend(extrude_polygon(part, 0.35, ox, oy, STAND_SEAT, base_z + height))
    return faces


def _pitch_axes(rect: Polygon) -> tuple[tuple[float, float], tuple[float, float], float, float] | None:
    coords = list(rect.exterior.coords)
    if len(coords) < 5:
        return None
    edges = []
    for i in range(4):
        a, b = coords[i], coords[i + 1]
        length = LineString([a, b]).length
        if length < 1:
            return None
        edges.append((length, ((b[0] - a[0]) / length, (b[1] - a[1]) / length)))
    edges.sort(reverse=True)
    long_len, long_u = edges[0]
    short_len, short_u = edges[2]
    return long_u, short_u, long_len, short_len


def _box_at_end(
    cx: float,
    cy: float,
    inward: tuple[float, float],
    across: tuple[float, float],
    depth: float,
    width: float,
) -> Polygon:
    hx, hy = across[0] * width / 2, across[1] * width / 2
    dx, dy = inward[0] * depth, inward[1] * depth
    return Polygon(
        [
            (cx - hx, cy - hy),
            (cx + hx, cy + hy),
            (cx + hx + dx, cy + hy + dy),
            (cx - hx + dx, cy - hy + dy),
        ]
    )


def _mark_ring(poly) -> list[Polygon]:
    marks: list[Polygon] = []
    for part in iter_polys(poly):
        if part.is_empty or len(part.exterior.coords) < 4:
            continue
        ring = LineString(part.exterior.coords).buffer(0.22, cap_style=2, join_style=2)
        marks.extend(piece for piece in iter_polys(ring) if piece.area > 0.25)
    return marks


def stadium_pitch_marks(poly: Polygon) -> list[Polygon]:
    rect = fit_pitch_rect(poly)
    axes = _pitch_axes(rect)
    if axes is None:
        return pitch_marks(poly)
    long_u, short_u, long_len, short_len = axes
    marks: list[Polygon] = []
    marks.extend(_mark_ring(rect))
    cx, cy = rect.centroid.x, rect.centroid.y
    halfway = LineString(
        [
            (cx - short_u[0] * short_len / 2, cy - short_u[1] * short_len / 2),
            (cx + short_u[0] * short_len / 2, cy + short_u[1] * short_len / 2),
        ]
    ).buffer(0.22, cap_style=2)
    marks.extend(part for part in iter_polys(halfway) if part.area > 0.3)
    circle = Point(cx, cy).buffer(min(9.15, short_len * 0.18), resolution=18)
    marks.extend(_mark_ring(circle.intersection(rect.buffer(-0.8)) if circle.intersects(rect) else circle))
    marks.append(Point(cx, cy).buffer(0.45, resolution=8))
    for sign in (-1.0, 1.0):
        end = (cx + long_u[0] * sign * long_len / 2, cy + long_u[1] * sign * long_len / 2)
        inward = (-long_u[0] * sign, -long_u[1] * sign)
        penalty = _box_at_end(end[0], end[1], inward, short_u, min(16.5, long_len * 0.22), min(40.3, short_len * 0.72))
        goal_box = _box_at_end(end[0], end[1], inward, short_u, min(5.5, long_len * 0.08), min(18.3, short_len * 0.36))
        marks.extend(_mark_ring(penalty.intersection(rect)))
        marks.extend(_mark_ring(goal_box.intersection(rect)))
        spot = Point(end[0] + inward[0] * 11.0, end[1] + inward[1] * 11.0)
        if rect.contains(spot):
            marks.append(spot.buffer(0.4, resolution=8))
    return [part for mark in marks for part in iter_polys(mark) if part.area > 0.12]


def stadium_goal_parts(poly: Polygon) -> list[Polygon]:
    rect = fit_pitch_rect(poly)
    axes = _pitch_axes(rect)
    if axes is None:
        return []
    long_u, short_u, long_len, _short_len = axes
    cx, cy = rect.centroid.x, rect.centroid.y
    parts: list[Polygon] = []
    for sign in (-1.0, 1.0):
        end = (cx + long_u[0] * sign * long_len / 2, cy + long_u[1] * sign * long_len / 2)
        outward = (long_u[0] * sign, long_u[1] * sign)
        left = (end[0] - short_u[0] * 3.66, end[1] - short_u[1] * 3.66)
        right = (end[0] + short_u[0] * 3.66, end[1] + short_u[1] * 3.66)
        back_l = (left[0] + outward[0] * 2.1, left[1] + outward[1] * 2.1)
        back_r = (right[0] + outward[0] * 2.1, right[1] + outward[1] * 2.1)
        parts.append(Point(left[0], left[1]).buffer(0.32, resolution=6))
        parts.append(Point(right[0], right[1]).buffer(0.32, resolution=6))
        parts.append(LineString([left, right]).buffer(0.22, cap_style=2))
        parts.append(LineString([left, back_l]).buffer(0.16, cap_style=2))
        parts.append(LineString([right, back_r]).buffer(0.16, cap_style=2))
        parts.append(LineString([back_l, back_r]).buffer(0.16, cap_style=2))
    return [part for geom in parts for part in iter_polys(geom) if part.area > 0.04]


def _oriented_tiles(rect: Polygon, step: float = 7.0) -> list[Polygon]:
    axes = _pitch_axes(rect)
    if axes is None:
        return [rect]
    long_u, short_u, long_len, short_len = axes
    cx, cy = rect.centroid.x, rect.centroid.y
    tiles: list[Polygon] = []
    u = -long_len / 2
    while u < long_len / 2 - 0.05:
        v = -short_len / 2
        u2 = min(u + step, long_len / 2)
        while v < short_len / 2 - 0.05:
            v2 = min(v + step, short_len / 2)
            corners = []
            for uu, vv in ((u, v), (u2, v), (u2, v2), (u, v2)):
                corners.append(
                    (
                        cx + long_u[0] * uu + short_u[0] * vv,
                        cy + long_u[1] * uu + short_u[1] * vv,
                    )
                )
            tile = Polygon(corners)
            if tile.area > 0.4:
                tiles.append(tile)
            v = v2
        u = u2
    return tiles or [rect]


def _tile_cover_key(poly: Polygon, tiles: list[tuple[Polygon, float]]) -> float:
    nearby = [key for tile, key in tiles if tile.distance(poly) <= 8.5]
    if nearby:
        return max(nearby) + 0.04
    return max((key for _tile, key in tiles), default=0.0) + 0.04


def _offset_strip(a: tuple[float, float], b: tuple[float, float], outward: tuple[float, float], inner: float, outer: float) -> Polygon:
    return Polygon(
        [
            (a[0] + outward[0] * inner, a[1] + outward[1] * inner),
            (b[0] + outward[0] * inner, b[1] + outward[1] * inner),
            (b[0] + outward[0] * outer, b[1] + outward[1] * outer),
            (a[0] + outward[0] * outer, a[1] + outward[1] * outer),
        ]
    )


def _capsule_oval(
    cx: float,
    cy: float,
    long_u: tuple[float, float],
    short_u: tuple[float, float],
    half_long: float,
    half_short: float,
    steps: int = 28,
) -> Polygon:
    radius = max(half_short, 4.0)
    straight = max(half_long - radius, 1.0)
    pts: list[tuple[float, float]] = []

    def add(u: float, v: float) -> None:
        pts.append((cx + long_u[0] * u + short_u[0] * v, cy + long_u[1] * u + short_u[1] * v))

    for i in range(steps + 1):
        ang = -math.pi / 2 + math.pi * i / steps
        add(straight + math.cos(ang) * radius, math.sin(ang) * radius)
    for i in range(steps + 1):
        ang = math.pi / 2 + math.pi * i / steps
        add(-straight + math.cos(ang) * radius, math.sin(ang) * radius)
    return Polygon(pts)


def stadium_track_shape(track: Polygon, pitch: Polygon) -> tuple[Polygon, Polygon, Polygon] | None:
    if track.is_empty or pitch.is_empty:
        return None
    rect = fit_pitch_rect(pitch)
    axes = _pitch_axes(rect)
    if axes is None:
        return None
    long_u, short_u, _long_len, _short_len = axes
    cx, cy = rect.centroid.x, rect.centroid.y
    us, vs = [], []
    for x, y in track.exterior.coords:
        dx, dy = x - cx, y - cy
        us.append(dx * long_u[0] + dy * long_u[1])
        vs.append(dx * short_u[0] + dy * short_u[1])
    half_long = max(abs(min(us)), abs(max(us)))
    half_short = max(abs(min(vs)), abs(max(vs)))
    if half_long < 20 or half_short < 12:
        return None
    outer = _capsule_oval(cx, cy, long_u, short_u, half_long, half_short)
    width = 5.4
    inner = _capsule_oval(cx, cy, long_u, short_u, half_long - width, half_short - width)
    if not rect.within(inner.buffer(0.6)):
        return None
    ring = outer.difference(inner)
    if ring.is_empty:
        return None
    return outer, inner, ring


def _ring_quads(outer: Polygon, inner: Polygon, step: float = 4.2) -> list[Polygon]:
    outer_line = LineString(outer.exterior.coords)
    inner_line = LineString(inner.exterior.coords)
    count = max(28, int(outer_line.length / step))
    quads: list[Polygon] = []
    for i in range(count):
        a = outer_line.interpolate(i / count, normalized=True)
        b = outer_line.interpolate((i + 1) / count, normalized=True)
        ia = inner_line.interpolate(inner_line.project(a))
        ib = inner_line.interpolate(inner_line.project(b))
        quad = Polygon([(a.x, a.y), (b.x, b.y), (ib.x, ib.y), (ia.x, ia.y)])
        if quad.is_valid and quad.area > 0.3:
            quads.append(quad)
    return quads


def stadium_lane_marks(track: Polygon, pitch: Polygon, lanes: int = 4) -> list[Polygon]:
    shape = stadium_track_shape(track, pitch)
    if shape is None:
        return []
    rect = fit_pitch_rect(pitch)
    axes = _pitch_axes(rect)
    if axes is None:
        return []
    long_u, short_u, _long_len, _short_len = axes
    cx, cy = rect.centroid.x, rect.centroid.y
    us, vs = [], []
    for x, y in track.exterior.coords:
        dx, dy = x - cx, y - cy
        us.append(dx * long_u[0] + dy * long_u[1])
        vs.append(dx * short_u[0] + dy * short_u[1])
    half_long = max(abs(min(us)), abs(max(us)))
    half_short = max(abs(min(vs)), abs(max(vs)))
    marks: list[Polygon] = []
    width = 5.4
    for i in range(1, lanes):
        inset = width * i / lanes
        oval = _capsule_oval(cx, cy, long_u, short_u, half_long - inset, half_short - inset, steps=36)
        ring = LineString(oval.exterior.coords).buffer(0.13, cap_style=2, join_style=2)
        marks.extend(piece for piece in iter_polys(ring) if piece.area > 0.2)
    return marks


def stadium_venue_stands(
    stadium: Polygon,
    pitch: Polygon,
    track: Polygon | None = None,
) -> list[tuple[Polygon, str]]:
    rect = fit_pitch_rect(pitch)
    coords = list(rect.exterior.coords)
    if len(coords) < 5:
        return []
    edges = []
    for i in range(4):
        a, b = coords[i], coords[i + 1]
        edges.append((LineString([a, b]).length, a, b))
    edges.sort(reverse=True)
    host = stadium.buffer(1.5)
    stands: list[tuple[Polygon, str]] = []
    for idx, (_length, a, b) in enumerate(edges[:2]):
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length, dx / length
        if Point(mx + nx * 4, my + ny * 4).distance(rect.centroid) < Point(mx - nx * 4, my - ny * 4).distance(rect.centroid):
            nx, ny = -nx, -ny
        inner = 2.4
        if track is not None and not track.is_empty:
            reach = 2.4
            for step in range(1, 28):
                probe = Point(mx + nx * step, my + ny * step)
                if track.contains(probe) or track.distance(probe) < 0.4:
                    reach = float(step)
            inner = reach + 1.3
        outer = inner + 8.6
        strip = _offset_strip(a, b, (nx, ny), inner, outer).intersection(host)
        kind = "grey" if idx == 0 else "blue"
        for part in iter_polys(strip):
            if part.area > 40:
                stands.append((part, kind))
        if kind == "blue":
            yellow = _offset_strip(a, b, (nx, ny), inner + 4.0, outer).intersection(host)
            for part in iter_polys(yellow):
                if part.area > 20:
                    stands.append((part, "yellow"))
    return stands


def stadium_entrance(data: dict[str, Any], stadium: Polygon) -> Polygon | None:
    gate = None
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") == "node" and tags.get("barrier") == "gate" and "lat" in el:
            pt = Point(*_to_utm.transform(el["lon"], el["lat"]))
            if stadium.buffer(18).contains(pt):
                gate = pt
                break
    if gate is None:
        gate = Point(stadium.centroid.x, stadium.bounds[1])
    nearest = stadium.exterior.interpolate(stadium.exterior.project(gate))
    inward = (stadium.centroid.x - nearest.x, stadium.centroid.y - nearest.y)
    length = math.hypot(*inward) or 1.0
    ux, uy = inward[0] / length, inward[1] / length
    px, py = -uy, ux
    cx = nearest.x + ux * 3.2
    cy = nearest.y + uy * 3.2
    hall = Polygon(
        [
            (cx - px * 5.2 - ux * 2.4, cy - py * 5.2 - uy * 2.4),
            (cx + px * 5.2 - ux * 2.4, cy + py * 5.2 - uy * 2.4),
            (cx + px * 5.2 + ux * 2.4, cy + py * 5.2 + uy * 2.4),
            (cx - px * 5.2 + ux * 2.4, cy - py * 5.2 + uy * 2.4),
        ]
    )
    return hall if hall.area > 10 else None


def draw_stand(
    poly: Polygon,
    tags: dict[str, str],
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    height = 4.8 if tags.get("building") == "grandstand" else 3.6
    faces = extrude_polygon(poly, height, ox, oy, STAND, base_z)
    seats = poly.buffer(-0.6, join_style=2)
    if not seats.is_empty:
        for part in iter_polys(seats):
            faces.extend(extrude_polygon(part, 0.35, ox, oy, STAND_SEAT, base_z + height))
    return faces


def draw_venue_stand(
    poly: Polygon,
    kind: str,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    height = 5.4 if kind != "yellow" else 5.7
    seats = STAND_SEAT_GREY if kind == "grey" else STAND_SEAT_YELLOW if kind == "yellow" else STAND_SEAT
    faces = extrude_polygon(poly, height, ox, oy, STAND, 0.12)
    inset = poly.buffer(-0.55, join_style=2)
    if not inset.is_empty:
        for part in iter_polys(inset):
            faces.extend(extrude_polygon(part, 0.4, ox, oy, seats, height + 0.12))
    return faces


def draw_stadium_entrance(poly: Polygon, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    faces = extrude_polygon(poly, 3.4, ox, oy, GATE, 0.1)
    roof = poly.buffer(0.35, join_style=2)
    faces.extend(extrude_polygon(roof, 0.35, ox, oy, STAND_SEAT, 3.5))
    return faces


def draw_stadium_grounds(
    stadiums: list[Polygon],
    tracks: list[Polygon],
    pitches: list[Polygon],
    ox: float,
    oy: float,
    tessellate,
) -> list[tuple[float, str, tuple]]:
    painted: list[tuple[float, str, tuple]] = []
    main_pitch = max(pitches, key=lambda poly: poly.area) if pitches else None
    track_shape = None
    if tracks and main_pitch is not None:
        track_shape = stadium_track_shape(max(tracks, key=lambda poly: poly.area), main_pitch)
    block = None
    if track_shape is not None:
        block = track_shape[0].buffer(0.2)
    elif pitches:
        block = unary_union(
            [fit_pitch_rect(pitch) if pitch.area > 800 else pitch for pitch in pitches]
        ).buffer(0.25)
    for stadium in stadiums:
        ground = stadium if block is None else stadium.difference(block)
        for part in iter_polys(ground):
            for tile in tessellate(part, 8.0):
                painted.extend(extrude_polygon(tile, 0.14, ox, oy, GROUND, 0.0))
        apron = stadium.buffer(-1.2, join_style=2)
        if block is not None:
            apron = apron.difference(block)
        if not apron.is_empty:
            for part in iter_polys(apron):
                for tile in tessellate(part, 8.0):
                    painted.extend(extrude_polygon(tile, 0.16, ox, oy, APRON, 0.08))
    track_key = 0.0
    if track_shape is not None:
        outer, inner, _ring = track_shape
        track_faces: list[tuple[float, str, tuple]] = []
        for quad in _ring_quads(outer, inner):
            track_faces.extend(extrude_polygon(quad, 0.14, ox, oy, TRACK, 0.18))
        painted.extend(track_faces)
        track_key = max((face[0] for face in track_faces), default=0.0)
        for i, mark in enumerate(stadium_lane_marks(max(tracks, key=lambda poly: poly.area), main_pitch)):
            for j, (_sk, col, pts) in enumerate(extrude_polygon(mark, 0.03, ox, oy, MARK, 0.34)):
                painted.append((track_key + 0.03 + i * 0.001 + j * 0.0001, col, pts))
        for tile in tessellate(inner, 8.0):
            painted.extend(extrude_polygon(tile, 0.12, ox, oy, PITCH, 0.2))
    for pitch in pitches:
        colors = PITCH if pitch.area > 800 else SMALL_PITCH
        if pitch.area > 800:
            rect = fit_pitch_rect(pitch)
            pitch_faces: list[tuple[float, str, tuple]] = []
            tile_keys: list[tuple[Polygon, float]] = []
            for tile in _oriented_tiles(rect, 7.0):
                faces = extrude_polygon(tile, 0.16, ox, oy, colors, 0.22)
                pitch_faces.extend(faces)
                if faces:
                    tile_keys.append((tile, max(face[0] for face in faces)))
            painted.extend(pitch_faces)
            for mark in stadium_pitch_marks(pitch):
                key = _tile_cover_key(mark, tile_keys)
                for i, (_sk, col, pts) in enumerate(extrude_polygon(mark, 0.04, ox, oy, MARK, 0.40)):
                    painted.append((key + i * 0.0001, col, pts))
            goal_faces: list[tuple[float, str, tuple]] = []
            goal_key = max((key for _tile, key in tile_keys), default=0.0)
            for goal in stadium_goal_parts(pitch):
                goal_key = max(goal_key, _tile_cover_key(goal, tile_keys))
                goal_faces.extend(extrude_polygon(goal, 2.5, ox, oy, GOAL, 0.40))
            for i, (_sk, col, pts) in enumerate(sorted(goal_faces, key=lambda item: item[0])):
                painted.append((goal_key + 0.08 + i * 0.0001, col, pts))
        elif track_shape is None or not pitch.intersects(track_shape[2]):
            for tile in tessellate(pitch, 8.0):
                painted.extend(extrude_polygon(tile, 0.16, ox, oy, colors, 0.22))
    return painted


def church_wall_color(tags: dict[str, str]) -> str:
    kind = worship_kind(tags)
    if kind == "cathedral":
        return CATHEDRAL_WALL[0]
    if kind == "armenian":
        return ARMENIAN_WALL[0]
    if kind == "synagogue":
        return SYN_WALL[0]
    return CHURCH_WALL[0]


def church_plan_color(tags: dict[str, str]) -> str:
    kind = worship_kind(tags)
    if kind == "cathedral":
        return CATHEDRAL_ROOF[0]
    if kind == "armenian":
        return ARMENIAN_ROOF[0]
    if kind == "synagogue":
        return SYN_ROOF[0]
    return CHURCH_ROOF[0]


def church_dome_color(tags: dict[str, str]) -> str:
    return DOME_BLUE[0] if worship_kind(tags) == "cathedral" else DOME[0]
