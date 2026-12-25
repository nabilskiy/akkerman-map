#!/usr/bin/env python3
"""Render OSM data as a blocky isometric PNG."""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw
from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.prepared import prep

import config
from config import (
    BBOX_EAST,
    BBOX_NORTH,
    BBOX_WEST,
    BBOX_SOUTH,
    CELL_M,
    DEFAULT_LEVELS,
    LEVEL_HEIGHT_M,
    UTM_EPSG,
)
from extrude import extrude_polygon
from fortress_detail import (
    PATH_FILL as FORT_PATH_FILL,
    draw_battlements,
    draw_citadel,
    draw_courtyard_building,
    draw_minaret,
    draw_moat,
    draw_tower,
    fortress_courtyards,
    fortress_mass,
    fortress_paths,
    fortress_streets_frame_utm,
    fortress_tree_points,
    in_fortress_streets,
    overlaps_fortress,
)
from cemetery_detail import cemetery_features, draw_cemetery
from tyra_excavation import blocks_tyra_tree, draw_tyra, tyra_site, tyra_tree_points
from wood_detail import WOOD_FILL, clip_woods, wood_polygons, wood_tree_points
from city_detail import (
    BALLAST,
    MARKET,
    PIER,
    PLATFORM,
    RAIL as RAILWAY_RAIL,
    STALL,
    city_frame_utm,
    city_tree_points,
    draw_ruins,
    market_polygons,
    market_stalls,
    pier_polygons,
    platform_polygons,
    rail_polygons as railway_rail_polygons,
    railway_lines,
)
from church_stadium import (
    draw_church,
    draw_stadium_entrance,
    draw_stadium_grounds,
    draw_stand,
    draw_venue_stand,
    extra_worship_buildings,
    is_stand_tags,
    is_worship_tags,
    stadium_entrance,
    stadium_pitches,
    stadium_polygons,
    stadium_tracks,
    stadium_venue_stands,
)
from west_water import (
    clip_wetlands,
    draw_pond_shores,
    draw_reed,
    draw_wetlands,
    linear_water_polygons,
    pond_shores,
    reed_points,
    wetland_polygons,
)
from school_detail import (
    draw_school_grounds,
    extra_school_buildings,
    is_school_building,
    school_campuses,
    school_host_buildings,
    school_paths,
    school_pitches,
    school_playgrounds,
    school_tracks,
    school_yards,
)
from site_detail import (
    SiteElevation,
    clip_grounds,
    clip_water,
    draw_site_grounds,
    ground_polygons,
    motocross_lines,
    motocross_polygons,
    site_paths,
    site_pitches,
    site_playgrounds,
    site_tracks,
    parkova_birch_points,
    site_tree_points,
)
from fortress_geom import (
    FORTRESS_PALETTE,
    FortressPart,
    build_fortress_parts,
    render_topdown_check,
)
from iso_math import iso_project
from season import SHORE_SNOW, SNOW, apply_winter, is_winter, set_season
from liman_geom import LIMAN_RELATION_ID, clip_geom, iter_polygons, liman_polygon, shore_band
from park_district import (
    BED_FILL,
    HEDGE,
    PATH_FILL,
    PARK_FILL,
    PEREMOHY_NAMES,
    Elevation,
    draw_building,
    draw_fountain,
    draw_hedge,
    draw_monument,
    draw_rotunda,
    draw_sculpture,
    draw_tree,
    fountain_polygons,
    in_park_district,
    iter_polys,
    monument_points,
    park_beds,
    park_features,
    park_frame_utm,
    park_paths,
    park_plazas,
    park_polygon,
    sculpture_points,
    square_frame_utm,
    square_polygon,
    tessellate,
    tree_points,
)

ROOT = Path(__file__).resolve().parent.parent
FORT_ELEV_PATH = ROOT / "output" / "fortress_elevation.json"
OSM_PATH = ROOT / "output" / "osm.json"
OUT_PATH = ROOT / "output" / "akkerman-modern.png"
META_PATH = ROOT / "output" / "akkerman-modern.json"
CHECK_PATH = ROOT / "output" / "akkerman-fortress-check.png"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

PALETTE = {
    "grass": ("#5a8f55", "#4a7a48", "#3d6a3c"),
    "road": ("#6a6a72", "#55555c", "#48484f"),
    "water": ("#4a8fc7", "#3a7ab0", "#2f6898"),
    "building": ("#b8a088", "#9a8570", "#7d6d5c"),
    "industrial": ("#8a8a90", "#727278", "#5e5e64"),
    "tram": ("#c43c2c", "#a33024", "#86281e"),
    "shore": ("#c2b48a", "#a89870", "#8d7e5c"),
    "rail": ("#4a453e", "#3a3630", "#2c2924"),
}

RAIL_GAUGE_M = 1.524
RAIL_WIDTH_M = 0.18
SLEEPER = ("#8a6a42", "#735832", "#5e4728")


def _rgb(color: str) -> tuple[int, int, int]:
    raw = color.lstrip("#")
    return int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)


