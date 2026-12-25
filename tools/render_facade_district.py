#!/usr/bin/env python3
"""High-resolution isometric crop of the Park Peremohy quarter for facade checks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from pyproj import Transformer
from shapely.geometry import box

import config
from city_detail import city_frame_utm, city_tree_points, railway_lines
from park_district import (
    Elevation,
    draw_building,
    draw_tree,
    park_frame_utm,
    park_paths,
    park_polygon,
    tree_points,
)
from render_iso import collect_features, load_osm, road_width
from school_detail import extra_school_buildings, is_school_building, school_campuses, school_host_buildings

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
OUT_PATH = ROOT / "output" / "akkerman-park-facade.png"
META_PATH = ROOT / "output" / "akkerman-park-facade.json"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{config.UTM_EPSG}"
DETAIL_SCALE = 3.2
PAD_M = 90.0


def main() -> int:
    if not OSM_PATH.exists():
        print("Missing output/osm.json — run fetch_osm.py first", file=sys.stderr)
        return 1

    config.ISO_SCALE = DETAIL_SCALE
    from iso_math import iso_project

    data = load_osm(OSM_PATH)
    buildings, roads, water = collect_features(data)
    buildings.extend(extra_school_buildings(data))
    school_hosts = school_host_buildings(data, buildings)
    school_campus_polys = [poly for _name, poly in school_campuses(data)]

    frame = park_frame_utm().buffer(PAD_M)
    local_buildings = [(poly, tags) for poly, tags in buildings if frame.intersects(poly)]
    local_roads = [(line, tags) for line, tags in roads if frame.intersects(line)]
    park = park_polygon(data)
    elevation = Elevation()
    ox, oy = Transformer.from_crs(WGS84, UTM, always_xy=True).transform(config.BBOX_WEST, config.BBOX_SOUTH)

    painted: list[tuple[float, str, tuple]] = []
    ground = box(frame.bounds[0], frame.bounds[1], frame.bounds[2], frame.bounds[3])
    from extrude import extrude_polygon
    from park_district import tessellate

    for tile in tessellate(ground, 8.0):
        painted.extend(extrude_polygon(tile, 0.12, ox, oy, ("#5a8f55", "#4a7a48", "#3d6840"), 0.0))
    if park is not None:
        for tile in tessellate(park.intersection(frame), 5.0):
            z = elevation.ground_z(tile.centroid.x, tile.centroid.y, park_frame_utm())
            painted.extend(extrude_polygon(tile, 0.18, ox, oy, ("#4f8a4c", "#3f7340", "#345f36"), z))
        for path in park_paths(data, park):
            buf = path.buffer(1.25, cap_style=2, join_style=2).intersection(frame)
            if buf.is_empty:
                continue
            for part in getattr(buf, "geoms", [buf]):
                if part.geom_type != "Polygon":
                    continue
                for tile in tessellate(part, 4.0):
                    painted.extend(extrude_polygon(tile, 0.08, ox, oy, ("#d8c7a2", "#c4b08c", "#b09a78"), 0.2))

    for line, tags in local_roads:
        clipped = line.intersection(frame)
        parts = [clipped] if clipped.geom_type == "LineString" else list(getattr(clipped, "geoms", []))
        for part in parts:
            if part.geom_type != "LineString" or part.length < 1:
                continue
            buf = part.buffer(road_width(tags) / 2, cap_style=2, join_style=2)
            for tile in tessellate(buf, 6.0):
                painted.extend(extrude_polygon(tile, 0.22, ox, oy, ("#6a6a72", "#585860", "#4a4a52"), 0.04))

    for poly, tags in local_buildings:
        z = elevation.ground_z(poly.centroid.x, poly.centroid.y, park_frame_utm())
        draw_tags = tags
        if is_school_building(poly, tags, school_hosts, school_campus_polys):
            draw_tags = dict(tags)
            draw_tags["building"] = "school"
            draw_tags["amenity"] = draw_tags.get("amenity") or "school"
        painted.extend(draw_building(poly, draw_tags, z, ox, oy))

    footprints = [poly for poly, _tags in local_buildings]
    trees = tree_points(data, park, footprints, park_paths(data, park) if park is not None else [])
    rails = railway_lines(data, city_frame_utm())
    trees.extend(
        city_tree_points(
            data,
            footprints,
            local_roads,
            [("park", park)] if park is not None else [],
            None,
            rails,
            trees,
            road_width,
        )
    )
    for x, y in trees:
        if frame.contains(__import__("shapely.geometry", fromlist=["Point"]).Point(x, y)):
            painted.extend(draw_tree(x, y, elevation.ground_z(x, y, park_frame_utm()), ox, oy))

    painted.sort(key=lambda item: item[0])
    xs = [p[0] for _sk, _col, pts in painted for p in pts]
    ys = [p[1] for _sk, _col, pts in painted for p in pts]
    margin = 36
    min_sx, max_sx = min(xs), max(xs)
    min_sy, max_sy = min(ys), max(ys)
    width = int(max_sx - min_sx + margin * 2)
    height = int(max_sy - min_sy + margin * 2)
    img = Image.new("RGB", (width, height), "#5a8f55")
    draw = ImageDraw.Draw(img)
    for _sk, col, pts in painted:
        draw.polygon([(p[0] - min_sx + margin, p[1] - min_sy + margin) for p in pts], fill=col)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(OUT_PATH, optimize=True)
    META_PATH.write_text(
        json.dumps({"width": width, "height": height, "iso_scale": DETAIL_SCALE}, indent=2),
        encoding="utf-8",
    )
    print(f"Wrote {OUT_PATH} ({width}×{height})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
