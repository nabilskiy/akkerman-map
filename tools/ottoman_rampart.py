"""Trace the outer rampart and city gates of Ottoman Akkerman."""

from __future__ import annotations

import json
import math
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy import ndimage
from shapely.geometry import LineString, Point, Polygon, mapping, shape
from shapely.ops import unary_union
from skimage.measure import label
from skimage.morphology import binary_closing, binary_dilation, disk, skeletonize

ROOT = Path(__file__).resolve().parent.parent
OVERLAY_PATH = ROOT / "output" / "ottoman-overlay.png"
META_PATH = ROOT / "output" / "akkerman-topdown.json"
GEOJSON_PATH = ROOT / "data" / "akkerman-1770.geojson"
FORT_PATH = ROOT / "data" / "fortress.geojson"

WGS84 = "EPSG:4326"
GATE_HALF_M = 9.0
WALL_WIDTH_M = 4.2
ROAD_HALF_M = 2.6
# Gate marks on the georeferenced Fig. 1 overlay, top-down pixels.
GATES = (
    ("Бендерські ворота", 7666, 2578),
    ("Татарбунарські ворота", 7952, 3088),
    ("Ворота на Катаржу", 9704, 2734),
)
# Main roads that cross those gates, traced on the same overlay.
GATE_ROADS = (
    ((7524, 2620), (7588, 2602), (7666, 2578), (7742, 2554), (7812, 2534)),
    ((7936, 2936), (7926, 3004), (7920, 3056), (7952, 3088), (7994, 3120), (8052, 3154), (8104, 3168)),
    ((9672, 2624), (9688, 2686), (9704, 2734), (9736, 2796), (9776, 2862)),
)


def _draw_lonlat_poly(draw: ImageDraw.ImageDraw, geom, meta: dict, x0: int, y0: int, to_utm: Transformer) -> None:
    if geom.geom_type == "Polygon":
        pts = []
        for lon, lat in geom.exterior.coords:
            x, y = to_utm.transform(lon, lat)
            pts.append(((x - meta["minx"]) * meta["px_per_m"] - x0, (meta["maxy"] - y) * meta["px_per_m"] - y0))
        if len(pts) >= 3:
            draw.polygon(pts, fill=255)
    elif geom.geom_type == "MultiPolygon":
        for part in geom.geoms:
            _draw_lonlat_poly(draw, part, meta, x0, y0, to_utm)


def _frag_coords(mask: np.ndarray) -> list[tuple[float, float]] | None:
    skel = skeletonize(mask)
    pts = list(zip(*np.where(skel)))
    if len(pts) < 8:
        return None
    index = {pt: i for i, pt in enumerate(pts)}
    nbrs: list[list[int]] = [[] for _ in pts]
    dirs = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]
    for i, (y, x) in enumerate(pts):
        for dy, dx in dirs:
            j = index.get((y + dy, x + dx))
            if j is not None:
                nbrs[i].append(j)
    ends = [i for i, links in enumerate(nbrs) if len(links) == 1] or [0]
    start = ends[0]
    prev: dict[int, int | None] = {start: None}
    queue = deque([start])
    while queue:
        cur = queue.popleft()
        for nxt in nbrs[cur]:
            if nxt not in prev:
                prev[nxt] = cur
                queue.append(nxt)
    best: list[int] | None = None
    for end in ends:
        if end not in prev:
            continue
        path: list[int] = []
        cur: int | None = end
        while cur is not None:
            path.append(cur)
            cur = prev[cur]
        path.reverse()
        if best is None or len(path) > len(best):
            best = path
    if not best:
        return None
    return [(float(pts[i][1]), float(pts[i][0])) for i in best]


