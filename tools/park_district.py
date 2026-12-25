"""Detailed isometric drawing for the Park Peremohy test district."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import linemerge, triangulate, unary_union
from shapely.validation import make_valid

from config import (
    LEVEL_HEIGHT_M,
    PARK_EAST,
    PARK_NORTH,
    PARK_SOUTH,
    PARK_WEST,
    SQUARE_EAST,
    SQUARE_NORTH,
    SQUARE_SOUTH,
    SQUARE_WEST,
    UTM_EPSG,
)
from extrude import extrude_polygon
from iso_math import depth_key, iso_project

ROOT = Path(__file__).resolve().parent.parent
ELEV_PATH = ROOT / "output" / "park_elevation.json"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

PARK_FILL = ("#4f8a4c", "#3f7340", "#345f36")
BED_FILL = ("#6aa35a", "#548a4a", "#44753c")
PATH_FILL = ("#d8c7a2", "#c4b08c", "#b09a78")
HEDGE = ("#3d6e3a", "#325c30", "#284a28")
WINDOW = "#2c3d4d"
WINDOW_FRAME = "#efe6d4"
DOOR = "#5a3a28"
DOOR_FRAME = "#d8c4a4"
SHOP_GLASS = "#4d7388"
SHOP_FRAME = "#f0e6d2"
TRUNK = ("#6b4a2e", "#543824", "#43301e")
CROWN = ("#3f7a3c", "#326430", "#284f28")
CROWN_LIGHT = ("#4f8f48", "#3d7838", "#316430")
BIRCH_TRUNK = ("#e6e0d2", "#cfc8b8", "#b4ad9c")
BIRCH_CROWN = ("#8fbf62", "#74a34e", "#5e8a40")
BIRCH_LIGHT = ("#a8d074", "#8bb85c", "#739c4a")
PINE = ("#2f5a34", "#274c2c", "#1f3e24")
PINE_LIGHT = ("#3d7040", "#326036", "#28502c")
POPLAR = ("#356b38", "#2c5830", "#244828")
POPLAR_LIGHT = ("#457a42", "#386636", "#2e5430")
BUSH = ("#4a7a3e", "#3c6634", "#31542c")
MONUMENT = ("#cfc6b4", "#b3aa98", "#968e7e")
SCULPTURE = ("#d8cfc0", "#b9b0a0", "#9a9284")
FOUNTAIN_RIM = ("#cfc6b4", "#b3aa98", "#968e7e")
FOUNTAIN_WATER = ("#4a8fc7", "#3a7ab0", "#2f6898")
ROTUNDA_WALL = ("#e4d7b8", "#cbb892", "#b09a78")
ROTUNDA_ROOF = ("#8f6a4a", "#75563c", "#5e4530")

PEREMOHY_NAMES = {"Парк Перемоги", "Victory Park", "Парк Победы"}
SQUARE_NAMES = {
    "Михайлівський сквер",
    "Mykhailivskyi Square",
    "Михайловский сквер",
}

STYLES = {
    "house": {
        "wall": ("#d2b48c", "#b8956c", "#9a7b58"),
        "roof": ("#b85a3a", "#9a4630", "#7c3826"),
        "pitched": True,
    },
    "apartments": {
        "wall": ("#c4b39a", "#a8947c", "#8c7a66"),
        "roof": ("#8d8680", "#746e68", "#5e5954"),
        "pitched": False,
    },
    "school": {
        "wall": ("#7ea0c4", "#6589ad", "#4e7194"),
        "roof": ("#2f6f9f", "#275d86", "#1f4c6e"),
        "pitched": False,
    },
    "civic": {
        "wall": ("#e0d3a4", "#c4b688", "#a8986e"),
        "roof": ("#8f6a4a", "#75563c", "#5e4530"),
        "pitched": False,
    },
    "shop": {
        "wall": ("#ddd4c4", "#c2b8a8", "#a69c8c"),
        "roof": ("#7d868c", "#666e74", "#52585e"),
        "pitched": False,
    },
    "industrial": {
        "wall": ("#8a8a90", "#727278", "#5e5e64"),
        "roof": ("#6e6e74", "#58585e", "#46464c"),
        "pitched": False,
    },
    "yes": {
        "wall": ("#b8a088", "#9a8570", "#7d6d5c"),
        "roof": ("#8a7560", "#736250", "#5e5042"),
        "pitched": False,
    },
    "station": {
        "wall": ("#d8c7a4", "#bba888", "#9c8b6e"),
        "roof": ("#6f7d86", "#5b676f", "#4a545b"),
        "pitched": True,
    },
    "ruins": {
        "wall": ("#b7aa98", "#9a8d7c", "#7e7366"),
        "roof": ("#8d8376", "#746c62", "#5e5850"),
        "pitched": False,
    },
}


def park_frame_utm() -> Polygon:
    x0, y0 = _to_utm.transform(PARK_WEST, PARK_SOUTH)
    x1, y1 = _to_utm.transform(PARK_EAST, PARK_NORTH)
    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def square_frame_utm() -> Polygon:
    x0, y0 = _to_utm.transform(SQUARE_WEST, SQUARE_SOUTH)
    x1, y1 = _to_utm.transform(SQUARE_EAST, SQUARE_NORTH)
    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def in_park_district(poly: Polygon, frame: Polygon | None = None) -> bool:
    frame = frame or park_frame_utm()
    return frame.contains(poly.centroid)


def _levels_from_tags(tags: dict[str, str]) -> float | None:
    if "height" in tags:
        raw = tags["height"].replace(",", ".")
        match = re.match(r"^([\d.]+)", raw)
        if match:
            return max(1.0, float(match.group(1)) / LEVEL_HEIGHT_M)
    if "building:levels" in tags:
        try:
            return max(1.0, float(tags["building:levels"].split(";")[0]))
        except ValueError:
            return None
    return None


def building_kind(tags: dict[str, str], poly: Polygon | None = None) -> str:
    from landmark_detail import landmark_kind

    landmark = landmark_kind(tags, poly)
    if landmark:
        return landmark
    building = tags.get("building", "yes")
    amenity = tags.get("amenity", "")
    if building in ("house", "detached", "residential") and building != "residential":
        return "house"
    if building in ("apartments", "dormitory"):
        return "apartments"
    if building == "school" or amenity in ("school", "music_school"):
        return "school"
    if building in ("kindergarten", "college", "university") or amenity in (
        "kindergarten",
        "college",
    ):
        return "civic"
    if building in ("retail", "commercial", "kiosk") or amenity in (
        "bank",
        "cafe",
        "restaurant",
        "post_office",
        "pharmacy",
    ):
        return "shop"
    if building in ("industrial", "warehouse", "manufacture", "garages", "garage"):
        return "industrial" if building != "garage" else "house"
    if building in ("house", "detached", "bungalow"):
        return "house"
    if building == "train_station" or tags.get("railway") == "station":
        return "station"
    if building == "ruins" or tags.get("historic") == "ruins":
        return "ruins"
    return "yes"


def building_height_m(tags: dict[str, str], area_m2: float, poly: Polygon | None = None) -> float:
    from landmark_detail import landmark_height_m, landmark_kind

    landmark = landmark_kind(tags, poly)
    if landmark:
        return landmark_height_m(landmark, tags, area_m2)
    levels = _levels_from_tags(tags)
    if levels is None:
        kind = building_kind(tags, poly)
        if kind == "house" or tags.get("building") in ("garage", "garages"):
            levels = 1
        elif kind == "apartments":
            levels = 4
        elif kind in ("school", "civic", "shop"):
            levels = 3 if area_m2 > 400 else 2
        elif kind == "station":
            levels = 1
        elif kind == "ruins":
            levels = 2
        elif area_m2 < 140:
            levels = 1
        else:
            levels = 2
    return levels * LEVEL_HEIGHT_M


def building_style(tags: dict[str, str], area_m2: float, height_m: float, poly: Polygon | None = None) -> dict[str, Any]:
    from landmark_detail import landmark_kind, landmark_style

    landmark = landmark_kind(tags, poly)
    if landmark:
        return landmark_style(landmark, tags)
    kind = building_kind(tags, poly)
    style = dict(STYLES[kind])
    if kind == "yes" and area_m2 < 180 and height_m <= LEVEL_HEIGHT_M * 2:
        style = dict(STYLES["house"])
    if height_m > LEVEL_HEIGHT_M * 2.5:
        style["pitched"] = False
    return style


class Elevation:
    def __init__(self, path: Path = ELEV_PATH) -> None:
        self.samples: list[tuple[float, float, float]] = []
        self.min_z = 0.0
        if not path.exists():
            return
        data = json.loads(path.read_text(encoding="utf-8"))
        for sample in data.get("samples") or []:
            x, y = _to_utm.transform(sample["lon"], sample["lat"])
            self.samples.append((x, y, float(sample["elev_m"])))
        if self.samples:
            self.min_z = min(z for _x, _y, z in self.samples)

    def raw(self, x: float, y: float) -> float:
        if not self.samples:
            return 0.0
        # Inverse-distance interpolation on the coarse grid.
        num = 0.0
        den = 0.0
        for sx, sy, sz in self.samples:
            d2 = (sx - x) ** 2 + (sy - y) ** 2
            if d2 < 1.0:
                return sz
            w = 1.0 / d2
            num += w * sz
            den += w
        return num / den if den else 0.0

    def ground_z(self, x: float, y: float, frame: Polygon) -> float:
        if not frame.contains(Point(x, y)):
            return 0.0
        rel = max(0.0, self.raw(x, y) - self.min_z)
        # The public grid is coarse and integer-valued. Keep the slope visible
        # without lifting the district into a stepped plateau.
        rel = min(rel * 0.28, 5.0)
        minx, miny, maxx, maxy = frame.bounds
        edge = min(x - minx, maxx - x, y - miny, maxy - y)
        fade = max(0.0, min(1.0, edge / 36.0))
        return rel * fade


def _way_poly(geom: list[dict[str, float]]) -> Polygon | None:
    if len(geom) < 3:
        return None
    ring = [_to_utm.transform(pt["lon"], pt["lat"]) for pt in geom]
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    poly = Polygon(ring)
    if not poly.is_valid:
        poly = make_valid(poly)
    if poly.is_empty:
        return None
    if poly.geom_type == "MultiPolygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    return poly if poly.geom_type == "Polygon" else None


def iter_polys(geom) -> list[Polygon]:
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    if geom.geom_type in ("MultiPolygon", "GeometryCollection"):
        out: list[Polygon] = []
        for part in geom.geoms:
            out.extend(iter_polys(part))
        return out
    return []


def _line_from_geom(geom: list[dict[str, float]]) -> LineString | None:
    if len(geom) < 2:
        return None
    coords = [_to_utm.transform(pt["lon"], pt["lat"]) for pt in geom]
    line = LineString(coords)
    return None if line.is_empty else line


def _assemble_outers(members: list[dict[str, Any]], ways: dict[int, dict[str, Any]]) -> list[Polygon]:
    lines: list[LineString] = []
    for mem in members:
        if mem.get("role") not in ("outer", ""):
            continue
        geom = mem.get("geometry")
        if not geom and mem.get("type") == "way":
            way = ways.get(mem.get("ref"))
            geom = (way or {}).get("geometry")
        line = _line_from_geom(geom or [])
        if line is not None:
            lines.append(line)
    if not lines:
        return []
    merged = linemerge(lines)
    parts = [merged] if merged.geom_type == "LineString" else list(getattr(merged, "geoms", []))
    polys: list[Polygon] = []
    for part in parts:
        coords = list(part.coords)
        if len(coords) < 3:
            continue
        if coords[0] != coords[-1]:
            coords.append(coords[0])
        poly = Polygon(coords)
        if not poly.is_valid:
            poly = make_valid(poly)
        polys.extend(p for p in iter_polys(poly) if p.area > 4)
    return polys


def _park_name(tags: dict[str, str]) -> str:
    return tags.get("name") or tags.get("name:uk") or tags.get("name:en") or ""


def _collect_parks(data: dict[str, Any], names: set[str] | None = None):
    ways = {
        el["id"]: el
        for el in data.get("elements") or []
        if el.get("type") == "way" and el.get("geometry")
    }
    found = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("leisure") != "park":
            continue
        if names is not None and _park_name(tags) not in names:
            continue
        if el.get("type") == "way":
            poly = _way_poly(el.get("geometry") or [])
            if poly is not None:
                found.append(poly)
            continue
        if el.get("type") != "relation":
            continue
        found.extend(_assemble_outers(el.get("members") or [], ways))
    if not found:
        return None
    merged = unary_union(found)
    if merged.is_empty:
        return None
    return merged


def park_polygon(data: dict[str, Any]):
    named = _collect_parks(data, PEREMOHY_NAMES)
    if named is not None:
        return named
    return _collect_parks(data)


def square_polygon(data: dict[str, Any]):
    return _collect_parks(data, SQUARE_NAMES)


def park_features(data: dict[str, Any]) -> list[tuple[str, Any]]:
    ways = {
        el["id"]: el
        for el in data.get("elements") or []
        if el.get("type") == "way" and el.get("geometry")
    }
    found: list[tuple[str, Any]] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("leisure") not in ("park", "garden"):
            continue
        name = _park_name(tags) or f"{el.get('type')}/{el.get('id')}"
        polys: list[Polygon] = []
        if el.get("type") == "way":
            poly = _way_poly(el.get("geometry") or [])
            if poly is not None:
                polys.append(poly)
        elif el.get("type") == "relation":
            polys.extend(_assemble_outers(el.get("members") or [], ways))
        if not polys:
            continue
        merged = unary_union(polys)
        if merged.is_empty:
            continue
        found.append((name, merged))
    return found


def tessellate(geom, step: float = 5.0) -> list[Polygon]:
    tiles: list[Polygon] = []
    for poly in iter_polys(geom):
        minx, miny, maxx, maxy = poly.bounds
        x = math.floor(minx / step) * step
        while x < maxx:
            y = math.floor(miny / step) * step
            while y < maxy:
                cell = box(x, y, x + step, y + step).intersection(poly)
                for piece in iter_polys(cell):
                    if piece.area > 0.15:
                        tiles.append(piece)
                y += step
            x += step
    return tiles


def park_beds(data: dict[str, Any], park) -> list[Polygon]:
    beds: list[Polygon] = []
    if park is None:
        return beds
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("landuse") != "grass":
            continue
        poly = _way_poly(el.get("geometry") or [])
        if poly is None or not poly.intersects(park):
            continue
        clipped = poly.intersection(park)
        beds.extend(p for p in iter_polys(clipped) if p.area > 4)
    return beds


def park_paths(data: dict[str, Any], park: Polygon | None) -> list[LineString]:
    paths: list[LineString] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("highway") not in ("footway", "path", "steps", "pedestrian"):
            continue
        if tags.get("highway") == "pedestrian" and tags.get("area") == "yes":
            continue
        geom = el.get("geometry") or []
        coords = [_to_utm.transform(pt["lon"], pt["lat"]) for pt in geom]
        if len(coords) < 2:
            continue
        line = LineString(coords)
        if park is None or not line.intersects(park.buffer(6)):
            continue
        clipped = line.intersection(park.buffer(4))
        if clipped.is_empty:
            continue
        if clipped.geom_type == "LineString":
            paths.append(clipped)
        elif clipped.geom_type == "MultiLineString":
            paths.extend(part for part in clipped.geoms if part.length > 2)
    return paths


def park_plazas(data: dict[str, Any], park) -> list[Polygon]:
    plazas: list[Polygon] = []
    if park is None:
        return plazas
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way":
            continue
        if tags.get("highway") != "pedestrian" or tags.get("area") != "yes":
            continue
        poly = _way_poly(el.get("geometry") or [])
        if poly is None or not poly.intersects(park):
            continue
        clipped = poly.intersection(park.buffer(2))
        plazas.extend(p for p in iter_polys(clipped) if p.area > 4)
    return plazas


def fountain_polygons(data: dict[str, Any], park) -> list[Polygon]:
    found: list[Polygon] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("amenity") != "fountain":
            continue
        if el.get("type") == "way":
            poly = _way_poly(el.get("geometry") or [])
            if poly is None:
                continue
            if park is None or poly.intersects(park.buffer(8)):
                found.append(poly)
        elif el.get("type") == "node" and "lat" in el:
            x, y = _to_utm.transform(el["lon"], el["lat"])
            pt = Point(x, y)
            if park is None or park.buffer(8).contains(pt):
                found.append(pt.buffer(3.2, resolution=10))
    return found


def tree_points(
    data: dict[str, Any],
    park,
    buildings: list[Polygon],
    paths: list[LineString] | None = None,
    frame: Polygon | None = None,
    fill_step: float = 8.5,
    fill_gap: float = 7.2,
) -> list[tuple[float, float]]:
    blocked = unary_union(buildings) if buildings else None
    path_block = unary_union([p.buffer(1.7) for p in paths]) if paths else None
    frame = frame or park_frame_utm()
    points: list[tuple[float, float]] = []

    def free(x: float, y: float, gap: float) -> bool:
        pt = Point(x, y)
        if not frame.contains(pt):
            return False
        if blocked is not None and blocked.buffer(2.4).contains(pt):
            return False
        if path_block is not None and path_block.contains(pt):
            return False
        return all(math.hypot(x - px, y - py) > gap for px, py in points)

    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("natural") != "tree":
            continue
        candidates: list[tuple[float, float]] = []
        if el.get("type") == "node" and "lat" in el:
            candidates.append(_to_utm.transform(el["lon"], el["lat"]))
        elif el.get("geometry"):
            for pt in el["geometry"]:
                candidates.append(_to_utm.transform(pt["lon"], pt["lat"]))
        for x, y in candidates:
            if free(x, y, 4.5):
                points.append((x, y))

    if park is not None:
        minx, miny, maxx, maxy = park.bounds
        x = minx + 4
        row = 0
        while x < maxx - 3:
            y = miny + 4
            col = 0
            while y < maxy - 3:
                jx = x + (1.6 if (row + col) % 2 else -1.1)
                jy = y + (1.3 if col % 2 else -1.4)
                pt = Point(jx, jy)
                if park.contains(pt) and free(jx, jy, fill_gap):
                    points.append((jx, jy))
                y += fill_step
                col += 1
            x += fill_step
            row += 1
    return points


def monument_points(data: dict[str, Any], park) -> list[tuple[float, float]]:
    found: list[tuple[float, float]] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("historic") not in ("monument", "memorial"):
            continue
        if el.get("type") == "node" and "lat" in el:
            x, y = _to_utm.transform(el["lon"], el["lat"])
            if park is None or park.buffer(12).contains(Point(x, y)):
                found.append((x, y))
    return found


def sculpture_points(data: dict[str, Any], park) -> list[tuple[float, float]]:
    found: list[tuple[float, float]] = []
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("tourism") != "artwork":
            continue
        if el.get("type") == "node" and "lat" in el:
            x, y = _to_utm.transform(el["lon"], el["lat"])
            if park is None or park.buffer(8).contains(Point(x, y)):
                found.append((x, y))
    return found


def _roof_faces(
    poly: Polygon,
    wall_h: float,
    base_z: float,
    ox: float,
    oy: float,
    roof: tuple[str, str, str],
    pitched: bool,
) -> list[tuple[float, str, tuple]]:
    if pitched and poly.area <= 420:
        return _pitched_roof_faces(poly, wall_h, base_z, ox, oy, roof)
    return extrude_polygon(poly, 0.4, ox, oy, roof, base_z + wall_h)


def _ridge_axis(poly: Polygon) -> tuple[LineString, float]:
    rect = poly.minimum_rotated_rectangle
    coords = list(rect.exterior.coords)
    p0, p1, p2, p3 = coords[0], coords[1], coords[2], coords[3]
    d01 = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    d12 = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if d01 >= d12:
        start = ((p0[0] + p3[0]) / 2, (p0[1] + p3[1]) / 2)
        end = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
        half_w = max(d12 / 2, 0.8)
    else:
        start = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
        end = ((p3[0] + p2[0]) / 2, (p3[1] + p2[1]) / 2)
        half_w = max(d01 / 2, 0.8)
    return LineString([start, end]), half_w


def _pitched_roof_faces(
    poly: Polygon,
    wall_h: float,
    base_z: float,
    ox: float,
    oy: float,
    roof: tuple[str, str, str],
) -> list[tuple[float, str, tuple]]:
    ridge, half_w = _ridge_axis(poly)
    roof_h = 1.85
    top_c, right_c, left_c = roof

    def roof_z(x: float, y: float) -> float:
        dist = Point(x, y).distance(ridge)
        t = min(1.0, dist / half_w)
        return base_z + wall_h + roof_h * (1.0 - t)

    faces: list[tuple[float, str, tuple]] = []
    ring = list(poly.exterior.coords)
    if ring[0] == ring[-1]:
        ring = ring[:-1]
    for i, (x0, y0) in enumerate(ring):
        x1, y1 = ring[(i + 1) % len(ring)]
        z0 = roof_z(x0, y0)
        z1 = roof_z(x1, y1)
        wall_top = base_z + wall_h
        if max(z0, z1) - wall_top < 0.08:
            continue
        dx, dy = x1 - x0, y1 - y0
        side = left_c if dx + dy >= 0 else right_c
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        faces.append(
            (
                depth_key(mx, my, (wall_top + (z0 + z1) / 2) / 2),
                side,
                (
                    iso_project(x0, y0, wall_top, ox, oy),
                    iso_project(x1, y1, wall_top, ox, oy),
                    iso_project(x1, y1, z1, ox, oy),
                    iso_project(x0, y0, z0, ox, oy),
                ),
            )
        )

    for tri in triangulate(poly):
        if tri.geom_type != "Polygon" or tri.is_empty:
            continue
        if not poly.covers(tri.representative_point()):
            continue
        coords = list(tri.exterior.coords)
        if coords[0] == coords[-1]:
            coords = coords[:-1]
        if len(coords) < 3:
            continue
        top_pts = tuple(iso_project(x, y, roof_z(x, y), ox, oy) for x, y in coords)
        mx = sum(p[0] for p in coords) / len(coords)
        my = sum(p[1] for p in coords) / len(coords)
        mz = sum(roof_z(x, y) for x, y in coords) / len(coords)
        faces.append((depth_key(mx, my, mz) + 0.15, top_c, top_pts))
    return faces


def _ccw_ring(poly: Polygon) -> list[tuple[float, float]]:
    ring = list(poly.exterior.coords)
    if ring[0] == ring[-1]:
        ring = ring[:-1]
    if not poly.exterior.is_ccw:
        ring = list(reversed(ring))
    return ring


def _ring_points(coords) -> list[tuple[float, float]]:
    ring = list(coords)
    if ring and ring[0] == ring[-1]:
        ring = ring[:-1]
    return ring


def _screen_quad(x0: float, y0: float, x1: float, y1: float) -> Polygon | None:
    pts = (
        iso_project(x0, y0, 0.2, 0.0, 0.0),
        iso_project(x1, y1, 0.2, 0.0, 0.0),
        iso_project(x1, y1, 8.0, 0.0, 0.0),
        iso_project(x0, y0, 8.0, 0.0, 0.0),
    )
    quad = Polygon(pts)
    if quad.is_empty or quad.area < 4.0:
        return None
    return quad


def _wall_samples(quad: Polygon) -> list[Point]:
    minx, miny, maxx, maxy = quad.bounds
    samples = [quad.representative_point()]
    for fx in (0.28, 0.5, 0.72):
        for fy in (0.28, 0.5, 0.72):
            pt = Point(minx + (maxx - minx) * fx, miny + (maxy - miny) * fy)
            if quad.covers(pt):
                samples.append(pt)
    return samples


def _facade_edges(
    poly: Polygon,
    min_length: float = 0.0,
) -> list[tuple[float, float, float, float, float, float, float, float, float]]:
    if poly.is_empty:
        return []
    if poly.geom_type == "MultiPolygon":
        found: list[tuple[float, float, float, float, float, float, float, float, float]] = []
        for part in poly.geoms:
            found.extend(_facade_edges(part, min_length))
        return found
    if poly.geom_type != "Polygon":
        return []

    walls: list[tuple[float, float, float, float, float, float, float, float, float, float, Polygon | None]] = []
    for ring_geom in (poly.exterior, *poly.interiors):
        ring = _ring_points(ring_geom.coords)
        if len(ring) < 3:
            continue
        count = len(ring)
        for i in range(count):
            x0, y0 = ring[i]
            x1, y1 = ring[(i + 1) % count]
            dx, dy = x1 - x0, y1 - y0
            length = math.hypot(dx, dy)
            if length < 0.4:
                continue
            ux, uy = dx / length, dy / length
            nx, ny = uy, -ux
            mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            probe = Point(mx + nx * 0.35, my + ny * 0.35)
            if poly.covers(probe):
                nx, ny = -nx, -ny
                ux, uy = -ux, -uy
                x0, y0, x1, y1 = x1, y1, x0, y0
                mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            walls.append(
                (x0, y0, x1, y1, ux, uy, nx, ny, length, depth_key(mx, my, 4.0), _screen_quad(x0, y0, x1, y1))
            )

    roof_ring = [iso_project(x, y, 8.0, 0.0, 0.0) for x, y in poly.exterior.coords]
    roof_holes = [
        [iso_project(x, y, 8.0, 0.0, 0.0) for x, y in hole.coords]
        for hole in poly.interiors
    ]
    roof = Polygon(roof_ring, roof_holes)
    if not roof.is_valid:
        roof = roof.buffer(0)
    roof_pt = poly.representative_point()
    roof_key = depth_key(roof_pt.x, roof_pt.y, 8.0)

    found = []
    for x0, y0, x1, y1, ux, uy, nx, ny, length, key, quad in walls:
        if length < min_length or quad is None:
            continue
        samples = _wall_samples(quad)
        open_samples = 0
        for sample in samples:
            covered = bool(roof_key > key + 0.05 and roof.covers(sample))
            if not covered:
                for _ox0, _oy0, _ox1, _oy1, _ux, _uy, _nx, _ny, _length, other_key, other in walls:
                    if other is None or other_key <= key + 0.05:
                        continue
                    if other.covers(sample):
                        covered = True
                        break
            if not covered:
                open_samples += 1
        if open_samples >= max(1, len(samples) // 3):
            found.append((x0, y0, x1, y1, ux, uy, nx, ny, length))
    return found


def _facade_quad(
    cx: float,
    cy: float,
    ux: float,
    uy: float,
    nx: float,
    ny: float,
    hw: float,
    z0: float,
    z1: float,
    ox: float,
    oy: float,
    outset: float,
) -> tuple[tuple[float, float], ...]:
    ax, ay = cx - ux * hw + nx * outset, cy - uy * hw + ny * outset
    bx, by = cx + ux * hw + nx * outset, cy + uy * hw + ny * outset
    return (
        iso_project(ax, ay, z0, ox, oy),
        iso_project(bx, by, z0, ox, oy),
        iso_project(bx, by, z1, ox, oy),
        iso_project(ax, ay, z1, ox, oy),
    )


def _opening_faces(
    cx: float,
    cy: float,
    ux: float,
    uy: float,
    nx: float,
    ny: float,
    hw: float,
    z0: float,
    z1: float,
    ox: float,
    oy: float,
    frame: str,
    glass: str,
    depth: float,
    anchor: tuple[float, float] | None = None,
) -> list[tuple[float, str, tuple]]:
    # Sort with the parent wall. A long wall is painted from its midpoint, so
    # windows keyed only by their own position get covered on the far half.
    ax, ay = anchor if anchor is not None else (cx, cy)
    return [
        (
            depth_key(ax, ay, (z0 + z1) / 2) + depth,
            frame,
            _facade_quad(cx, cy, ux, uy, nx, ny, hw + 0.14, z0 - 0.1, z1 + 0.1, ox, oy, 0.07),
        ),
        (
            depth_key(ax, ay, (z0 + z1) / 2) + depth + 0.04,
            glass,
            _facade_quad(cx, cy, ux, uy, nx, ny, hw, z0, z1, ox, oy, 0.11),
        ),
    ]


def _window_faces(
    poly: Polygon,
    wall_h: float,
    base_z: float,
    ox: float,
    oy: float,
    kind: str = "yes",
) -> list[tuple[float, str, tuple]]:
    faces: list[tuple[float, str, tuple]] = []
    floors = max(1, int(round(wall_h / LEVEL_HEIGHT_M)))
    church = kind == "church"
    shop = kind == "shop"
    spacing = 2.7 if kind == "apartments" else 3.4 if church else 3.0
    win_hw = 0.38 if church else 0.58 if kind == "apartments" else 0.64
    min_edge = max(1.55, win_hw * 2.0 + 0.35)
    edges = _facade_edges(poly, min_edge)
    door_edge = None
    best = 0.0
    for i, edge in enumerate(edges):
        length = edge[8]
        if length < 4.2:
            continue
        if length > best:
            best = length
            door_edge = i
    for i, (x0, y0, x1, y1, ux, uy, nx, ny, length) in enumerate(edges):
        dx, dy = x1 - x0, y1 - y0
        anchor = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
        if door_edge == i:
            cx = x0 + dx * 0.5
            cy = y0 + dy * 0.5
            door_hw = 0.72 if shop or kind in ("apartments", "school", "civic") else 0.58
            faces.extend(
                _opening_faces(
                    cx,
                    cy,
                    ux,
                    uy,
                    nx,
                    ny,
                    door_hw,
                    base_z + 0.12,
                    base_z + (2.35 if shop else 2.15),
                    ox,
                    oy,
                    DOOR_FRAME,
                    DOOR,
                    0.45,
                    anchor,
                )
            )
        if shop:
            cx = x0 + dx * 0.5
            cy = y0 + dy * 0.5
            shop_hw = min(length * 0.36, 3.4)
            if door_edge == i:
                shop_hw = min(length * 0.22, 2.2)
                shift = min(length * 0.28, 2.4)
                for side in (-1.0, 1.0):
                    sx = cx + ux * side * shift
                    sy = cy + uy * side * shift
                    faces.extend(
                        _opening_faces(
                            sx,
                            sy,
                            ux,
                            uy,
                            nx,
                            ny,
                            shop_hw,
                            base_z + 0.55,
                            base_z + 2.35,
                            ox,
                            oy,
                            SHOP_FRAME,
                            SHOP_GLASS,
                            0.42,
                            anchor,
                        )
                    )
            else:
                faces.extend(
                    _opening_faces(
                        cx,
                        cy,
                        ux,
                        uy,
                        nx,
                        ny,
                        shop_hw,
                        base_z + 0.55,
                        base_z + 2.35,
                        ox,
                        oy,
                        SHOP_FRAME,
                        SHOP_GLASS,
                        0.42,
                        anchor,
                    )
                )
        count = max(1, int(length // spacing))
        for floor in range(floors):
            if shop and floor == 0:
                continue
            z0 = base_z + (1.35 if church else 1.05) + floor * LEVEL_HEIGHT_M
            z1 = z0 + (2.15 if church else 1.45)
            if z1 > base_z + wall_h - 0.28:
                continue
            for k in range(count):
                t = (k + 0.5) / count
                if door_edge == i and floor == 0 and abs(t - 0.5) < 0.2:
                    continue
                cx = x0 + dx * t
                cy = y0 + dy * t
                faces.extend(
                    _opening_faces(
                        cx,
                        cy,
                        ux,
                        uy,
                        nx,
                        ny,
                        win_hw,
                        z0,
                        z1,
                        ox,
                        oy,
                        WINDOW_FRAME,
                        WINDOW,
                        0.4,
                        anchor,
                    )
                )
    return faces


def draw_building(
    poly: Polygon,
    tags: dict[str, str],
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    from landmark_detail import draw_landmark, landmark_kind

    if landmark_kind(tags, poly):
        return draw_landmark(poly, tags, base_z, ox, oy)
    height = building_height_m(tags, poly.area, poly)
    style = building_style(tags, poly.area, height, poly)
    faces = extrude_polygon(poly, height, ox, oy, style["wall"], base_z)
    kind = building_kind(tags, poly)
    if kind != "ruins":
        faces.extend(_window_faces(poly, height, base_z, ox, oy, kind))
        faces.extend(_roof_faces(poly, height, base_z, ox, oy, style["roof"], style["pitched"]))
    return faces


def draw_church_openings(
    poly: Polygon,
    wall_h: float,
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    return _window_faces(poly, wall_h, base_z, ox, oy, "church")


def _tree_hash(x: float, y: float, salt: int = 0) -> float:
    n = (int(x * 100) * 374761393 + int(y * 100) * 668265263 + salt * 1442695041) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFFFF) / 4294967296.0


def tree_kind(x: float, y: float, kind: str | None = None) -> str:
    if kind:
        return kind
    roll = _tree_hash(x, y, 3)
    if roll < 0.18:
        return "pine"
    if roll < 0.34:
        return "poplar"
    if roll < 0.46:
        return "birch"
    if roll < 0.58:
        return "bush"
    return "oak"


def tree_plan_style(x: float, y: float, kind: str | None = None) -> tuple[float, str]:
    name = tree_kind(x, y, kind)
    scale = 0.82 + _tree_hash(x, y, 7) * 0.42
    if name == "pine":
        return 1.85 * scale, "#2f5a34"
    if name == "poplar":
        return 1.45 * scale, "#356b38"
    if name == "birch":
        return 1.95 * scale, "#8fbf62"
    if name == "bush":
        return 1.55 * scale, "#4a7a3e"
    return 2.25 * scale, "#3f7a3c"


def _draw_bare_tree(
    x: float,
    y: float,
    base_z: float,
    ox: float,
    oy: float,
    name: str,
    scale: float,
    lean_x: float,
    lean_y: float,
) -> list[tuple[float, str, tuple]]:
    from season import BARE

    if name == "bush":
        trunk = Point(x, y).buffer(0.16 * scale, resolution=5)
        faces = extrude_polygon(trunk, 0.55 * scale, ox, oy, TRUNK, base_z)
        twigs = ((0.48, 0.08), (-0.38, 0.32), (0.12, -0.46), (-0.22, -0.18))
        for dx, dy in twigs:
            twig = Point(x + dx * scale, y + dy * scale).buffer(0.11 * scale, resolution=5)
            faces.extend(extrude_polygon(twig, 0.42 * scale, ox, oy, BARE, base_z + 0.38 * scale))
        return faces
    trunk_h = 3.5 * scale if name == "poplar" else 2.9 * scale if name == "birch" else 2.7 * scale
    trunk_r = 0.2 * scale if name == "birch" else 0.26 * scale
    trunk_colors = BIRCH_TRUNK if name == "birch" else TRUNK
    faces = extrude_polygon(Point(x, y).buffer(trunk_r, resolution=6), trunk_h, ox, oy, trunk_colors, base_z)
    if name == "poplar":
        offsets = (
            (0.32, 0.08, 0.48),
            (-0.28, 0.22, 0.58),
            (0.14, -0.32, 0.7),
            (-0.18, -0.12, 0.82),
            (0.08, 0.18, 0.93),
        )
    else:
        offsets = (
            (0.92, 0.12, 0.52),
            (-0.78, 0.38, 0.6),
            (0.18, -0.88, 0.68),
            (-0.32, -0.52, 0.76),
            (0.52, 0.68, 0.84),
            (lean_x, lean_y, 0.94),
        )
    for dx, dy, lift in offsets:
        twig = Point(x + dx * scale + lean_x * 0.25, y + dy * scale + lean_y * 0.25).buffer(
            0.15 * scale, resolution=5
        )
        faces.extend(extrude_polygon(twig, 0.38 * scale, ox, oy, BARE, base_z + trunk_h * lift))
    return faces


def draw_tree(
    x: float,
    y: float,
    base_z: float,
    ox: float,
    oy: float,
    kind: str | None = None,
) -> list[tuple[float, str, tuple]]:
    name = tree_kind(x, y, kind)
    scale = 0.82 + _tree_hash(x, y, 7) * 0.42
    lean_x = (_tree_hash(x, y, 11) - 0.5) * 0.7
    lean_y = (_tree_hash(x, y, 13) - 0.5) * 0.7
    from season import is_winter

    if is_winter() and name != "pine":
        return _draw_bare_tree(x, y, base_z, ox, oy, name, scale, lean_x, lean_y)
    if name == "pine":
        trunk = Point(x, y).buffer(0.26 * scale, resolution=6)
        faces = extrude_polygon(trunk, 1.5 * scale, ox, oy, TRUNK, base_z)
        layers = (
            (1.95 * scale, 1.55 * scale, 1.15 * scale, PINE),
            (1.45 * scale, 1.45 * scale, 2.45 * scale, PINE_LIGHT),
            (0.92 * scale, 1.35 * scale, 3.65 * scale, PINE),
        )
        for radius, height, lift, colors in layers:
            faces.extend(
                extrude_polygon(Point(x + lean_x * 0.2, y + lean_y * 0.2).buffer(radius, resolution=8), height, ox, oy, colors, base_z + lift)
            )
        return faces
    if name == "poplar":
        trunk = Point(x, y).buffer(0.24 * scale, resolution=6)
        crown = Point(x + lean_x * 0.15, y + lean_y * 0.15).buffer(1.15 * scale, resolution=8)
        crown_top = Point(x + lean_x * 0.25, y + lean_y * 0.25).buffer(0.72 * scale, resolution=8)
        faces = extrude_polygon(trunk, 3.1 * scale, ox, oy, TRUNK, base_z)
        faces.extend(extrude_polygon(crown, 3.3 * scale, ox, oy, POPLAR, base_z + 2.2 * scale))
        faces.extend(extrude_polygon(crown_top, 1.7 * scale, ox, oy, POPLAR_LIGHT, base_z + 4.8 * scale))
        return faces
    if name == "birch":
        trunk = Point(x, y).buffer(0.22 * scale, resolution=6)
        crown = Point(x + lean_x, y + lean_y).buffer(1.85 * scale, resolution=8)
        crown_top = Point(x + lean_x * 1.2, y + lean_y * 1.2).buffer(1.15 * scale, resolution=8)
        faces = extrude_polygon(trunk, 2.6 * scale, ox, oy, BIRCH_TRUNK, base_z)
        faces.extend(extrude_polygon(crown, 2.1 * scale, ox, oy, BIRCH_CROWN, base_z + 2.2 * scale))
        faces.extend(extrude_polygon(crown_top, 1.35 * scale, ox, oy, BIRCH_LIGHT, base_z + 3.8 * scale))
        return faces
    if name == "bush":
        crown = Point(x + lean_x * 0.4, y + lean_y * 0.4).buffer(1.55 * scale, resolution=8)
        crown_top = Point(x + lean_x, y + lean_y).buffer(0.95 * scale, resolution=8)
        faces = extrude_polygon(crown, 1.35 * scale, ox, oy, BUSH, base_z + 0.15)
        faces.extend(extrude_polygon(crown_top, 0.85 * scale, ox, oy, CROWN_LIGHT, base_z + 1.15 * scale))
        return faces
    trunk = Point(x, y).buffer(0.32 * scale, resolution=6)
    crown = Point(x + lean_x, y + lean_y).buffer(2.35 * scale, resolution=8)
    crown_top = Point(x + lean_x + 0.25, y + lean_y - 0.15).buffer(1.45 * scale, resolution=8)
    faces = extrude_polygon(trunk, 2.0 * scale, ox, oy, TRUNK, base_z)
    faces.extend(extrude_polygon(crown, 2.3 * scale, ox, oy, CROWN, base_z + 1.7 * scale))
    faces.extend(extrude_polygon(crown_top, 1.5 * scale, ox, oy, CROWN_LIGHT, base_z + 3.3 * scale))
    return faces


def draw_monument(x: float, y: float, base_z: float, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    base = Point(x, y).buffer(1.6, resolution=8)
    shaft = Point(x, y).buffer(0.55, resolution=6)
    faces = extrude_polygon(base, 0.7, ox, oy, MONUMENT, base_z)
    faces.extend(extrude_polygon(shaft, 4.2, ox, oy, MONUMENT, base_z + 0.7))
    return faces


def draw_sculpture(x: float, y: float, base_z: float, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    base = Point(x, y).buffer(0.9, resolution=8)
    body = Point(x, y).buffer(0.45, resolution=6)
    faces = extrude_polygon(base, 0.35, ox, oy, SCULPTURE, base_z)
    faces.extend(extrude_polygon(body, 1.6, ox, oy, SCULPTURE, base_z + 0.35))
    return faces


def draw_fountain(poly: Polygon, base_z: float, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    rim = poly.buffer(0.45, resolution=10)
    water = poly.buffer(-0.35, resolution=10)
    if water.is_empty:
        water = poly
    faces = extrude_polygon(rim, 0.38, ox, oy, FOUNTAIN_RIM, base_z)
    faces.extend(extrude_polygon(water, 0.18, ox, oy, FOUNTAIN_WATER, base_z + 0.12))
    jet = poly.centroid.buffer(0.45, resolution=8)
    faces.extend(extrude_polygon(jet, 1.15, ox, oy, FOUNTAIN_WATER, base_z + 0.28))
    return faces


def draw_rotunda(poly: Polygon, base_z: float, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    cx, cy = poly.centroid.x, poly.centroid.y
    radius = max(2.4, (poly.area / math.pi) ** 0.5)
    deck = Point(cx, cy).buffer(radius + 0.35, resolution=12)
    columns = Point(cx, cy).buffer(radius * 0.72, resolution=10)
    roof = Point(cx, cy).buffer(radius + 0.7, resolution=12)
    faces = extrude_polygon(deck, 0.35, ox, oy, ROTUNDA_WALL, base_z)
    faces.extend(extrude_polygon(columns, 2.6, ox, oy, ROTUNDA_WALL, base_z + 0.35))
    faces.extend(extrude_polygon(roof, 0.55, ox, oy, ROTUNDA_ROOF, base_z + 2.95))
    cap = Point(cx, cy).buffer(radius * 0.38, resolution=10)
    faces.extend(extrude_polygon(cap, 0.7, ox, oy, ROTUNDA_ROOF, base_z + 3.5))
    return faces


def draw_hedge(park, ox: float, oy: float, ground_z) -> list[tuple[float, str, tuple]]:
    faces: list[tuple[float, str, tuple]] = []
    for poly in iter_polys(park):
        ring = LineString(poly.exterior.coords)
        hedge = ring.buffer(0.55, cap_style=2, join_style=2)
        for tile in tessellate(hedge, 6.0):
            z = ground_z(tile.centroid.x, tile.centroid.y)
            faces.extend(extrude_polygon(tile, 0.55, ox, oy, HEDGE, z))
    return faces


def district_ground_faces(
    frame: Polygon,
    elevation: Elevation,
    ox: float,
    oy: float,
    step: float = 8.0,
) -> list[tuple[float, str, tuple]]:
    faces: list[tuple[float, str, tuple]] = []
    minx, miny, maxx, maxy = frame.bounds
    from season import SNOW, is_winter

    grass = SNOW if is_winter() else ("#5a8f55", "#4a7a48", "#3d6a3c")
    x = minx
    while x < maxx:
        y = miny
        while y < maxy:
            cell = box(x, y, min(x + step, maxx), min(y + step, maxy))
            cx, cy = cell.centroid.x, cell.centroid.y
            z = elevation.ground_z(cx, cy, frame)
            if z >= 0.25:
                faces.extend(extrude_polygon(cell, 0.22, ox, oy, grass, z))
            y += step
        x += step
    return faces