def _mask_iso_poly(
    mask_draw: ImageDraw.ImageDraw,
    poly: Polygon,
    project,
    xs: list[float],
    ys: list[float],
) -> None:
    def ring_pts(coords) -> list[tuple[float, float]]:
        pts = []
        for x, y in coords:
            px, py = project(x, y)
            pts.append((px, py))
            xs.append(px)
            ys.append(py)
        return pts

    exterior = ring_pts(poly.exterior.coords)
    if len(exterior) < 3:
        return
    mask_draw.polygon(exterior, fill=255)
    for hole in poly.interiors:
        hole_pts = ring_pts(hole.coords)
        if len(hole_pts) >= 3:
            mask_draw.polygon(hole_pts, fill=0)


def restore_park_paths(
    img: Image.Image,
    paths: list[LineString],
    park,
    ox: float,
    oy: float,
    min_sx: float,
    min_sy: float,
    margin: int,
    elevation: Elevation,
    district: Polygon,
) -> None:
    """Repaint path pixels that park tiles covered during depth sorting."""
    if park is None or not paths:
        return
    replaceable = {
        _rgb(color)
        for palette in (PARK_FILL, BED_FILL, HEDGE, PATH_FILL)
        for color in palette
    }
    path_rgb = _rgb(PATH_FILL[0])
    mask = Image.new("L", img.size, 0)
    mask_draw = ImageDraw.Draw(mask)
    xs: list[float] = []
    ys: list[float] = []
    for path in paths:
        buf = path.buffer(1.25, cap_style=2, join_style=2)
        for poly in iter_polys(buf):
            def project(x: float, y: float, _poly=poly) -> tuple[float, float]:
                z = elevation.ground_z(x, y, district) + 0.28
                sx, sy = iso_project(x, y, z, ox, oy)
                return sx - min_sx + margin, sy - min_sy + margin

            _mask_iso_poly(mask_draw, poly, project, xs, ys)
    if not xs:
        return
    x0 = max(0, int(min(xs)) - 2)
    y0 = max(0, int(min(ys)) - 2)
    x1 = min(img.size[0], int(max(xs)) + 3)
    y1 = min(img.size[1], int(max(ys)) + 3)
    pix = img.load()
    mpix = mask.load()
    for y in range(y0, y1):
        for x in range(x0, x1):
            if mpix[x, y] and pix[x, y] in replaceable:
                pix[x, y] = path_rgb


def restore_fortress_paths(
    img: Image.Image,
    paths: list[LineString],
    ox: float,
    oy: float,
    min_sx: float,
    min_sy: float,
    margin: int,
    fort_elev: Elevation,
    fort_frame: Polygon,
) -> None:
    if not paths:
        return
    replaceable = {
        _rgb(color)
        for palette in (
            FORTRESS_PALETTE["courtyard"],
            FORTRESS_PALETTE["courtyard_citadel"],
            FORTRESS_PALETTE["courtyard_military"],
            FORTRESS_PALETTE["courtyard_civil"],
            FORT_PATH_FILL,
        )
        for color in palette
    }
    path_rgb = _rgb(FORT_PATH_FILL[0])
    mask = Image.new("L", img.size, 0)
    mask_draw = ImageDraw.Draw(mask)
    xs: list[float] = []
    ys: list[float] = []
    for path in paths:
        buf = path.buffer(1.45, cap_style=2, join_style=2)
        for poly in iter_polys(buf):
            def project(x: float, y: float) -> tuple[float, float]:
                z = fort_elev.ground_z(x, y, fort_frame) + 0.55
                sx, sy = iso_project(x, y, z, ox, oy)
                return sx - min_sx + margin, sy - min_sy + margin

            _mask_iso_poly(mask_draw, poly, project, xs, ys)
    if not xs:
        return
    x0 = max(0, int(min(xs)) - 2)
    y0 = max(0, int(min(ys)) - 2)
    x1 = min(img.size[0], int(max(xs)) + 3)
    y1 = min(img.size[1], int(max(ys)) + 3)
    pix = img.load()
    mpix = mask.load()
    for y in range(y0, y1):
        for x in range(x0, x1):
            if mpix[x, y] and pix[x, y] in replaceable:
                pix[x, y] = path_rgb


def parse_height_m(tags: dict[str, str]) -> float:
    if "height" in tags:
        raw = tags["height"].replace(",", ".")
        m = re.match(r"^([\d.]+)", raw)
        if m:
            return float(m.group(1))
    if "building:levels" in tags:
        try:
            levels = float(tags["building:levels"].split(";")[0])
            return levels * LEVEL_HEIGHT_M
        except ValueError:
            pass
    return DEFAULT_LEVELS * LEVEL_HEIGHT_M


def _closed_ring(geom: list[dict[str, float]]) -> bool:
    if len(geom) < 4:
        return False
    first, last = geom[0], geom[-1]
    return first.get("lat") == last.get("lat") and first.get("lon") == last.get("lon")


def _area_water(tags: dict[str, str], geom: list[dict[str, float]]) -> bool:
    if tags.get("area") == "yes":
        return True
    if tags.get("landuse") in ("reservoir", "basin"):
        return _closed_ring(geom) or tags.get("area") != "no"
    if tags.get("natural") == "water":
        return _closed_ring(geom)
    if tags.get("waterway") in ("riverbank", "dock", "boatyard"):
        return _closed_ring(geom)
    return False


