"""School campuses, yards, pitches and highlighted school buildings."""

from __future__ import annotations

import math
from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely.validation import make_valid

from config import UTM_EPSG
from extrude import extrude_polygon
from park_district import _assemble_outers, _line_from_geom, _way_poly, iter_polys

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

YARD = ("#d8c89a", "#c4b384", "#b09e72")
YARD_EDGE = ("#b7a67a", "#9e8d66", "#867654")
PITCH = ("#4f9a4a", "#3f823c", "#336b32")
COURT = ("#c47a4a", "#a8643c", "#8c5230")
TRACK = ("#b85a3a", "#9a4630", "#7c3826")
PLAY = ("#d2b48c", "#b8956c", "#9a7b58")
MARK = ("#f2efe6", "#e4e0d4", "#d4cfc2")
PATH = ("#e0d2b0", "#cbb892", "#b09a78")

SCHOOL_AMENITY = {"school", "music_school"}


def is_school_tags(tags: dict[str, str]) -> bool:
    if tags.get("amenity") in SCHOOL_AMENITY:
        return True
    if tags.get("building") == "school":
        return True
    if tags.get("shop") or tags.get("office") or tags.get("craft") or tags.get("highway"):
        return False
    if "building" not in tags and tags.get("amenity") not in SCHOOL_AMENITY:
        return False
    name = " ".join(
        part for part in (tags.get("name"), tags.get("name:uk"), tags.get("name:ru")) if part
    ).lower()
    return any(token in name for token in ("школ", "ліцей", "лицей", "гімназ", "гимназ"))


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
    return [poly for poly in iter_polys(geom) if poly.area > 8]


def school_campuses(data: dict[str, Any]) -> list[tuple[str, Polygon]]:
    ways = _ways(data)
    found: list[tuple[str, Polygon]] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("amenity") not in SCHOOL_AMENITY:
            continue
        name = tags.get("name") or tags.get("name:uk") or f"{el.get('type')}/{el.get('id')}"
        polys: list[Polygon] = []
        if el.get("type") == "way" and tags.get("building") != "school":
            poly = _way_poly(el.get("geometry") or [])
            if poly is not None and poly.area > 80:
                polys.append(poly)
        elif el.get("type") == "relation":
            polys.extend(_relation_poly(el, ways))
        for poly in polys:
            found.append((name, poly))
    return found


def extra_school_buildings(data: dict[str, Any]) -> list[tuple[Polygon, dict[str, str]]]:
    ways = _ways(data)
    found: list[tuple[Polygon, dict[str, str]]] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "relation" or tags.get("building") != "school":
            continue
        for poly in _relation_poly(el, ways):
            found.append((poly, tags))
    return found


def school_host_buildings(
    data: dict[str, Any],
    buildings: list[tuple[Polygon, dict[str, str]]],
) -> list[Polygon]:
    hosts: list[Polygon] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "node" or tags.get("amenity") not in SCHOOL_AMENITY:
            continue
        if "lon" not in el or "lat" not in el:
            continue
        pt = Point(*_to_utm.transform(el["lon"], el["lat"]))
        containing = [poly for poly, _tags in buildings if poly.contains(pt) or poly.distance(pt) < 2.5]
        if containing:
            hosts.append(min(containing, key=lambda poly: poly.area))
            continue
        nearby = [
            (poly.distance(pt), poly)
            for poly, _tags in buildings
            if poly.distance(pt) < 18
        ]
        if nearby:
            hosts.append(min(nearby, key=lambda item: item[0])[1])
    return hosts


def is_school_building(
    poly: Polygon,
    tags: dict[str, str],
    hosts: list[Polygon] | None = None,
    campuses: list[Polygon] | None = None,
) -> bool:
    if is_school_tags(tags):
        return True
    if hosts and any(poly.equals(host) or host.contains(poly.centroid) for host in hosts):
        return True
    if campuses and any(campus.contains(poly.centroid) for campus in campuses):
        return True
    return False


def school_yards(
    data: dict[str, Any],
    buildings: list[tuple[Polygon, dict[str, str]]],
    roads: list[tuple[LineString, dict[str, str]]],
    hosts: list[Polygon] | None = None,
) -> list[Polygon]:
    campuses = [poly for _name, poly in school_campuses(data)]
    campus_union = unary_union(campuses) if campuses else None
    extras: list[Polygon] = []
    school_foots = [
        poly
        for poly, tags in buildings
        if is_school_building(poly, tags, hosts)
    ]
    school_foots.extend(poly for poly, _tags in extra_school_buildings(data))
    for poly in school_foots:
        if campus_union is not None and campus_union.contains(poly.centroid):
            continue
        extras.append(poly.buffer(16, join_style=2))
    yards = campuses + extras
    if not yards:
        return []
    merged = unary_union(yards)
    if roads:
        road_block = unary_union(
            [line.buffer(4.2, cap_style=2, join_style=2) for line, _tags in roads]
        )
        merged = merged.difference(road_block)
    if not merged.is_valid:
        merged = make_valid(merged)
    return [poly for poly in iter_polys(merged) if poly.area > 40]


