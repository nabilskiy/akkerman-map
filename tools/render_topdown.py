#!/usr/bin/env python3
"""Render the city, fortress and horse-tram route as a north-up plan."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from config import (
    BBOX_EAST,
    BBOX_NORTH,
    BBOX_SOUTH,
    BBOX_WEST,
    UTM_EPSG,
)
from fortress_detail import (
    fortress_courtyards,
    fortress_mass,
    fortress_paths,
    fortress_streets_frame_utm,
    fortress_tree_points,
    in_fortress_streets,
    overlaps_fortress,
)
from cemetery_detail import cemetery_features, draw_cemetery_plan
from tyra_excavation import blocks_tyra_tree, draw_tyra_plan, tyra_site, tyra_tree_points
from wood_detail import clip_woods, wood_polygons, wood_tree_points
from city_detail import (
    city_frame_utm,
    city_tree_points,
    market_polygons,
    market_stalls,
    pier_polygons,
    platform_polygons,
    rail_polygons as railway_rail_polygons,
    railway_lines,
)
from site_detail import (
    clip_grounds,
    clip_water,
    fit_pitch_rect,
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
from church_stadium import (
    church_dome_color,
    church_wall_color,
    extra_worship_buildings,
    is_stand_tags,
    is_worship_tags,
    stadium_entrance,
    stadium_goal_parts,
    stadium_pitches,
    stadium_polygons,
    stadium_lane_marks,
    stadium_pitch_marks,
    stadium_track_shape,
    stadium_tracks,
    stadium_venue_stands,
    worship_kind,
)
from west_water import (
    clip_wetlands,
    pond_shores,
    reed_points,
    wetland_polygons,
)
from school_detail import (
    extra_school_buildings,
    is_school_building,
    pitch_fill,
    pitch_marks,
    school_campuses,
    school_host_buildings,
    school_paths,
    school_pitches,
    school_playgrounds,
    school_tracks,
    school_yards,
)
from fortress_geom import FORTRESS_PALETTE, build_fortress_parts
from liman_geom import clip_geom, iter_polygons, liman_polygon, shore_band
from park_district import (
    PEREMOHY_NAMES,
    building_style,
    fountain_polygons,
    in_park_district,
    monument_points,
    park_features,
    park_frame_utm,
    park_beds,
    park_paths,
    park_plazas,
    park_polygon,
    sculpture_points,
    square_frame_utm,
    square_polygon,
    tree_plan_style,
    tree_points,
)
from render_iso import collect_features, load_osm, rail_polygons, road_width, sleeper_polygons

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
OUT_PATH = ROOT / "output" / "akkerman-topdown.png"
META_PATH = ROOT / "output" / "akkerman-topdown.json"
TRAM_PATH = ROOT / "data" / "horse_tram.geojson"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

PX_PER_M = 1.6
PAD_M = 40.0

PALETTE = {
    "grass": "#5a8f55",
    "road": "#6a6a72",
    "water": "#4a8fc7",
    "building": "#b8a088",
    "industrial": "#8a8a90",
    "tram": "#c43c2c",
    "shore": "#c2b48a",
    "rail": "#3a3630",
    "park": "#4f8a4c",
    "bed": "#6aa35a",
    "path": "#d8c7a2",
    "tree": "#3f7a3c",
    "wood": "#3f6e3c",
    "fountain": "#4a8fc7",
    "market": "#cbb892",
    "stall": "#d8c7a2",
    "ballast": "#8a8174",
    "platform": "#cfc3ae",
    "pier": "#b7a48a",
    "ruins": "#9a8d7c",
    "school": "#2f6f9f",
    "school_yard": "#d8c89a",
    "pitch": "#4f9a4a",
    "court": "#c47a4a",
    "track": "#b85a3a",
    "playground": "#d2b48c",
    "mark": "#f2efe6",
    "grassland": "#8d9a58",
    "heath": "#9a9460",
    "wood": "#3f6e3c",
    "lawn": "#6aa35a",
    "wetland": "#6a8a62",
    "moto": "#b7a06a",
    "dirt": "#9a7040",
    "worn": "#8f9a52",
    "stadium": "#6aa35a",
    "stand": "#3f6f9a",
    "stand_grey": "#8d97a3",
    "stand_yellow": "#d4b24a",
    "apron": "#b7b1a2",
    "goal": "#f4f1e8",
    "gate": "#d8c7a2",
    "reed": "#8a8a48",
    "pond_shore": "#c2b48a",
    "church": "#6f8f78",
    "dome": "#d4b15a",
}


def _frame() -> tuple[float, float, float, float]:
    x0, y0 = _to_utm.transform(BBOX_WEST, BBOX_SOUTH)
    x1, y1 = _to_utm.transform(BBOX_EAST, BBOX_NORTH)
    return min(x0, x1) - PAD_M, min(y0, y1) - PAD_M, max(x0, x1) + PAD_M, max(y0, y1) + PAD_M


def _draw_tree_plan(img: Image.Image, x: float, y: float, tx, kind: str | None = None) -> None:
    radius, color = tree_plan_style(x, y, kind)
    _draw_geom(img, Point(x, y).buffer(radius, resolution=8), color, tx)


def _draw_poly(img: Image.Image, poly: Polygon, color: str, tx) -> None:
    if poly.is_empty or poly.geom_type != "Polygon":
        return
    exterior = [tx(x, y) for x, y in poly.exterior.coords]
    if not poly.interiors:
        ImageDraw.Draw(img).polygon(exterior, fill=color)
        return
    xs = [p[0] for p in exterior]
    ys = [p[1] for p in exterior]
    x0 = max(0, int(min(xs)) - 1)
    y0 = max(0, int(min(ys)) - 1)
    x1 = min(img.size[0], int(max(xs)) + 2)
    y1 = min(img.size[1], int(max(ys)) + 2)
    if x1 <= x0 or y1 <= y0:
        return
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon([(x - x0, y - y0) for x, y in exterior], fill=255)
    for hole in poly.interiors:
        draw.polygon([(tx(x, y)[0] - x0, tx(x, y)[1] - y0) for x, y in hole.coords], fill=0)
    patch = Image.new("RGB", mask.size, color)
    img.paste(patch, (x0, y0), mask)


def _draw_geom(img: Image.Image, geom, color: str, tx) -> None:
    if geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        _draw_poly(img, geom, color, tx)
    elif geom.geom_type == "MultiPolygon":
        for part in geom.geoms:
            _draw_poly(img, part, color, tx)


def _kind_order(kind: str) -> int:
    if kind.startswith("courtyard"):
        return 6
    return {"moat": 0, "shore": 1, "wall": 2, "citadel": 4, "tower": 5, "minaret": 6}.get(kind, 9)


def main() -> int:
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

    minx, miny, maxx, maxy = _frame()
    width = int(round((maxx - minx) * PX_PER_M))
    height = int(round((maxy - miny) * PX_PER_M))

    def tx(x: float, y: float) -> tuple[float, float]:
        return (x - minx) * PX_PER_M, (maxy - y) * PX_PER_M

    img = Image.new("RGB", (width, height), PALETTE["grass"])
    clip = box(minx, miny, maxx, maxy)
    liman_full = liman_polygon(data)
    shore = clip_geom(shore_band(liman_full), clip)
    liman = clip_geom(liman_full, clip)

    for poly in iter_polygons(shore):
        _draw_geom(img, poly, PALETTE["shore"], tx)
    for poly in iter_polygons(liman):
        _draw_geom(img, poly, PALETTE["water"], tx)

    for poly, _tags in water:
        _draw_geom(img, poly.intersection(clip), PALETTE["water"], tx)

    water_union = unary_union([poly for poly, _tags in water]) if water else None
    if liman is not None and not liman.is_empty:
        water_union = liman if water_union is None else water_union.union(liman)
    wetlands = clip_wetlands(wetland_polygons(data, clip), water_union)
    for poly in wetlands:
        _draw_geom(img, poly.intersection(clip), PALETTE["wetland"], tx)
    for shore_poly in pond_shores([poly for poly, _tags in water], liman):
        _draw_geom(img, shore_poly.intersection(clip), PALETTE["pond_shore"], tx)
    for poly, _tags in water:
        _draw_geom(img, poly.intersection(clip), PALETTE["water"], tx)

    for line, tags in roads:
        buf = line.buffer(road_width(tags) / 2, cap_style=2, join_style=2)
        _draw_geom(img, buf.intersection(clip), PALETTE["road"], tx)

    district = park_frame_utm()
    park = park_polygon(data)
    paths = park_paths(data, park) if park is not None else []
    if park is not None:
        _draw_geom(img, park.intersection(clip), PALETTE["park"], tx)
        for bed in park_beds(data, park):
            _draw_geom(img, bed.intersection(clip), PALETTE["bed"], tx)
        for path in paths:
            buf = path.buffer(1.25, cap_style=2, join_style=2)
            _draw_geom(img, buf.intersection(clip), PALETTE["path"], tx)

    square = square_polygon(data)
    square_frame = square_frame_utm()
    parks = park_features(data)
    occupied_trees: list[tuple[float, float]] = []
    for name, geom in parks:
        if name in PEREMOHY_NAMES:
            continue
        park_paths_here = park_paths(data, geom)
        _draw_geom(img, geom.intersection(clip), PALETTE["park"], tx)
        for bed in park_beds(data, geom):
            _draw_geom(img, bed.intersection(clip), PALETTE["bed"], tx)
        for plaza in park_plazas(data, geom):
            _draw_geom(img, plaza.intersection(clip), PALETTE["path"], tx)
        for path in park_paths_here:
            buf = path.buffer(1.25, cap_style=2, join_style=2)
            _draw_geom(img, buf.intersection(clip), PALETTE["path"], tx)
        for fountain in fountain_polygons(data, geom):
            _draw_geom(img, fountain.intersection(clip), PALETTE["fountain"], tx)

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
    ground_colors = {
        "#8d9a58": PALETTE["grassland"],
        "#9a9460": PALETTE["heath"],
        "#3f6e3c": PALETTE["wood"],
        "#6aa35a": PALETTE["lawn"],
        "#6a8a62": PALETTE["wetland"],
    }
    for poly, colors in clip_grounds(
        ground_polygons(data),
        [poly for poly, _tags in buildings],
        roads,
        road_width,
        site_water,
    ):
        _draw_geom(img, poly.intersection(clip), ground_colors.get(colors[0], PALETTE["grassland"]), tx)
    for poly in site_moto:
        _draw_geom(img, poly.intersection(clip), PALETTE["moto"], tx)
    woods = wood_polygons(data)
    for poly in clip_woods(
        woods,
        [poly for poly, _tags in buildings],
        roads,
        road_width,
        site_water,
    ):
        _draw_geom(img, poly.intersection(clip), PALETTE["wood"], tx)
    cemeteries = cemetery_features(data)
    cemetery_buildings = [poly for poly, _tags in buildings]
    for _name, geom in cemeteries:
        draw_cemetery_plan(img, data, geom, cemetery_buildings, clip, tx, _draw_geom)
    for poly, tags in site_pitch_items:
        fill = PALETTE["court"] if pitch_fill(tags)[0] == "#c47a4a" else PALETTE["pitch"]
        mark_poly = poly
        if tags.get("sport") == "soccer" and poly.area > 2500:
            fill = PALETTE["worn"]
            mark_poly = fit_pitch_rect(poly)
        _draw_geom(img, poly.intersection(clip), fill, tx)
        for mark in pitch_marks(mark_poly):
            _draw_geom(img, mark.intersection(clip), PALETTE["mark"], tx)
    for play in site_play_items:
        _draw_geom(img, play.intersection(clip), PALETTE["playground"], tx)
    for path in site_path_lines:
        buf = path.buffer(1.2, cap_style=2, join_style=2)
        _draw_geom(img, buf.intersection(clip), PALETTE["path"], tx)
    for track in site_track_lines:
        buf = track.buffer(1.7, cap_style=2, join_style=2)
        _draw_geom(img, buf.intersection(clip), PALETTE["path"], tx)
    for race in site_race_lines:
        buf = race.buffer(3.4, cap_style=2, join_style=2)
        _draw_geom(img, buf.intersection(clip), PALETTE["dirt"], tx)

    tyra = tyra_site(data)
    if tyra is not None:
        draw_tyra_plan(img, tyra, clip, tx, _draw_geom)

    yards = school_yards(data, buildings, roads, school_hosts)
    for yard in yards:
        _draw_geom(img, yard.intersection(clip), PALETTE["school_yard"], tx)
    stadiums_for_school = stadium_polygons(data)
    stadium_school_host = unary_union(stadiums_for_school).buffer(10) if stadiums_for_school else None
    for track in school_tracks(data, yards):
        if stadium_school_host is not None and track.intersects(stadium_school_host):
            continue
        _draw_geom(img, track.intersection(clip), PALETTE["track"], tx)
        inner = track.buffer(-2.4, join_style=2)
        if not inner.is_empty:
            _draw_geom(img, inner.intersection(clip), PALETTE["pitch"], tx)
    for poly, tags in school_pitches(data, yards):
        if stadium_school_host is not None and poly.intersects(stadium_school_host):
            continue
        fill = PALETTE["court"] if pitch_fill(tags)[0] == "#c47a4a" else PALETTE["pitch"]
        _draw_geom(img, poly.intersection(clip), fill, tx)
        for mark in pitch_marks(poly):
            _draw_geom(img, mark.intersection(clip), PALETTE["mark"], tx)
    for play in school_playgrounds(data, yards):
        _draw_geom(img, play.intersection(clip), PALETTE["playground"], tx)
    for path in school_paths(data, yards):
        buf = path.buffer(1.15, cap_style=2, join_style=2)
        _draw_geom(img, buf.intersection(clip), PALETTE["path"], tx)

    city_clip = city_frame_utm()
    market_block = unary_union([poly for poly, _tags in buildings]).buffer(1.2)
    for market in market_polygons(data, city_clip):
        _draw_geom(img, market.intersection(clip), PALETTE["market"], tx)
        for stall in market_stalls(market, market_block):
            _draw_geom(img, stall.intersection(clip), PALETTE["stall"], tx)
    rails = railway_lines(data, city_clip)
    for line in rails:
        ballast = line.buffer(1.7, cap_style=2, join_style=2)
        _draw_geom(img, ballast.intersection(clip), PALETTE["ballast"], tx)
        for rail in railway_rail_polygons(line):
            _draw_geom(img, rail.intersection(clip), PALETTE["rail"], tx)
    for platform in platform_polygons(data, city_clip):
        _draw_geom(img, platform.intersection(clip), PALETTE["platform"], tx)
    for pier in pier_polygons(data, city_clip):
        _draw_geom(img, pier.intersection(clip), PALETTE["pier"], tx)

    stadiums = stadium_polygons(data)
    stadium_pitch_list = stadium_pitches(data, stadiums)
    stadium_track_list = stadium_tracks(data, stadiums)
    host_track = max(stadium_track_list, key=lambda poly: poly.area) if stadium_track_list else None
    for stadium in stadiums:
        _draw_geom(img, stadium.intersection(clip), PALETTE["apron"], tx)
    if host_track is not None and stadium_pitch_list:
        main_pitch = max(stadium_pitch_list, key=lambda poly: poly.area)
        shape = stadium_track_shape(host_track, main_pitch)
        if shape is not None:
            outer, inner, ring = shape
            _draw_geom(img, ring.intersection(clip), PALETTE["track"], tx)
            _draw_geom(img, inner.intersection(clip), PALETTE["pitch"], tx)
            for mark in stadium_lane_marks(host_track, main_pitch):
                _draw_geom(img, mark.intersection(clip), PALETTE["mark"], tx)
    for pitch in stadium_pitch_list:
        if pitch.area <= 800 and host_track is not None and pitch.intersects(host_track):
            continue
        fill = PALETTE["pitch"] if pitch.area > 800 else PALETTE["court"]
        _draw_geom(img, pitch.intersection(clip), fill, tx)
        if pitch.area > 800:
            for mark in stadium_pitch_marks(pitch):
                _draw_geom(img, mark.intersection(clip), PALETTE["mark"], tx)
            for goal in stadium_goal_parts(pitch):
                _draw_geom(img, goal.intersection(clip), PALETTE["goal"], tx)
    stadium_host = unary_union(stadiums).buffer(10) if stadiums else None
    if stadiums and stadium_pitch_list:
        main_pitch = max(stadium_pitch_list, key=lambda poly: poly.area)
        for stand, kind in stadium_venue_stands(stadiums[0], main_pitch, host_track):
            color = PALETTE["stand_grey"] if kind == "grey" else PALETTE["stand_yellow"] if kind == "yellow" else PALETTE["stand"]
            _draw_geom(img, stand.intersection(clip), color, tx)
        entrance = stadium_entrance(data, stadiums[0])
        if entrance is not None:
            _draw_geom(img, entrance.intersection(clip), PALETTE["gate"], tx)

    fort_frame = fortress_streets_frame_utm()
    mass = fortress_mass(fortress_parts)
    courts = fortress_courtyards(fortress_parts)
    fort_paths = fortress_paths(data, courts, fort_frame)
    for path in fort_paths:
        buf = path.buffer(1.45, cap_style=2, join_style=2)
        _draw_geom(img, buf.intersection(clip), PALETTE["path"], tx)

    district_buildings = []
    street_buildings = []
    square_buildings = []
    for poly, tags in buildings:
        if overlaps_fortress(poly, mass):
            continue
        if tags.get("name") == "Ротонда" or tags.get("building") == "roof":
            _draw_geom(img, poly.intersection(clip), "#8f6a4a", tx)
        elif tags.get("building") == "ruins" or "казарм" in (tags.get("name") or "").lower():
            _draw_geom(img, poly.intersection(clip), PALETTE["ruins"], tx)
        elif is_worship_tags(tags):
            _draw_geom(img, poly.intersection(clip), church_wall_color(tags), tx)
            if worship_kind(tags) in ("church", "cathedral", "armenian"):
                radius = 2.6 if worship_kind(tags) == "cathedral" else 2.0
                _draw_geom(
                    img,
                    Point(poly.centroid.x, poly.centroid.y).buffer(radius, resolution=12).intersection(clip),
                    church_dome_color(tags),
                    tx,
                )
        elif is_stand_tags(tags):
            if stadium_host is not None and stadium_host.contains(poly.centroid):
                continue
            _draw_geom(img, poly.intersection(clip), PALETTE["stand"], tx)
        else:
            draw_tags = tags
            if is_school_building(poly, tags, school_hosts, school_campus_polys):
                draw_tags = dict(tags)
                draw_tags["building"] = "school"
                draw_tags["amenity"] = draw_tags.get("amenity") or "school"
            style = building_style(draw_tags, poly.area, 6.0, poly)
            _draw_geom(img, poly.intersection(clip), style["roof"][0], tx)
        if in_park_district(poly, district):
            district_buildings.append(poly)
        elif square_frame.contains(poly.centroid):
            square_buildings.append(poly)
        elif in_fortress_streets(poly, fort_frame):
            street_buildings.append(poly)

    peremohy_trees = tree_points(data, park, district_buildings, paths)
    occupied_trees.extend(peremohy_trees)
    for x, y in peremohy_trees:
        _draw_tree_plan(img, x, y, tx)
    for name, geom in parks:
        if name in PEREMOHY_NAMES:
            continue
        park_paths_here = park_paths(data, geom)
        park_buildings = [
            poly for poly, _tags in buildings if geom.buffer(8).contains(poly.centroid)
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
            _draw_tree_plan(img, x, y, tx)
        for x, y in monument_points(data, geom):
            _draw_geom(img, Point(x, y).buffer(1.6, resolution=8), "#cfc6b4", tx)
        for x, y in sculpture_points(data, geom):
            _draw_geom(img, Point(x, y).buffer(0.9, resolution=8), "#d8cfc0", tx)
    fort_trees = fortress_tree_points(data, fortress_parts, street_buildings, fort_paths, fort_frame)
    occupied_trees.extend(fort_trees)
    for x, y in fort_trees:
        _draw_tree_plan(img, x, y, tx)
    water_block = liman
    for poly, _tags in water:
        water_block = poly if water_block is None else water_block.union(poly)
    if wetlands:
        wet_union = unary_union(wetlands)
        water_block = wet_union if water_block is None else water_block.union(wet_union)
    for x, y in reed_points(wetlands, [poly for poly, _tags in water]):
        _draw_geom(img, Point(x, y).buffer(1.1, resolution=6), PALETTE["reed"], tx)
    city_trees = city_tree_points(
        data,
        [poly for poly, _tags in buildings],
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
        _draw_tree_plan(img, x, y, tx)
    if tyra is not None:
        for x, y in tyra_tree_points(tyra):
            occupied_trees.append((x, y))
            _draw_tree_plan(img, x, y, tx)
    wood_trees = wood_tree_points(
        woods,
        [poly for poly, _tags in buildings],
        roads,
        rails,
        road_width,
    )
    occupied_trees.extend(wood_trees)
    for x, y in wood_trees:
        _draw_tree_plan(img, x, y, tx)
    for x, y in site_tree_points(
        data,
        [poly for poly, _tags in buildings],
        roads,
        site_path_lines + site_track_lines,
        site_race_lines,
        [poly for poly, _tags in site_pitch_items] + site_moto,
        occupied_trees,
        road_width,
    ):
        _draw_tree_plan(img, x, y, tx)
    for x, y in parkova_birch_points(
        data,
        [poly for poly, _tags in buildings],
        roads,
        site_race_lines,
        occupied_trees,
        road_width,
    ):
        _draw_tree_plan(img, x, y, tx, "birch")
    for x, y in monument_points(data, park):
        _draw_geom(img, Point(x, y).buffer(1.6, resolution=8), "#cfc6b4", tx)
    for x, y in sculpture_points(data, park):
        _draw_geom(img, Point(x, y).buffer(0.9, resolution=8), "#d8cfc0", tx)

    for part in sorted(fortress_parts, key=lambda p: (_kind_order(p.kind), p.geometry.area)):
        colors = FORTRESS_PALETTE.get(part.kind)
        if colors is None and part.kind.startswith("courtyard"):
            colors = FORTRESS_PALETTE["courtyard"]
        if colors is None:
            colors = FORTRESS_PALETTE["wall"]
        _draw_geom(img, part.geometry.intersection(clip), colors[0], tx)

    if TRAM_PATH.exists():
        tram = json.loads(TRAM_PATH.read_text(encoding="utf-8"))
        for feat in tram.get("features") or []:
            geom = feat.get("geometry") or {}
            if geom.get("type") == "LineString":
                pts = [_to_utm.transform(lon, lat) for lon, lat in geom["coordinates"]]
                if len(pts) >= 2:
                    line = LineString(pts)
                    for sleeper in sleeper_polygons(line):
                        _draw_geom(img, sleeper.intersection(clip), "#8a6a42", tx)
                    for rail in rail_polygons(line):
                        _draw_geom(img, rail.intersection(clip), PALETTE["rail"], tx)
            elif geom.get("type") == "Point":
                lon, lat = geom["coordinates"]
                x, y = _to_utm.transform(lon, lat)
                _draw_geom(img, Point(x, y).buffer(2.4, resolution=12), PALETTE["rail"], tx)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PATH, optimize=True)
    meta = {
        "crs": UTM,
        "width": width,
        "height": height,
        "px_per_m": PX_PER_M,
        "minx": minx,
        "miny": miny,
        "maxx": maxx,
        "maxy": maxy,
        "north_up": True,
    }
    META_PATH.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({width}×{height})", file=sys.stderr)
    print(f"Wrote {META_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
