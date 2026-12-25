#!/usr/bin/env python3
"""Project liman boats, motocross and the stadium pitch for the live overlay."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon
from church_stadium import stadium_pitches, stadium_polygons, stadium_tracks
from city_detail import city_frame_utm
from config import UTM_EPSG
from iso_math import iso_project
from liman_geom import clip_geom, iter_polygons, liman_polygon
from site_detail import fit_pitch_rect, motocross_lines, motocross_polygons

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
ISO_META = ROOT / "output" / "akkerman-modern.json"
TOP_META = ROOT / "output" / "akkerman-topdown.json"
OUT_PATH = ROOT / "output" / "scene_life.json"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
BOAT_COLORS = ["#e07a2f", "#d8c34a", "#3d7ea6", "#c44a38", "#4f8a4c"]
FORTRESS_UTM = (295474.5, 5119796.7)


def _iso_pt(x: float, y: float, meta: dict) -> list[float]:
    sx, sy = iso_project(x, y, 0.0, meta["ox"], meta["oy"])
    return [
        round(sx - meta["min_sx"] + meta["margin"], 1),
        round(sy - meta["min_sy"] + meta["margin"], 1),
    ]


def _top_pt(x: float, y: float, meta: dict) -> list[float]:
    px = meta["px_per_m"]
    return [
        round((x - meta["minx"]) * px, 1),
        round((meta["maxy"] - y) * px, 1),
    ]


def _pack_line(line: LineString, iso_meta: dict, top_meta: dict) -> dict:
    iso = []
    top = []
    for x, y in line.coords:
        iso.append(_iso_pt(x, y, iso_meta))
        top.append(_top_pt(x, y, top_meta))
    return {"i": iso, "t": top, "m": round(line.length, 1)}


def _water_samples(water, step: float = 36.0) -> list[tuple[float, float]]:
    fx, fy = FORTRESS_UTM
    minx, miny, maxx, maxy = water.bounds
    pts: list[tuple[float, float]] = []
    y = miny + step * 0.5
    row = 0
    shore = water.boundary
    while y < maxy:
        x = minx + step * 0.5 + (step * 0.35 if row % 2 else 0.0)
        while x < maxx:
            pt = Point(x, y)
            if (
                water.contains(pt)
                and pt.distance(Point(fx, fy)) < 2400
                and shore.distance(pt) < 220
            ):
                pts.append((x, y))
            x += step
        y += step
        row += 1
    pts.sort(key=lambda item: item[0])
    return pts


def _city_shore_path(water, frame) -> LineString | None:
    fx, fy = FORTRESS_UTM
    edge = frame.boundary.buffer(3.0)
    coords = []
    for poly in iter_polygons(water):
        for x, y in poly.exterior.coords:
            pt = Point(x, y)
            if pt.distance(Point(fx, fy)) < 2400 and not edge.contains(pt):
                coords.append((x, y))
    if len(coords) < 4:
        return None
    shore = LineString(coords)
    # Step each shore point into the water.
    wet = []
    for x, y in shore.coords:
        best = None
        for dx, dy in ((0, 42), (0, -42), (42, 0), (-42, 0), (30, 30), (-30, 30), (30, -30), (-30, -30)):
            cand = Point(x + dx, y + dy)
            if water.contains(cand):
                best = (cand.x, cand.y)
                break
        if best is not None:
            wet.append(best)
    if len(wet) < 4:
        return None
    line = LineString(wet).simplify(8.0, preserve_topology=True)
    return None if line.length < 80 else line


def _pitch_rect(data: dict) -> Polygon | None:
    stadiums = stadium_polygons(data)
    pitches = stadium_pitches(data, stadiums)
    if pitches:
        host = max(pitches, key=lambda poly: poly.area)
        return fit_pitch_rect(host)
    tracks = stadium_tracks(data, stadiums)
    if tracks:
        inner = max(tracks, key=lambda poly: poly.area).buffer(-8.2, join_style=2)
        parts = list(iter_polygons(inner))
        if parts:
            return fit_pitch_rect(max(parts, key=lambda poly: poly.area))
    if stadiums:
        return fit_pitch_rect(max(stadiums, key=lambda poly: poly.area).buffer(-18.0))
    return None


def main() -> int:
    for path in (OSM_PATH, ISO_META, TOP_META):
        if not path.exists():
            print(f"Missing {path}", file=sys.stderr)
            return 1

    data = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    iso_meta = json.loads(ISO_META.read_text(encoding="utf-8"))
    top_meta = json.loads(TOP_META.read_text(encoding="utf-8"))
    frame = city_frame_utm()
    liman = clip_geom(liman_polygon(data), frame)
    water = None
    if liman is not None:
        inset = liman.buffer(-16.0)
        water = inset if not inset.is_empty else liman

    samples = _water_samples(water) if water is not None else []
    boats = []
    step = max(1, len(samples) // 7)
    for i, (x, y) in enumerate(samples[::step][:7]):
        boats.append(
            {
                "i": _iso_pt(x, y, iso_meta),
                "t": _top_pt(x, y, top_meta),
                "c": BOAT_COLORS[i % len(BOAT_COLORS)],
            }
        )
    fish = [
        {"i": _iso_pt(x, y, iso_meta), "t": _top_pt(x, y, top_meta)}
        for x, y in samples[:: max(1, len(samples) // 18)][:18]
    ]
    raketa = None
    if water is not None:
        path = _city_shore_path(water, frame)
        if path is not None:
            raketa = _pack_line(path, iso_meta, top_meta)

    races = []
    moto = motocross_polygons(data)
    host = moto[0].buffer(6) if moto else None
    for line in motocross_lines(data):
        if line.length < 20:
            continue
        if host is not None and not line.intersects(host):
            continue
        clipped = line if host is None else line.intersection(host)
        parts = []
        if clipped.geom_type == "LineString":
            parts = [clipped]
        elif clipped.geom_type == "MultiLineString":
            parts = list(clipped.geoms)
        for part in parts:
            if part.length >= 20:
                races.append(_pack_line(part.simplify(1.2, preserve_topology=True), iso_meta, top_meta))

    pitch = None
    rect = _pitch_rect(data)
    if rect is not None and isinstance(rect, Polygon):
        corners = list(rect.exterior.coords)[:4]
        pitch = {
            "i": [_iso_pt(x, y, iso_meta) for x, y in corners],
            "t": [_top_pt(x, y, top_meta) for x, y in corners],
        }

    payload = {
        "iso": {"width": iso_meta["width"], "height": iso_meta["height"]},
        "top": {"width": top_meta["width"], "height": top_meta["height"]},
        "boats": boats,
        "fish": fish,
        "raketa": raketa,
        "races": races,
        "pitch": pitch,
    }
    OUT_PATH.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(
        f"Wrote {OUT_PATH} boats={len(boats)} fish={len(fish)} "
        f"races={len(races)} raketa={bool(raketa)} pitch={bool(pitch)}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