def _ang_diff(a: float, b: float) -> float:
    delta = abs(a - b) % math.pi
    return min(delta, math.pi - delta)


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _orient(chain_tip: tuple[float, float], coords: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if _dist(coords[-1], chain_tip) < _dist(coords[0], chain_tip):
        return list(reversed(coords))
    return list(coords)


def _px_to_utm(px: float, py: float, meta: dict, x0: int, y0: int) -> tuple[float, float]:
    x = meta["minx"] + (px + x0) / meta["px_per_m"]
    y = meta["maxy"] - (py + y0) / meta["px_per_m"]
    return x, y


def trace_rampart() -> tuple[list[LineString], list[tuple[str, Point]]]:
    Image.MAX_IMAGE_PIXELS = None
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    to_utm = Transformer.from_crs(WGS84, meta["crs"], always_xy=True)
    overlay = np.asarray(Image.open(OVERLAY_PATH).convert("RGBA"))
    valid = overlay[:, :, 3] > 40
    ys, xs = np.where(valid)
    pad = 8
    x0 = max(0, int(xs.min()) - pad)
    y0 = max(0, int(ys.min()) - pad)
    x1 = min(overlay.shape[1], int(xs.max()) + pad)
    y1 = min(overlay.shape[0], int(ys.max()) + pad)
    crop = overlay[y0:y1, x0:x1]
    valid_c = crop[:, :, 3] > 40
    rgb = crop[:, :, :3].astype(np.int16)
    red, green, blue = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    black = valid_c & (red < 90) & (green < 90) & (blue < 90)
    thick = binary_closing(ndimage.distance_transform_edt(black) >= 1.7, disk(2))

    geo = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    interior_img = Image.new("L", (crop.shape[1], crop.shape[0]), 0)
    draw = ImageDraw.Draw(interior_img)
    for feat in geo.get("features") or []:
        kind = (feat.get("properties") or {}).get("kind")
        if kind not in {"house", "street", "block"}:
            continue
        _draw_lonlat_poly(draw, shape(feat["geometry"]), meta, x0, y0, to_utm)
    interior = binary_dilation(np.asarray(interior_img) > 0, disk(10))

    fort = json.loads(FORT_PATH.read_text(encoding="utf-8"))
    fort_img = Image.new("L", (crop.shape[1], crop.shape[0]), 0)
    fort_draw = ImageDraw.Draw(fort_img)
    for feat in fort.get("features") or []:
        kind = (feat.get("properties") or {}).get("kind")
        if kind not in {
            "wall",
            "tower",
            "citadel",
            "moat",
            "courtyard_citadel",
            "courtyard_military",
            "courtyard_civil",
        }:
            continue
        _draw_lonlat_poly(fort_draw, shape(feat["geometry"]), meta, x0, y0, to_utm)
    fort_mask = binary_dilation(np.asarray(fort_img) > 0, disk(16))

    cand = thick & ~interior & ~fort_mask
    labeled = label(cand)
    iy, ix = np.where(interior)
    cx, cy = float(ix.mean()), float(iy.mean())

    arc: list[tuple[float, float, list[tuple[float, float]], float, float]] = []
    roads: list[LineString] = []
    for region in range(1, int(labeled.max()) + 1):
        mask = labeled == region
        yy, xx = np.where(mask)
        if len(xx) < 60:
            continue
        if max(int(xx.max() - xx.min()), int(yy.max() - yy.min())) < 35:
            continue
        coords = _frag_coords(mask)
        if not coords:
            continue
        mx = sum(p[0] for p in coords) / len(coords)
        my = sum(p[1] for p in coords) / len(coords)
        if mx < 1100 and my < 700:
            continue
        frag_ang = math.atan2(coords[-1][1] - coords[0][1], coords[-1][0] - coords[0][0])
        rad_ang = math.atan2(my - cy, mx - cx)
        outgoing = _ang_diff(frag_ang, rad_ang) < math.radians(35)
        utm = [_px_to_utm(px, py, meta, x0, y0) for px, py in coords]
        if outgoing:
            if len(utm) >= 2:
                roads.append(LineString(utm))
            continue
        arc.append((math.atan2(my - cy, mx - cx), math.hypot(mx - cx, my - cy), coords, mx, my))

    sectors: dict[int, tuple[float, float, list[tuple[float, float]], float, float]] = {}
    for ang, rad, coords, mx, my in arc:
        key = int((ang + math.pi) / math.radians(12))
        prev = sectors.get(key)
        if prev is None or rad > prev[1]:
            sectors[key] = (ang, rad, coords, mx, my)
    kept = sorted(sectors.values(), key=lambda item: item[0], reverse=True)
    if not kept:
        return [], []

    start = min(range(len(kept)), key=lambda i: kept[i][3] + 0.15 * kept[i][4])
    ordered = kept[start:] + kept[:start]
    if len(ordered) >= 3:
        # Drop a spur that sticks out and then doubles back.
        cleaned = [ordered[0]]
        for i in range(1, len(ordered) - 1):
            prev_mid = (cleaned[-1][3], cleaned[-1][4])
            cur_mid = (ordered[i][3], ordered[i][4])
            next_mid = (ordered[i + 1][3], ordered[i + 1][4])
            via = _dist(prev_mid, cur_mid) + _dist(cur_mid, next_mid)
            direct = _dist(prev_mid, next_mid)
            if via > direct * 1.55 and _dist(cur_mid, (cx, cy)) > _dist(next_mid, (cx, cy)) + 40:
                continue
            cleaned.append(ordered[i])
        cleaned.append(ordered[-1])
        ordered = cleaned

    chain: list[tuple[float, float]] = []
    for _ang, _rad, coords, _mx, _my in ordered:
        seq = list(coords)
        if chain:
            seq = _orient(chain[-1], seq)
        elif seq[0][1] > seq[-1][1]:
            seq = list(reversed(seq))
        if chain and _dist(chain[-1], seq[0]) > 2:
            chain.append(seq[0])
        chain.extend(seq)

    if len(chain) < 8:
        return [], []

    line = LineString([_px_to_utm(px, py, meta, x0, y0) for px, py in chain]).simplify(1.4, preserve_topology=True)
    if line.is_empty or line.length < 80:
        return [], []

    named_gates: list[tuple[str, Point]] = []
    for name, px, py in GATES:
        anchor = Point(*_px_to_utm(px - x0, py - y0, meta, x0, y0))
        named_gates.append((name, line.interpolate(line.project(anchor))))

    segments: list[LineString] = [line]
    for _name, gate in named_gates:
        next_segments: list[LineString] = []
        cutter = gate.buffer(GATE_HALF_M)
        for seg in segments:
            cut = seg.difference(cutter)
            if cut.is_empty:
                continue
            if cut.geom_type == "LineString":
                if cut.length > 12:
                    next_segments.append(cut)
            elif cut.geom_type == "MultiLineString":
                next_segments.extend(part for part in cut.geoms if part.length > 12)
        segments = next_segments
    return segments, named_gates


def _snap_to_ink(px: float, py: float, black: np.ndarray, radius: int = 10) -> tuple[float, float]:
    x = int(round(px))
    y = int(round(py))
    y0 = max(0, y - radius)
    y1 = min(black.shape[0], y + radius + 1)
    x0 = max(0, x - radius)
    x1 = min(black.shape[1], x + radius + 1)
    window = black[y0:y1, x0:x1]
    ys, xs = np.where(window)
    if len(xs) == 0:
        return float(px), float(py)
    dist = (xs + x0 - px) ** 2 + (ys + y0 - py) ** 2
    i = int(np.argmin(dist))
    return float(xs[i] + x0), float(ys[i] + y0)


def trace_gate_roads() -> list[Polygon]:
    Image.MAX_IMAGE_PIXELS = None
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    overlay = np.asarray(Image.open(OVERLAY_PATH).convert("RGBA"))
    rgb = overlay[:, :, :3].astype(np.int16)
    black = (overlay[:, :, 3] > 40) & (rgb[:, :, 0] < 115) & (rgb[:, :, 1] < 115) & (rgb[:, :, 2] < 115)
    roads: list[Polygon] = []
    for anchors in GATE_ROADS:
        coords = [_px_to_utm(*_snap_to_ink(px, py, black), meta, 0, 0) for px, py in anchors]
        line = LineString(coords)
        if line.length < 20:
            continue
        roads.append(line.buffer(ROAD_HALF_M, cap_style=2, join_style=2))
    return roads


def wall_polygon(line: LineString) -> Polygon:
    return line.buffer(WALL_WIDTH_M / 2, cap_style=2, join_style=2)


def gate_post_points(gate: Point, walls: list[LineString]) -> list[Point]:
    ends: list[Point] = []
    for line in walls:
        ends.append(Point(line.coords[0]))
        ends.append(Point(line.coords[-1]))
    near = sorted(ends, key=lambda pt: pt.distance(gate))[:2]
    return near


def _utm_poly_to_lonlat(poly: Polygon, to_ll: Transformer) -> list[list[float]]:
    return [list(to_ll.transform(x, y)) for x, y in poly.exterior.coords]


def write_rampart_geojson() -> tuple[int, int, int]:
    segments, gates = trace_rampart()
    roads = trace_gate_roads()
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    to_utm = Transformer.from_crs(WGS84, meta["crs"], always_xy=True)
    to_ll = Transformer.from_crs(meta["crs"], WGS84, always_xy=True)
    data = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    gate_clear = unary_union([pt.buffer(14.0) for _name, pt in gates]) if gates else None
    features = []
    for feat in data.get("features") or []:
        props = feat.get("properties") or {}
        kind = props.get("kind")
        if kind in {"outer_wall", "gate"} or props.get("gate_road"):
            continue
        if kind == "house" and gate_clear is not None:
            geom = shape(feat["geometry"])
            house = Polygon([to_utm.transform(x, y) for x, y in geom.exterior.coords])
            if house.intersects(gate_clear):
                continue
        features.append(feat)
    for line in segments:
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": "outer_wall", "name": "Вал"},
                "geometry": mapping(LineString([to_ll.transform(x, y) for x, y in line.coords])),
            }
        )
    for name, pt in gates:
        lon, lat = to_ll.transform(pt.x, pt.y)
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": "gate", "name": name},
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
            }
        )
    for road in roads:
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": "street", "name": "", "gate_road": True},
                "geometry": {"type": "Polygon", "coordinates": [_utm_poly_to_lonlat(road, to_ll)]},
            }
        )
    GEOJSON_PATH.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False),
        encoding="utf-8",
    )
    return len(segments), len(gates), len(roads)


if __name__ == "__main__":
    walls, gates, roads = write_rampart_geojson()
    print(f"Wrote rampart walls={walls} gates={gates} roads={roads}")
