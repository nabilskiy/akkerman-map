#!/usr/bin/env python3
"""Project walkable and driveable OSM paths onto the isometric and top-down maps."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString
from shapely.ops import unary_union

from config import UTM_EPSG
from iso_math import iso_project

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
ISO_META = ROOT / "output" / "akkerman-modern.json"
TOP_META = ROOT / "output" / "akkerman-topdown.json"
OUT_PATH = ROOT / "output" / "street_life.json"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"

DRIVE = {
    "primary",
    "secondary",
    "tertiary",
    "residential",
    "unclassified",
    "living_street",
}
WALK = {"footway", "path", "pedestrian", "steps", "cycleway"}
ROAD_WIDTH = {
    "primary": 14.0,
    "secondary": 11.0,
    "tertiary": 9.0,
    "residential": 6.0,
    "unclassified": 6.0,
    "living_street": 5.0,
}
MIN_LEN_M = 14.0


def _utm_line(geom: list[dict], to_utm: Transformer) -> LineString | None:
    if not geom or len(geom) < 2:
        return None
    coords = [to_utm.transform(pt["lon"], pt["lat"]) for pt in geom]
    line = LineString(coords)
    if line.length < MIN_LEN_M:
        return None
    return line.simplify(0.7, preserve_topology=True)


def _iso_pts(line: LineString, meta: dict) -> list[list[float]]:
    pts = []
    for x, y in line.coords:
        sx, sy = iso_project(x, y, 0.0, meta["ox"], meta["oy"])
        pts.append(
            [
                round(sx - meta["min_sx"] + meta["margin"], 1),
                round(sy - meta["min_sy"] + meta["margin"], 1),
            ]
        )
    return pts


def _top_pts(line: LineString, meta: dict) -> list[list[float]]:
    px = meta["px_per_m"]
    pts = []
    for x, y in line.coords:
        pts.append(
            [
                round((x - meta["minx"]) * px, 1),
                round((meta["maxy"] - y) * px, 1),
            ]
        )
    return pts


def _parts(geom) -> list[LineString]:
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == "LineString":
        return [geom] if geom.length >= MIN_LEN_M else []
    if geom.geom_type == "MultiLineString":
        return [g for g in geom.geoms if g.length >= MIN_LEN_M]
    if geom.geom_type == "GeometryCollection":
        out: list[LineString] = []
        for g in geom.geoms:
            out.extend(_parts(g))
        return out
    return []


def _offset_sidewalks(line: LineString, width: float) -> list[LineString]:
    dist = width * 0.5 + 1.15
    walks: list[LineString] = []
    for side in ("left", "right"):
        try:
            off = line.parallel_offset(dist, side, join_style=2)
        except Exception:
            continue
        walks.extend(_parts(off))
    return walks


def _pack(line: LineString, iso_meta: dict, top_meta: dict, kind: str) -> dict:
    return {
        "k": kind,
        "m": round(line.length, 1),
        "i": _iso_pts(line, iso_meta),
        "t": _top_pts(line, top_meta),
    }


def main() -> int:
    for path in (OSM_PATH, ISO_META, TOP_META):
        if not path.exists():
            print(f"Missing {path}", file=sys.stderr)
            return 1

    data = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    iso_meta = json.loads(ISO_META.read_text(encoding="utf-8"))
    top_meta = json.loads(TOP_META.read_text(encoding="utf-8"))
    to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

    roads: list[dict] = []
    walks: list[dict] = []
    sidewalks: list[LineString] = []
    road_lines: list[LineString] = []
    walk_lines: list[tuple[LineString, str, dict]] = []

    for el in data.get("elements") or []:
        if el.get("type") != "way":
            continue
        tags = el.get("tags") or {}
        hw = tags.get("highway")
        if not hw:
            continue
        if tags.get("area") == "yes":
            continue
        line = _utm_line(el.get("geometry") or [], to_utm)
        if line is None:
            continue
        if hw in DRIVE:
            road_lines.append(line)
            roads.append(_pack(line, iso_meta, top_meta, hw))
            if tags.get("sidewalk") != "no":
                sidewalks.extend(_offset_sidewalks(line, ROAD_WIDTH.get(hw, 6.0)))
        elif hw in WALK:
            walk_lines.append((line, hw, tags))

    road_mass = unary_union(road_lines) if road_lines else None

    def far_from_road(line: LineString, gap: float) -> bool:
        if road_mass is None:
            return True
        samples = [line.interpolate(t, normalized=True).distance(road_mass) for t in (0.2, 0.5, 0.8)]
        return min(samples) >= gap

    for line, hw, tags in walk_lines:
        crossing = tags.get("footway") == "crossing" or hw == "steps"
        if crossing or far_from_road(line, 1.8):
            walks.append(_pack(line, iso_meta, top_meta, hw))

    for part in sidewalks:
        if part.length >= MIN_LEN_M and far_from_road(part, 2.2):
            walks.append(_pack(part, iso_meta, top_meta, "sidewalk"))

    payload = {
        "iso": {"width": iso_meta["width"], "height": iso_meta["height"]},
        "top": {"width": top_meta["width"], "height": top_meta["height"]},
        "iso_scale": iso_meta.get("iso_scale", 3.2),
        "roads": roads,
        "walks": walks,
    }
    OUT_PATH.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    print(
        f"Wrote {OUT_PATH} roads={len(roads)} walks={len(walks)} "
        f"size={OUT_PATH.stat().st_size}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