def _leisure_polys(data: dict[str, Any], leisure: str) -> list[tuple[Polygon, dict[str, str]]]:
    found: list[tuple[Polygon, dict[str, str]]] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("leisure") != leisure:
            continue
        poly = _way_poly(el.get("geometry") or [])
        if poly is not None and poly.area > 12:
            found.append((poly, tags))
    return found


def _near_school(poly: Polygon, yards: list[Polygon], reach: float = 28.0) -> bool:
    if not yards:
        return False
    return any(poly.intersects(yard.buffer(reach)) for yard in yards)


def school_pitches(data: dict[str, Any], yards: list[Polygon]) -> list[tuple[Polygon, dict[str, str]]]:
    return [(poly, tags) for poly, tags in _leisure_polys(data, "pitch") if _near_school(poly, yards)]


def school_tracks(data: dict[str, Any], yards: list[Polygon]) -> list[Polygon]:
    return [poly for poly, _tags in _leisure_polys(data, "track") if _near_school(poly, yards)]


def school_playgrounds(data: dict[str, Any], yards: list[Polygon]) -> list[Polygon]:
    return [poly for poly, _tags in _leisure_polys(data, "playground") if _near_school(poly, yards, 18)]


def school_paths(data: dict[str, Any], yards: list[Polygon]) -> list[LineString]:
    paths: list[LineString] = []
    if not yards:
        return paths
    yard_union = unary_union(yards)
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("highway") not in ("footway", "path", "steps", "pedestrian"):
            continue
        line = _line_from_geom(el.get("geometry") or [])
        if line is None or not line.intersects(yard_union.buffer(4)):
            continue
        clipped = line.intersection(yard_union.buffer(3))
        if clipped.geom_type == "LineString" and clipped.length > 2:
            paths.append(clipped)
        elif clipped.geom_type == "MultiLineString":
            paths.extend(part for part in clipped.geoms if part.length > 2)
    return paths


def pitch_fill(tags: dict[str, str]) -> tuple[str, str, str]:
    sport = (tags.get("sport") or "").lower()
    if any(token in sport for token in ("basketball", "volleyball", "tennis", "handball")):
        return COURT
    return PITCH


def pitch_marks(poly: Polygon) -> list[Polygon]:
    marks: list[Polygon] = []
    inset = poly.buffer(-1.4, join_style=2)
    if inset.is_empty:
        return marks
    ring = LineString(inset.exterior.coords).buffer(0.28, cap_style=2, join_style=2)
    marks.extend(part for part in iter_polys(ring) if part.area > 0.4)
    minx, miny, maxx, maxy = poly.bounds
    cx, cy = poly.centroid.x, poly.centroid.y
    if (maxx - minx) >= (maxy - miny):
        mid = LineString([(cx, miny + 1.2), (cx, maxy - 1.2)])
    else:
        mid = LineString([(minx + 1.2, cy), (maxx - 1.2, cy)])
    mid_poly = mid.intersection(poly.buffer(-1.0)).buffer(0.22, cap_style=2)
    marks.extend(part for part in iter_polys(mid_poly) if part.area > 0.3)
    circle = Point(cx, cy).buffer(min(4.2, math.sqrt(poly.area) * 0.12), resolution=12)
    ring_c = circle.exterior
    circ = LineString(ring_c.coords).buffer(0.22, cap_style=2)
    clipped = circ.intersection(poly.buffer(-1.0))
    marks.extend(part for part in iter_polys(clipped) if part.area > 0.3)
    return marks


def draw_school_grounds(
    yards: list[Polygon],
    pitches: list[tuple[Polygon, dict[str, str]]],
    tracks: list[Polygon],
    playgrounds: list[Polygon],
    paths: list[LineString],
    ox: float,
    oy: float,
    tessellate,
) -> list[tuple[float, str, tuple]]:
    painted: list[tuple[float, str, tuple]] = []
    for yard in yards:
        for tile in tessellate(yard, 5.0):
            painted.extend(extrude_polygon(tile, 0.14, ox, oy, YARD, 0.0))
        edge = yard.exterior
        band = LineString(edge.coords).buffer(0.7, cap_style=2, join_style=2).difference(yard.buffer(-0.2))
        for tile in tessellate(band, 4.0):
            painted.extend(extrude_polygon(tile, 0.18, ox, oy, YARD_EDGE, 0.0))
    for track in tracks:
        painted.extend(extrude_polygon(track, 0.16, ox, oy, TRACK, 0.08))
        inner = track.buffer(-2.4, join_style=2)
        if not inner.is_empty:
            for part in iter_polys(inner):
                painted.extend(extrude_polygon(part, 0.12, ox, oy, PITCH, 0.1))
    for poly, tags in pitches:
        painted.extend(extrude_polygon(poly, 0.16, ox, oy, pitch_fill(tags), 0.1))
        for mark in pitch_marks(poly):
            painted.extend(extrude_polygon(mark, 0.05, ox, oy, MARK, 0.26))
    for play in playgrounds:
        painted.extend(extrude_polygon(play, 0.14, ox, oy, PLAY, 0.08))
    for path in paths:
        buf = path.buffer(1.15, cap_style=2, join_style=2)
        if buf.is_empty:
            continue
        for tile in tessellate(buf, 4.0):
            painted.extend(extrude_polygon(tile, 0.08, ox, oy, PATH, 0.16))
    return painted