def lonlat_poly(geom: list[dict[str, float]]) -> Polygon | None:
    if len(geom) < 3:
        return None
    xs, ys = [], []
    for pt in geom:
        x, y = _to_utm.transform(pt["lon"], pt["lat"])
        xs.append(x)
        ys.append(y)
    ring = list(zip(xs, ys))
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    poly = Polygon(ring)
    if not poly.is_valid:
        poly = poly.buffer(0)
    return poly if not poly.is_empty else None


def load_osm(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _clip_polys(poly: Polygon, frame: Polygon, min_area: float) -> list[Polygon]:
    if poly is None or poly.is_empty:
        return []
    clipped = poly.intersection(frame)
    return [part for part in iter_polys(clipped) if part.area > min_area]


def _clip_lines(line: LineString, frame: Polygon) -> list[LineString]:
    if line is None or line.is_empty:
        return []
    clipped = line.intersection(frame)
    if clipped.is_empty:
        return []
    if clipped.geom_type == "LineString":
        return [clipped] if clipped.length > 1 else []
    parts: list[LineString] = []
    if clipped.geom_type in ("MultiLineString", "GeometryCollection"):
        for part in clipped.geoms:
            if part.geom_type == "LineString" and part.length > 1:
                parts.append(part)
    return parts


def collect_features(
    data: dict[str, Any],
) -> tuple[list[tuple[Polygon, dict]], list[tuple[LineString, dict]], list[tuple[Polygon, dict]]]:
    buildings: list[tuple[Polygon, dict]] = []
    roads: list[tuple[LineString, dict]] = []
    water: list[tuple[Polygon, dict]] = []
    frame = city_frame_utm().buffer(40)

    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        geom = el.get("geometry")
        if not geom:
            continue
        if el["type"] == "way":
            if "building" in tags:
                poly = lonlat_poly(geom)
                if poly:
                    draw_tags = dict(tags)
                    draw_tags["osm_id"] = str(el.get("id", ""))
                    buildings.extend((part, draw_tags) for part in _clip_polys(poly, frame, 4))
            elif tags.get("natural") == "water" or "waterway" in tags:
                if not _area_water(tags, geom):
                    continue
                poly = lonlat_poly(geom)
                if poly:
                    water.extend((part, tags) for part in _clip_polys(poly, frame, 20))
            elif "landuse" in tags and tags["landuse"] in ("reservoir", "basin"):
                poly = lonlat_poly(geom)
                if poly:
                    water.extend((part, tags) for part in _clip_polys(poly, frame, 4))
            elif tags.get("highway") == "pedestrian" and tags.get("area") == "yes":
                continue
            elif tags.get("highway") in ("raceway", "track"):
                continue
            elif "highway" in tags:
                xs, ys = [], []
                for pt in geom:
                    x, y = _to_utm.transform(pt["lon"], pt["lat"])
                    xs.append(x)
                    ys.append(y)
                if len(xs) >= 2:
                    roads.extend((part, tags) for part in _clip_lines(LineString(list(zip(xs, ys))), frame))

    ways = {
        el["id"]: el
        for el in data.get("elements", [])
        if el.get("type") == "way" and el.get("geometry")
    }
    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        if el.get("type") != "relation" or tags.get("natural") != "water":
            continue
        # The liman is assembled from shoreline segments; closing those ways
        # would flood the northern shore and leave houses standing in water.
        if el.get("id") == LIMAN_RELATION_ID or "лиман" in (tags.get("name") or "").lower():
            continue
        for mem in el.get("members") or []:
            if mem.get("role") not in ("outer", ""):
                continue
            way = ways.get(mem.get("ref"))
            if not way or not _closed_ring(way.get("geometry") or []):
                continue
            poly = lonlat_poly(way["geometry"])
            if poly:
                water.extend((part, tags) for part in _clip_polys(poly, frame, 20))

    water.extend(linear_water_polygons(data, frame))
    return buildings, roads, water


@dataclass
class Voxel:
    x: float
    y: float
    w: float
    h: float
    z: float
    kind: str
    sort_key: float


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
            if buf.geom_type == "Polygon" and not buf.is_empty:
                rails.append(buf)
            elif buf.geom_type == "MultiPolygon":
                rails.extend(g for g in buf.geoms if not g.is_empty)
    return rails


def sleeper_polygons(line: LineString, step: float = 0.85) -> list[Polygon]:
    sleepers: list[Polygon] = []
    dist = 0.35
    half_len = 1.12
    half_w = 0.11
    while dist < line.length - 0.25:
        pt = line.interpolate(dist)
        ahead = line.interpolate(min(line.length, dist + 0.45))
        dx, dy = ahead.x - pt.x, ahead.y - pt.y
        length = math.hypot(dx, dy) or 1.0
        tx, ty = dx / length, dy / length
        nx, ny = -ty, tx
        corners = [
            (pt.x - nx * half_len - tx * half_w, pt.y - ny * half_len - ty * half_w),
            (pt.x + nx * half_len - tx * half_w, pt.y + ny * half_len - ty * half_w),
            (pt.x + nx * half_len + tx * half_w, pt.y + ny * half_len + ty * half_w),
            (pt.x - nx * half_len + tx * half_w, pt.y - ny * half_len + ty * half_w),
        ]
        sleepers.append(Polygon(corners))
        dist += step
    return sleepers


def road_width(tags: dict[str, str]) -> float:
    hw = tags.get("highway", "residential")
    return {
        "primary": 14,
        "secondary": 11,
        "tertiary": 9,
        "residential": 6,
        "unclassified": 6,
        "service": 4,
        "living_street": 5,
        "pedestrian": 7,
    }.get(hw, 6)


def voxelize_polygon(poly: Polygon, height: float, kind: str, voxels: list[Voxel]) -> None:
    minx, miny, maxx, maxy = poly.bounds
    gx0 = int(minx // CELL_M) - 1
    gy0 = int(miny // CELL_M) - 1
    gx1 = int(maxx // CELL_M) + 2
    gy1 = int(maxy // CELL_M) + 2
    prepared = prep(poly)
    for gx in range(gx0, gx1):
        for gy in range(gy0, gy1):
            cx = (gx + 0.5) * CELL_M
            cy = (gy + 0.5) * CELL_M
            if not prepared.contains(Point(cx, cy)):
                continue
            x = gx * CELL_M
            y = gy * CELL_M
            sk = -(cx + cy) + height
            voxels.append(Voxel(x, y, CELL_M, CELL_M, height, kind, sk))


def draw_voxel(v: Voxel, ox: float, oy: float, colors: tuple[str, str, str]) -> list[tuple[str, tuple, float]]:
    x, y, w, h, z = v.x, v.y, v.w, v.h, v.z
    polys: list[tuple[str, tuple, float]] = []
    c000 = iso_project(x, y, 0, ox, oy)
    c100 = iso_project(x + w, y, 0, ox, oy)
    c010 = iso_project(x, y + h, 0, ox, oy)
    c110 = iso_project(x + w, y + h, 0, ox, oy)
    t000 = iso_project(x, y, z, ox, oy)
    t100 = iso_project(x + w, y, z, ox, oy)
    t010 = iso_project(x, y + h, z, ox, oy)
    t110 = iso_project(x + w, y + h, z, ox, oy)

    top, right_c, left_c = colors
    # Camera looks from the south-west, so the south and west walls are visible.
    polys.append((left_c, (t000, t010, c010, c000), v.sort_key + 0.1))
    polys.append((right_c, (t000, t100, c100, c000), v.sort_key + 0.2))
    polys.append((top, (t000, t100, t110, t010), v.sort_key + 0.3))
    return polys


def collect_bounds_from_faces(
    painted: list[tuple[float, str, tuple]],
    voxels: list[Voxel],
    ox: float,
    oy: float,
) -> tuple[float, float, float, float]:
    corners: list[tuple[float, float]] = []
    for v in voxels:
        for z in (0, v.z):
            for px, py in (
                (v.x, v.y),
                (v.x + v.w, v.y),
                (v.x, v.y + v.h),
                (v.x + v.w, v.y + v.h),
            ):
                corners.append(iso_project(px, py, z, ox, oy))
    for _sk, _col, pts in painted:
        for p in pts:
            corners.append(p)
    return (
        min(c[0] for c in corners),
        max(c[0] for c in corners),
        min(c[1] for c in corners),
        max(c[1] for c in corners),
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Render the modern isometric city map")
    parser.add_argument("--season", choices=("summer", "winter"), default="summer")
    args = parser.parse_args()
    set_season(args.season)

    global OUT_PATH, META_PATH, CHECK_PATH, PARK_FILL, BED_FILL, HEDGE, WOOD_FILL
    if is_winter():
        import park_district
        import wood_detail

        apply_winter()
        PALETTE["grass"] = SNOW
        PALETTE["shore"] = SHORE_SNOW
        PARK_FILL = park_district.PARK_FILL
        BED_FILL = park_district.BED_FILL
        HEDGE = park_district.HEDGE
        WOOD_FILL = wood_detail.WOOD_FILL
        OUT_PATH = ROOT / "output" / "akkerman-modern-winter.png"
        META_PATH = ROOT / "output" / "akkerman-modern-winter.json"
        CHECK_PATH = ROOT / "output" / "akkerman-fortress-check-winter.png"

    if not OSM_PATH.exists():
        print("Missing output/osm.json — run fetch_osm.py first", file=sys.stderr)
        return 1

    data = load_osm(OSM_PATH)
    buildings, roads, water = collect_features(data)
    buildings.extend(extra_school_buildings(data))
    buildings.extend(extra_worship_buildings(data))
    school_hosts = school_host_buildings(data, buildings)
    school_campus_polys = [poly for _name, poly in school_campuses(data)]
    fortress_parts = [part for part in build_fortress_parts(data) if part.kind != "shore"]

    render_topdown_check(fortress_parts, str(CHECK_PATH))

    ox, oy = _to_utm.transform(BBOX_WEST, BBOX_SOUTH)
    x0, y0 = ox, oy
    x1, y1 = _to_utm.transform(BBOX_EAST, BBOX_NORTH)
    frame = box(min(x0, x1) - 40, min(y0, y1) - 40, max(x0, x1) + 40, max(y0, y1) + 40)
    liman_full = liman_polygon(data)
    liman = clip_geom(liman_full, frame)
    shore = clip_geom(shore_band(liman_full), frame)

    voxels: list[Voxel] = []
    painted: list[tuple[float, str, tuple]] = []

    for poly, _tags in water:
        voxelize_polygon(poly, 0.8, "water", voxels)

    district = park_frame_utm()
    fort_frame = fortress_streets_frame_utm()
    elevation = Elevation()
    fort_elev = Elevation(FORT_ELEV_PATH)
    site_elev = SiteElevation()
    mass = fortress_mass(fortress_parts)
    courts = fortress_courtyards(fortress_parts)
    city_buildings = [
        (poly, tags)
        for poly, tags in buildings
        if not overlaps_fortress(poly, mass)
    ]
    district_buildings = [
        (poly, tags)
        for poly, tags in city_buildings
        if in_park_district(poly, district)
    ]
    street_buildings = [
        (poly, tags)
        for poly, tags in city_buildings
        if in_fortress_streets(poly, fort_frame) and not in_park_district(poly, district)
    ]

    def local_ground_z(x: float, y: float) -> float:
        pt = Point(x, y)
        if fort_frame.contains(pt):
            return fort_elev.ground_z(x, y, fort_frame)
        if district.contains(pt):
            return elevation.ground_z(x, y, district)
        return site_elev.ground_z(x, y)

    for line, tags in roads:
        buf = line.buffer(road_width(tags) / 2, cap_style=2, join_style=2)
        if buf.is_empty:
            continue
        for tile in tessellate(buf, 6.0):
            z = local_ground_z(tile.centroid.x, tile.centroid.y)
            painted.extend(extrude_polygon(tile, 0.28, ox, oy, PALETTE["road"], z))

    def _kind_order(kind: str) -> int:
        if kind.startswith("courtyard"):
            return 0
        return {"moat": 0, "shore": 0, "wall": 1, "citadel": 2, "tower": 3, "minaret": 4}.get(kind, 9)

    fortress_sorted = sorted(
        fortress_parts,
        key=lambda p: (_kind_order(p.kind), p.geometry.area),
    )
    for part in fortress_sorted:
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
                painted.extend(
                    extrude_polygon(tile, 0.35, ox, oy, FORTRESS_PALETTE["moat"], tz - 1.15)
                )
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

    for poly in iter_polygons(shore):
        for tile in tessellate(poly, 8.0):
            painted.extend(extrude_polygon(tile, 0.25, ox, oy, PALETTE["shore"]))
    for poly in iter_polygons(liman):
        for tile in tessellate(poly, 10.0):
            painted.extend(extrude_polygon(tile, 0.45, ox, oy, PALETTE["water"]))
    water_union = unary_union([poly for poly, _tags in water]) if water else None
    if liman is not None and not liman.is_empty:
        water_union = liman if water_union is None else water_union.union(liman)
    wetlands = clip_wetlands(wetland_polygons(data, frame), water_union)
    painted.extend(draw_wetlands(wetlands, ox, oy, tessellate))
    lake_polys = [poly for poly, _tags in water]
    painted.extend(draw_pond_shores(pond_shores(lake_polys, liman), ox, oy, tessellate))

    park = park_polygon(data)
    paths = park_paths(data, park) if park is not None else []
    parks = park_features(data)
    extra_paths: list = []
    occupied_trees: list[tuple[float, float]] = []
    if park is not None:
        for tile in tessellate(park, 5.0):
            z = elevation.ground_z(tile.centroid.x, tile.centroid.y, district)
            painted.extend(extrude_polygon(tile, 0.18, ox, oy, PARK_FILL, z))
        for bed in park_beds(data, park):
            for tile in tessellate(bed, 4.0):
                z = elevation.ground_z(tile.centroid.x, tile.centroid.y, district)
                painted.extend(extrude_polygon(tile, 0.06, ox, oy, BED_FILL, z + 0.18))
        painted.extend(
            draw_hedge(park, ox, oy, lambda x, y: elevation.ground_z(x, y, district))
        )
        for path in paths:
            buf = path.buffer(1.25, cap_style=2, join_style=2)
            if buf.is_empty:
                continue
            for tile in tessellate(buf, 4.0):
                pz = elevation.ground_z(tile.centroid.x, tile.centroid.y, district)
                painted.extend(extrude_polygon(tile, 0.08, ox, oy, PATH_FILL, pz + 0.2))
    footprints = [poly for poly, _tags in district_buildings]
    peremohy_trees = tree_points(data, park, footprints, paths)
    occupied_trees.extend(peremohy_trees)
    for x, y in peremohy_trees:
        painted.extend(draw_tree(x, y, elevation.ground_z(x, y, district), ox, oy))
    for x, y in monument_points(data, park):
        painted.extend(draw_monument(x, y, elevation.ground_z(x, y, district), ox, oy))
    for x, y in sculpture_points(data, park):
        painted.extend(draw_sculpture(x, y, elevation.ground_z(x, y, district), ox, oy))

    square = square_polygon(data)
    for name, geom in parks:
        if name in PEREMOHY_NAMES:
            continue
        park_paths_here = park_paths(data, geom)
        extra_paths.extend(park_paths_here)
        for tile in tessellate(geom, 5.0):
            painted.extend(extrude_polygon(tile, 0.18, ox, oy, PARK_FILL, 0.0))
        for bed in park_beds(data, geom):
            for tile in tessellate(bed, 4.0):
                painted.extend(extrude_polygon(tile, 0.06, ox, oy, BED_FILL, 0.18))
        for plaza in park_plazas(data, geom):
            for tile in tessellate(plaza, 4.0):
                painted.extend(extrude_polygon(tile, 0.08, ox, oy, PATH_FILL, 0.2))
        painted.extend(draw_hedge(geom, ox, oy, lambda _x, _y: 0.0))
        for path in park_paths_here:
            buf = path.buffer(1.25, cap_style=2, join_style=2)
            if buf.is_empty:
                continue
            for tile in tessellate(buf, 4.0):
                painted.extend(extrude_polygon(tile, 0.08, ox, oy, PATH_FILL, 0.2))
        for fountain in fountain_polygons(data, geom):
            painted.extend(draw_fountain(fountain, 0.18, ox, oy))
        park_buildings = [
            poly
            for poly, _tags in city_buildings
            if geom.buffer(8).contains(poly.centroid)
        ]
        fill_step = 7.4 if geom.area < 15000 else 8.5
        fill_gap = 6.2 if geom.area < 15000 else 7.2
        park_trees = tree_points(
            data,
            geom,
            park_buildings,
            park_paths_here,
            frame=geom.buffer(10),
            fill_step=fill_step,
            fill_gap=fill_gap,
        )
        occupied_trees.extend(park_trees)
        for x, y in park_trees:
            painted.extend(draw_tree(x, y, 0.0, ox, oy))
        for x, y in monument_points(data, geom):
            painted.extend(draw_monument(x, y, 0.0, ox, oy))
        for x, y in sculpture_points(data, geom):
            painted.extend(draw_sculpture(x, y, 0.0, ox, oy))

    site_path_lines = site_paths(data)
    site_track_lines = site_tracks(data)
    site_race_lines = motocross_lines(data)
    site_pitch_items = site_pitches(data)
    site_play_items = site_playgrounds(data)
    site_water = liman
    if shore is not None and not shore.is_empty:
        site_water = shore if site_water is None else site_water.union(shore)
    site_moto = [
        part
        for poly in motocross_polygons(data)
        for part in clip_water(poly, site_water)
    ]
    site_pitch_items = [
        (part, tags)
        for poly, tags in site_pitch_items
        for part in clip_water(poly, site_water)
    ]
    site_grounds = clip_grounds(
        ground_polygons(data),
        [poly for poly, _tags in city_buildings],
        roads,
        road_width,
        site_water,
    )
    painted.extend(
        draw_site_grounds(
            site_grounds,
            site_moto,
            site_pitch_items,
            site_play_items,
            site_path_lines,
            site_track_lines,
            site_race_lines,
            ox,
            oy,
            tessellate,
            lambda x, y: local_ground_z(x, y),
        )
    )

    yards = school_yards(data, city_buildings, roads, school_hosts)
    stadiums = stadium_polygons(data)
    stadium_host = unary_union(stadiums).buffer(10) if stadiums else None
    school_pitch_list = [
        (poly, tags)
        for poly, tags in school_pitches(data, yards)
        if stadium_host is None or not poly.intersects(stadium_host)
    ]
    school_track_list = [
        poly
        for poly in school_tracks(data, yards)
        if stadium_host is None or not poly.intersects(stadium_host)
    ]
    painted.extend(
        draw_school_grounds(
            yards,
            school_pitch_list,
            school_track_list,
            school_playgrounds(data, yards),
            school_paths(data, yards),
            ox,
            oy,
            tessellate,
        )
    )

    woods = wood_polygons(data)
    wood_grounds = clip_woods(
        woods,
        [poly for poly, _tags in city_buildings],
        roads,
        road_width,
        site_water,
    )
    for poly in wood_grounds:
        for tile in tessellate(poly, 6.0):
            painted.extend(extrude_polygon(tile, 0.14, ox, oy, WOOD_FILL, local_ground_z(tile.centroid.x, tile.centroid.y)))

    tyra = tyra_site(data)
    if tyra is not None:
        painted.extend(draw_tyra(tyra, ox, oy, local_ground_z))

    cemeteries = cemetery_features(data)
    cemetery_buildings = [poly for poly, _tags in city_buildings]
    for _name, geom in cemeteries:
        clipped = geom.intersection(city_frame_utm())
        for part in iter_polys(clipped):
            if part.area < 80:
                continue
            painted.extend(
                draw_cemetery(
                    data,
                    part,
                    cemetery_buildings,
                    ox,
                    oy,
                    local_ground_z,
                )
            )

    city_clip = city_frame_utm()
    market_block = unary_union([poly for poly, _tags in city_buildings]).buffer(1.2)
    for market in market_polygons(data, city_clip):
        for tile in tessellate(market, 6.0):
            painted.extend(extrude_polygon(tile, 0.12, ox, oy, MARKET, 0.0))
        for stall in market_stalls(market, market_block):
            painted.extend(extrude_polygon(stall, 2.1, ox, oy, STALL, 0.12))
    rails = railway_lines(data, city_clip)
    for line in rails:
        ballast = line.buffer(1.7, cap_style=2, join_style=2)
        for tile in tessellate(ballast, 6.0):
            painted.extend(extrude_polygon(tile, 0.16, ox, oy, BALLAST, 0.0))
        for rail in railway_rail_polygons(line):
            painted.extend(extrude_polygon(rail, 0.28, ox, oy, RAILWAY_RAIL, 0.12))
    for platform in platform_polygons(data, city_clip):
        painted.extend(extrude_polygon(platform, 0.55, ox, oy, PLATFORM, 0.0))
    for pier in pier_polygons(data, city_clip):
        painted.extend(extrude_polygon(pier, 0.5, ox, oy, PIER, 0.05))
    stadium_pitch_list = stadium_pitches(data, stadiums)
    painted.extend(
        draw_stadium_grounds(
            stadiums,
            stadium_tracks(data, stadiums),
            stadium_pitch_list,
            ox,
            oy,
            tessellate,
        )
    )
    stadium_host = unary_union(stadiums).buffer(10) if stadiums else None
    if stadiums and stadium_pitch_list:
        main_pitch = max(stadium_pitch_list, key=lambda poly: poly.area)
        track_list = stadium_tracks(data, stadiums)
        host_track = max(track_list, key=lambda poly: poly.area) if track_list else None
        for stand, kind in stadium_venue_stands(stadiums[0], main_pitch, host_track):
            painted.extend(draw_venue_stand(stand, kind, ox, oy))
        entrance = stadium_entrance(data, stadiums[0])
        if entrance is not None:
            painted.extend(draw_stadium_entrance(entrance, ox, oy))

    fort_paths = fortress_paths(data, courts, fort_frame)
    for path in fort_paths:
            buf = path.buffer(1.45, cap_style=2, join_style=2)
            if buf.is_empty:
                continue
            for tile in tessellate(buf, 4.0):
                pz = fort_elev.ground_z(tile.centroid.x, tile.centroid.y, fort_frame)
                painted.extend(extrude_polygon(tile, 0.08, ox, oy, FORT_PATH_FILL, pz + 0.5))
    for poly, tags in city_buildings:
        z = local_ground_z(poly.centroid.x, poly.centroid.y)
        if is_school_building(poly, tags, school_hosts, school_campus_polys):
            tags = dict(tags)
            tags["building"] = "school"
            tags["amenity"] = tags.get("amenity") or "school"
        if tags.get("name") == "Ротонда" or tags.get("building") == "roof":
            painted.extend(draw_rotunda(poly, z, ox, oy))
            continue
        if tags.get("building") == "ruins" or "казарм" in (tags.get("name") or "").lower():
            painted.extend(draw_ruins(poly, z, ox, oy))
            continue
        if is_worship_tags(tags):
            painted.extend(draw_church(poly, tags, z, ox, oy))
            continue
        if is_stand_tags(tags):
            if stadium_host is not None and stadium_host.contains(poly.centroid):
                continue
            painted.extend(draw_stand(poly, tags, z, ox, oy))
            continue
        if courts is not None and courts.contains(poly.centroid):
            painted.extend(draw_courtyard_building(poly, tags, z + 0.45, ox, oy))
        else:
            painted.extend(draw_building(poly, tags, z, ox, oy))
    street_foots = [poly for poly, _tags in street_buildings]
    fort_trees = fortress_tree_points(data, fortress_parts, street_foots, fort_paths, fort_frame)
    occupied_trees.extend(fort_trees)
    for x, y in fort_trees:
        painted.extend(
            draw_tree(x, y, fort_elev.ground_z(x, y, fort_frame), ox, oy)
        )
    water_block = liman
    for poly, _tags in water:
        water_block = poly if water_block is None else water_block.union(poly)
    if wetlands:
        wet_union = unary_union(wetlands)
        water_block = wet_union if water_block is None else water_block.union(wet_union)
    for x, y in reed_points(wetlands, [poly for poly, _tags in water]):
        painted.extend(draw_reed(x, y, ox, oy))
    city_trees = city_tree_points(
        data,
        [poly for poly, _tags in city_buildings],
        roads,
        parks + cemeteries + [("wood", geom) for geom in woods],
        water_block,
        rails,
        occupied_trees,
        road_width,
    )
    city_trees = [(x, y) for x, y in city_trees if not blocks_tyra_tree(tyra, x, y)]
    occupied_trees.extend(city_trees)
    for x, y in city_trees:
        painted.extend(draw_tree(x, y, local_ground_z(x, y), ox, oy))
    if tyra is not None:
        for x, y in tyra_tree_points(tyra):
            occupied_trees.append((x, y))
            painted.extend(draw_tree(x, y, local_ground_z(x, y), ox, oy))
    wood_trees = wood_tree_points(
        woods,
        [poly for poly, _tags in city_buildings],
        roads,
        rails,
        road_width,
    )
    occupied_trees.extend(wood_trees)
    for x, y in wood_trees:
        painted.extend(draw_tree(x, y, local_ground_z(x, y), ox, oy))
    site_trees = site_tree_points(
        data,
        [poly for poly, _tags in city_buildings],
        roads,
        site_path_lines + site_track_lines,
        site_race_lines,
        [poly for poly, _tags in site_pitch_items] + site_moto,
        occupied_trees,
        road_width,
    )
    occupied_trees.extend(site_trees)
    for x, y in site_trees:
        painted.extend(draw_tree(x, y, local_ground_z(x, y), ox, oy))
    birch_trees = parkova_birch_points(
        data,
        [poly for poly, _tags in city_buildings],
        roads,
        site_race_lines,
        occupied_trees,
        road_width,
    )
    occupied_trees.extend(birch_trees)
    for x, y in birch_trees:
        painted.extend(draw_tree(x, y, local_ground_z(x, y), ox, oy, "birch"))

    tram_path = ROOT / "data" / "horse_tram.geojson"
    if tram_path.exists():
        tram = json.loads(tram_path.read_text(encoding="utf-8"))
        for feat in tram.get("features") or []:
            geom = feat.get("geometry") or {}
            if geom.get("type") == "LineString":
                pts = [_to_utm.transform(lon, lat) for lon, lat in geom["coordinates"]]
                if len(pts) >= 2:
                    line = LineString(pts)
                    for sleeper in sleeper_polygons(line):
                        painted.extend(extrude_polygon(sleeper, 0.12, ox, oy, SLEEPER))
                    for rail in rail_polygons(line):
                        painted.extend(extrude_polygon(rail, 0.28, ox, oy, PALETTE["rail"], 0.08))
            elif geom.get("type") == "Point":
                lon, lat = geom["coordinates"]
                x, y = _to_utm.transform(lon, lat)
                painted.extend(
                    extrude_polygon(
                        Point(x, y).buffer(2.4, resolution=10),
                        0.6,
                        ox,
                        oy,
                        PALETTE["rail"],
                    )
                )

    if not voxels and not painted:
        print("Nothing to render", file=sys.stderr)
        return 1

    all_x = [v.x for v in voxels] + [v.x + v.w for v in voxels]
    all_y = [v.y for v in voxels] + [v.y + v.h for v in voxels]
    for poly, _tags in buildings:
        minx, miny, maxx, maxy = poly.bounds
        all_x.extend((minx, maxx))
        all_y.extend((miny, maxy))
    for line, _tags in roads:
        minx, miny, maxx, maxy = line.bounds
        all_x.extend((minx, maxx))
        all_y.extend((miny, maxy))
    for geom in (liman, shore):
        for poly in iter_polygons(geom):
            minx, miny, maxx, maxy = poly.bounds
            all_x.extend((minx, maxx))
            all_y.extend((miny, maxy))
    pad = 40 / 1.2
    if all_x:
        gx0, gx1 = min(all_x) - pad, max(all_x) + pad
        gy0, gy1 = min(all_y) - pad, max(all_y) + pad
    else:
        gx0 = gy0 = 0
        gx1 = gy1 = 500

    ground = Voxel(gx0, gy0, gx1 - gx0, gy1 - gy0, 0.2, "grass", -(gx1 + gy1) - 1000)
    structure_voxels = [ground, *voxels]

    for v in structure_voxels:
        colors = PALETTE.get(v.kind, PALETTE["building"])
        for col, pts, sk in draw_voxel(v, ox, oy, colors):
            painted.append((sk, col, pts))

    painted.sort(key=lambda t: t[0])

    min_sx, max_sx, min_sy, max_sy = collect_bounds_from_faces(painted, structure_voxels, ox, oy)
    margin = 48
    width = int(max_sx - min_sx + margin * 2)
    height = int(max_sy - min_sy + margin * 2)

    Image.MAX_IMAGE_PIXELS = None
    img = Image.new("RGB", (width, height), PALETTE["grass"][0])
    draw = ImageDraw.Draw(img)

    def shift(pts: tuple) -> list[tuple[float, float]]:
        return [(p[0] - min_sx + margin, p[1] - min_sy + margin) for p in pts]

    for sk, col, pts in sorted(painted, key=lambda t: t[0]):
        draw.polygon(shift(pts), fill=col)

    restore_park_paths(
        img, paths, park, ox, oy, min_sx, min_sy, margin, elevation, district
    )
    restore_park_paths(
        img, extra_paths, square if square is not None else park, ox, oy, min_sx, min_sy, margin, elevation, district
    )
    restore_fortress_paths(
        img, fort_paths, ox, oy, min_sx, min_sy, margin, fort_elev, fort_frame
    )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PATH, optimize=True)
    meta = {
        "crs": UTM,
        "width": width,
        "height": height,
        "ox": ox,
        "oy": oy,
        "min_sx": min_sx,
        "min_sy": min_sy,
        "margin": margin,
        "iso_scale": config.ISO_SCALE,
    }
    META_PATH.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(
        f"Wrote {OUT_PATH} ({width}×{height}, fortress parts: {len(fortress_parts)})",
        file=sys.stderr,
    )
    print(f"Wrote {META_PATH}", file=sys.stderr)
    print(f"Wrote {CHECK_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())