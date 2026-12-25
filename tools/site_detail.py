"""Ground, paths, pitches, motocross and trees for the four detail sites."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely.validation import make_valid

from config import SITE_FRAMES, UTM_EPSG
from extrude import extrude_polygon
from park_district import _assemble_outers, _line_from_geom, _way_poly, iter_polys
from school_detail import pitch_fill, pitch_marks

ROOT = Path(__file__).resolve().parent.parent
ELEV_PATH = ROOT / "output" / "sites_elevation.json"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

GRASSLAND = ("#8d9a58", "#7a874c", "#687440")
HEATH = ("#9a9460", "#868250", "#726e44")
WOOD = ("#3f6e3c", "#345c32", "#2b4c2a")
LAWN = ("#6aa35a", "#548a4a", "#44753c")
WETLAND = ("#6a8a62", "#587454", "#486246")
MOTO = ("#b7a06a", "#9e8958", "#867448")
DIRT = ("#9a7040", "#846034", "#6e502c")
TRACK = ("#c2b48a", "#a89870", "#8d7e5c")
PATH = ("#d8c7a2", "#c4b08c", "#b09a78")
PITCH = ("#4f9a4a", "#3f823c", "#336b32")
COURT = ("#c47a4a", "#a8643c", "#8c5230")
PLAY = ("#d2b48c", "#b8956c", "#9a7b58")
MARK = ("#f2efe6", "#e4e0d4", "#d4cfc2")
WORN = ("#8f9a52", "#7a8446", "#68703c")

GROUND_TAGS = {
    ("natural", "grassland"): GRASSLAND,
    ("natural", "heath"): HEATH,
    ("natural", "wood"): WOOD,
    ("natural", "scrub"): WOOD,
    ("natural", "wetland"): WETLAND,
    ("landuse", "grass"): LAWN,
    ("landuse", "meadow"): GRASSLAND,
    ("landuse", "forest"): WOOD,
}


class SiteElevation:
    def __init__(self, path: Path = ELEV_PATH) -> None:
        self.sites: dict[str, dict[str, Any]] = {}
        if not path.exists():
            return
        data = json.loads(path.read_text(encoding="utf-8"))
        grouped: dict[str, list[tuple[float, float, float]]] = {}
        frames: dict[str, Polygon] = {}
        for sample in data.get("samples") or []:
            name = sample["site"]
            x, y = _to_utm.transform(sample["lon"], sample["lat"])
            grouped.setdefault(name, []).append((x, y, float(sample["elev_m"])))
            frames[name] = _frame_poly(
                sample["south"], sample["west"], sample["north"], sample["east"]
            )
        for name, samples in grouped.items():
            self.sites[name] = {
                "samples": samples,
                "min_z": min(z for _x, _y, z in samples),
                "frame": frames[name],
            }

    def ground_z(self, x: float, y: float) -> float:
        pt = Point(x, y)
        best = 0.0
        for site in self.sites.values():
            frame = site["frame"]
            if not frame.contains(pt):
                continue
            rel = max(0.0, _interp(site["samples"], x, y) - site["min_z"])
            rel = min(rel * 0.28, 5.0)
            minx, miny, maxx, maxy = frame.bounds
            edge = min(x - minx, maxx - x, y - miny, maxy - y)
            fade = max(0.0, min(1.0, edge / 36.0))
            best = max(best, rel * fade)
        return best


def _interp(samples: list[tuple[float, float, float]], x: float, y: float) -> float:
    num = 0.0
    den = 0.0
    for sx, sy, sz in samples:
        d2 = (sx - x) ** 2 + (sy - y) ** 2
        if d2 < 1.0:
            return sz
        w = 1.0 / d2
        num += w * sz
        den += w
    return num / den if den else 0.0


def _frame_poly(south: float, west: float, north: float, east: float) -> Polygon:
    x0, y0 = _to_utm.transform(west, south)
    x1, y1 = _to_utm.transform(east, north)
    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def site_frames_utm() -> dict[str, Polygon]:
    return {name: _frame_poly(*vals) for name, vals in SITE_FRAMES.items()}


def site_union_utm() -> Polygon:
    return unary_union(list(site_frames_utm().values()))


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


def _feature_polys(data: dict[str, Any], match) -> list[tuple[Polygon, dict[str, str]]]:
    ways = _ways(data)
    found: list[tuple[Polygon, dict[str, str]]] = []
    clip = site_union_utm().buffer(12)
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if not match(tags):
            continue
        polys: list[Polygon] = []
        if el.get("type") == "way":
            poly = _way_poly(el.get("geometry") or [])
            if poly is not None:
                polys.append(poly)
        elif el.get("type") == "relation":
            polys.extend(_relation_poly(el, ways))
        for poly in polys:
            clipped = poly.intersection(clip)
            found.extend((part, tags) for part in iter_polys(clipped) if part.area > 12)
    return found


def ground_polygons(data: dict[str, Any]) -> list[tuple[Polygon, tuple[str, str, str]]]:
    found: list[tuple[Polygon, tuple[str, str, str]]] = []
    for poly, tags in _feature_polys(
        data,
        lambda tags: any((key, tags.get(key)) in GROUND_TAGS for key in ("natural", "landuse")),
    ):
        colors = None
        for key in ("natural", "landuse"):
            colors = GROUND_TAGS.get((key, tags.get(key)))
            if colors:
                break
        if colors:
            found.append((poly, colors))
    return found


def motocross_polygons(data: dict[str, Any]) -> list[Polygon]:
    return [
        poly
        for poly, tags in _feature_polys(
            data,
            lambda tags: tags.get("leisure") == "pitch"
            and (tags.get("sport") == "motocross" or tags.get("name") == "Мотодром"),
        )
    ]


def site_pitches(data: dict[str, Any]) -> list[tuple[Polygon, dict[str, str]]]:
    pitches = [
        (poly, tags)
        for poly, tags in _feature_polys(data, lambda tags: tags.get("leisure") == "pitch")
        if tags.get("sport") != "motocross"
    ]
    return expand_worn_pitches(pitches, ground_polygons(data))


def expand_worn_pitches(
    pitches: list[tuple[Polygon, dict[str, str]]],
    grounds: list[tuple[Polygon, tuple[str, str, str]]],
) -> list[tuple[Polygon, dict[str, str]]]:
    """OSM maps the Kishinevska soccer pitch as a small rectangle; the worn field is the grassland around it."""
    fields = [poly for poly, colors in grounds if colors in (GRASSLAND, HEATH, LAWN)]
    expanded: list[tuple[Polygon, dict[str, str]]] = []
    for poly, tags in pitches:
        if tags.get("sport") == "soccer" and poly.area < 2500:
            host = None
            for field in fields:
                if field.intersects(poly) and field.area > poly.area * 2.5:
                    host = field
                    break
            if host is not None:
                poly = host
        expanded.append((poly, tags))
    return expanded


def clip_water(poly: Polygon, water) -> list[Polygon]:
    if water is None or water.is_empty:
        return [poly]
    geom = poly.difference(water.buffer(1.2))
    if not geom.is_valid:
        geom = make_valid(geom)
    return [part for part in iter_polys(geom) if part.area > 12]


def fit_pitch_rect(poly: Polygon) -> Polygon:
    rect = poly.minimum_rotated_rectangle
    if rect.is_empty or not isinstance(rect, Polygon) or rect.area < 20:
        return poly
    cx, cy = rect.centroid.x, rect.centroid.y
    host = poly.buffer(0.8)
    for scale in (1.0, 0.94, 0.88, 0.82, 0.76, 0.70, 0.64, 0.58):
        candidate = rect if scale == 1.0 else _scale_about(rect, cx, cy, scale)
        if candidate.area > 200 and host.contains(candidate):
            return candidate
    inset = poly.buffer(-5.0, join_style=2)
    parts = [part for part in iter_polys(inset) if part.area > 200]
    if parts:
        return max(parts, key=lambda part: part.area)
    return poly


def _scale_about(poly: Polygon, cx: float, cy: float, scale: float) -> Polygon:
    coords = []
    for x, y in poly.exterior.coords:
        coords.append((cx + (x - cx) * scale, cy + (y - cy) * scale))
    return Polygon(coords)


def site_playgrounds(data: dict[str, Any]) -> list[Polygon]:
    return [poly for poly, _tags in _feature_polys(data, lambda tags: tags.get("leisure") == "playground")]


def _site_lines(data: dict[str, Any], highways: set[str]) -> list[LineString]:
    clip = site_union_utm().buffer(8)
    lines: list[LineString] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("highway") not in highways:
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


def site_paths(data: dict[str, Any]) -> list[LineString]:
    return _site_lines(data, {"footway", "path", "steps", "pedestrian", "cycleway"})


def site_tracks(data: dict[str, Any]) -> list[LineString]:
    return _site_lines(data, {"track"})


def motocross_lines(data: dict[str, Any]) -> list[LineString]:
    return _site_lines(data, {"raceway"})


def clip_grounds(
    grounds: list[tuple[Polygon, tuple[str, str, str]]],
    buildings: list[Polygon],
    roads: list[tuple[LineString, dict[str, str]]],
    road_width,
    water=None,
) -> list[tuple[Polygon, tuple[str, str, str]]]:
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
    clipped: list[tuple[Polygon, tuple[str, str, str]]] = []
    for poly, colors in grounds:
        geom = poly if blocked is None else poly.difference(blocked)
        if not geom.is_valid:
            geom = make_valid(geom)
        clipped.extend((part, colors) for part in iter_polys(geom) if part.area > 10)
    return clipped


def draw_site_grounds(
    grounds: list[tuple[Polygon, tuple[str, str, str]]],
    motocross: list[Polygon],
    pitches: list[tuple[Polygon, dict[str, str]]],
    playgrounds: list[Polygon],
    paths: list[LineString],
    tracks: list[LineString],
    raceways: list[LineString],
    ox: float,
    oy: float,
    tessellate,
    ground_z,
) -> list[tuple[float, str, tuple]]:
    painted: list[tuple[float, str, tuple]] = []
    for poly, colors in grounds:
        step = 12.0 if poly.area > 8000 else 6.0
        for tile in tessellate(poly, step):
            z = ground_z(tile.centroid.x, tile.centroid.y)
            painted.extend(extrude_polygon(tile, 0.16, ox, oy, colors, z))
    for poly in motocross:
        for tile in tessellate(poly, 6.0):
            z = ground_z(tile.centroid.x, tile.centroid.y)
            painted.extend(extrude_polygon(tile, 0.18, ox, oy, MOTO, z))
    for poly, tags in pitches:
        colors = COURT if pitch_fill(tags)[0] == "#c47a4a" else PITCH
        mark_poly = poly
        if tags.get("sport") == "soccer" and poly.area > 2500:
            colors = WORN
            mark_poly = fit_pitch_rect(poly)
        z = ground_z(poly.centroid.x, poly.centroid.y)
        tiles = tessellate(poly, 6.0) if poly.area > 800 else [poly]
        for tile in tiles:
            painted.extend(extrude_polygon(tile, 0.16, ox, oy, colors, z + 0.08))
        for mark in pitch_marks(mark_poly):
            painted.extend(extrude_polygon(mark, 0.05, ox, oy, MARK, z + 0.24))
    for play in playgrounds:
        z = ground_z(play.centroid.x, play.centroid.y)
        painted.extend(extrude_polygon(play, 0.14, ox, oy, PLAY, z + 0.08))
    ribbons = (
        [(path, 1.2, PATH, 0.22) for path in paths]
        + [(track, 1.7, TRACK, 0.2) for track in tracks]
        + [(race, 3.4, DIRT, 0.26) for race in raceways]
    )
    for line, width, colors, lift in ribbons:
        buf = line.buffer(width, cap_style=2, join_style=2)
        if buf.is_empty:
            continue
        for tile in tessellate(buf, 4.0):
            z = ground_z(tile.centroid.x, tile.centroid.y)
            painted.extend(extrude_polygon(tile, 0.08, ox, oy, colors, z + lift))
    for race in raceways:
        dist = 18.0
        while dist < race.length - 8:
            pt = race.interpolate(dist)
            mound = pt.buffer(1.7, resolution=8)
            z = ground_z(pt.x, pt.y)
            painted.extend(extrude_polygon(mound, 0.55, ox, oy, DIRT, z + 0.18))
            dist += 36.0
    return painted


def site_tree_points(
    data: dict[str, Any],
    buildings: list[Polygon],
    roads: list[tuple[LineString, dict[str, str]]],
    paths: list[LineString],
    raceways: list[LineString],
    pitches: list[Polygon],
    occupied: list[tuple[float, float]],
    road_width,
) -> list[tuple[float, float]]:
    frames = site_frames_utm()
    union = site_union_utm()
    union_prep = prep(union)
    blocked = prep(unary_union(buildings).buffer(2.4)) if buildings else None
    path_block = prep(unary_union([p.buffer(1.8) for p in paths + raceways])) if (paths or raceways) else None
    pitch_block = prep(unary_union(pitches).buffer(1.2)) if pitches else None
    from city_detail import city_frame_utm, market_polygons

    markets = market_polygons(data, city_frame_utm())
    market_block = prep(unary_union(markets).buffer(1.2)) if markets else None
    road_block = None
    if roads:
        road_block = prep(
            unary_union(
                [line.buffer(road_width(tags) / 2 + 1.4, cap_style=2, join_style=2) for line, tags in roads]
            )
        )
    woods = [poly for poly, colors in ground_polygons(data) if colors == WOOD]
    wastes = [
        poly
        for poly, colors in ground_polygons(data)
        if colors in (GRASSLAND, HEATH)
    ]
    near_building = prep(unary_union(buildings).buffer(18.0)) if buildings else None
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
        if not union_prep.contains(pt):
            return False
        if blocked is not None and blocked.contains(pt):
            return False
        if path_block is not None and path_block.contains(pt):
            return False
        if pitch_block is not None and pitch_block.contains(pt):
            return False
        if road_block is not None and road_block.contains(pt):
            return False
        if market_block is not None and market_block.contains(pt):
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
            if free(x, y, 4.6):
                points.append((x, y))
                _remember(x, y)

    def fill(poly: Polygon, step: float, gap: float, keep) -> None:
        minx, miny, maxx, maxy = poly.bounds
        x = minx + 3.5
        row = 0
        while x < maxx - 2.5:
            y = miny + 3.5
            col = 0
            while y < maxy - 2.5:
                jx = x + ((int(x * 7 + y * 3) % 9) - 4) * 0.55
                jy = y + ((int(x * 5 + y * 11) % 9) - 4) * 0.55
                if poly.contains(Point(jx, jy)) and keep(jx, jy, row, col) and free(jx, jy, gap):
                    points.append((jx, jy))
                    _remember(jx, jy)
                y += step
                col += 1
            x += step
            row += 1

    for wood in woods:
        fill(wood, 8.2, 6.6, lambda *_: True)
    houses = frames["sony_houses"]
    kysh = frames["kysh"]
    parkova = frames["parkova"]
    for waste in wastes:
        if waste.intersects(parkova):
            fill(
                waste,
                16.5,
                12.4,
                lambda x, y, row, col: ((int(x * 5) + int(y * 7) + row * 3 + col) % 3) != 0,
            )
        else:
            fill(
                waste,
                27.0,
                21.0,
                lambda x, y, row, col: ((int(x * 3) + int(y * 5) + row + col) % 4) == 0,
            )
    for moto in motocross_polygons(data):
        if not moto.intersects(parkova):
            continue
        fill(
            moto,
            18.0,
            13.5,
            lambda x, y, row, col: ((int(x * 3) + int(y * 11) + row + col * 2) % 4) == 0,
        )
    def courtyard(x, y, row, col):
        if near_building is None or not near_building.contains(Point(x, y)):
            return False
        return ((int(x * 2) + int(y * 3) + row + col) % 3) != 0

    fill(houses, 12.5, 9.4, courtyard)
    fill(kysh, 13.0, 10.0, courtyard)
    return points[len(occupied) :]


def parkova_birch_points(
    data: dict[str, Any],
    buildings: list[Polygon],
    roads: list[tuple[LineString, dict[str, str]]],
    raceways: list[LineString],
    occupied: list[tuple[float, float]],
    road_width,
) -> list[tuple[float, float]]:
    frame = site_frames_utm()["parkova"]
    grounds = [
        poly
        for poly, colors in ground_polygons(data)
        if colors in (GRASSLAND, HEATH, WOOD) and poly.intersects(frame)
    ]
    grounds.extend(poly for poly in motocross_polygons(data) if poly.intersects(frame))
    if not grounds:
        return []
    cover = unary_union(grounds).intersection(frame)
    if cover.is_empty:
        return []
    minx, miny, maxx, maxy = cover.bounds
    grove = cover.intersection(box(minx, maxy - (maxy - miny) * 0.38, maxx, maxy))
    if grove.is_empty:
        grove = cover
    cx, cy = grove.centroid.x, grove.centroid.y
    blocked = prep(unary_union(buildings).buffer(2.6)) if buildings else None
    race_block = prep(unary_union([line.buffer(4.2) for line in raceways])) if raceways else None
    road_block = None
    if roads:
        road_block = prep(
            unary_union(
                [line.buffer(road_width(tags) / 2 + 1.6, cap_style=2, join_style=2) for line, tags in roads]
            )
        )
    ready = prep(grove.buffer(-1.2) if not grove.buffer(-1.2).is_empty else grove)
    points: list[tuple[float, float]] = []
    taken = list(occupied)

    def free(x: float, y: float) -> bool:
        pt = Point(x, y)
        if not ready.contains(pt):
            return False
        if blocked is not None and blocked.contains(pt):
            return False
        if race_block is not None and race_block.contains(pt):
            return False
        if road_block is not None and road_block.contains(pt):
            return False
        return all(math.hypot(x - px, y - py) > 3.6 for px, py in taken[-80:])

    step = 4.8
    y = cy - 28.0
    row = 0
    while y <= cy + 28.0:
        x = cx - 32.0 + (2.2 if row % 2 else 0.0)
        while x <= cx + 32.0:
            jx = x + ((int(x * 9 + y * 5) % 11) - 5) * 0.38
            jy = y + ((int(x * 4 + y * 13) % 11) - 5) * 0.38
            if math.hypot(jx - cx, jy - cy) <= 30.0 + ((int(jx + jy) % 5) - 2) and free(jx, jy):
                points.append((jx, jy))
                taken.append((jx, jy))
            x += step
        y += step * 0.9
        row += 1
    return points
