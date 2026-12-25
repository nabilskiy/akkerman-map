#!/usr/bin/env python3
"""Trace 1793 Kauffer roads and rebuild Ottoman street and block polygons."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy import ndimage
from shapely.geometry import LineString, Point, Polygon, mapping, shape
from shapely.ops import unary_union
from shapely.validation import make_valid
from skimage.measure import find_contours, label, regionprops
from skimage.morphology import (
    binary_closing,
    binary_dilation,
    binary_opening,
    disk,
    skeletonize,
)

ROOT = Path(__file__).resolve().parent.parent
KAUFFER_PATH = ROOT / "output" / "kauffer-overlay.png"
FIG1_PATH = ROOT / "output" / "ottoman-overlay.png"
META_PATH = ROOT / "output" / "akkerman-topdown.json"
GEOJSON_PATH = ROOT / "data" / "akkerman-1770.geojson"
FORT_PATH = ROOT / "data" / "fortress.geojson"
OSM_PATH = ROOT / "output" / "osm.json"
PREVIEW_PATH = ROOT / "output" / "kauffer-streets-preview.png"
COMPARE_PATH = ROOT / "output" / "roads-compare.png"

WGS84 = "EPSG:4326"
CROP = (7100, 1150, 10680, 3480)
# Dense Greek and Armenian quarter on the georeferenced Kauffer sheet.
SE_WINDOW = (9380, 1820, 10180, 2620)
# Fortress south gate used as the Fig. 1 Kiliya control point.
KILIYA_GATE_PX = (9022.8, 1626.1)


def _px_to_utm(px: float, py: float, meta: dict) -> tuple[float, float]:
    return meta["minx"] + px / meta["px_per_m"], meta["maxy"] - py / meta["px_per_m"]


def _as_polygon(geom) -> Polygon | None:
    if geom is None or geom.is_empty:
        return None
    if not geom.is_valid:
        geom = make_valid(geom)
    if geom.geom_type == "Polygon":
        return geom
    if geom.geom_type == "MultiPolygon":
        return max(geom.geoms, key=lambda g: g.area)
    if geom.geom_type == "GeometryCollection":
        polys = [g for g in geom.geoms if g.geom_type == "Polygon"]
        return max(polys, key=lambda g: g.area) if polys else None
    return None


def _load_utm(kind: str) -> list:
    data = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    to_utm = Transformer.from_crs(WGS84, "EPSG:32636", always_xy=True)
    geoms = []
    for feat in data.get("features") or []:
        if (feat.get("properties") or {}).get("kind") != kind:
            continue
        geom = shape(feat["geometry"])
        if geom.geom_type == "Polygon":
            geoms.append(Polygon([to_utm.transform(x, y) for x, y in geom.exterior.coords]))
        elif geom.geom_type == "LineString":
            geoms.append(LineString([to_utm.transform(x, y) for x, y in geom.coords]))
        elif geom.geom_type == "Point":
            geoms.append(Point(*to_utm.transform(geom.x, geom.y)))
    return geoms


def _geom_parts(geom) -> list[Polygon]:
    if geom is None or geom.is_empty:
        return []
    if geom.geom_type == "Polygon":
        return [geom]
    return [part for part in getattr(geom, "geoms", []) if part.geom_type == "Polygon" and not part.is_empty]


def _fortress_moat_mass():
    if not OSM_PATH.exists():
        return None, None
    from fortress_detail import fortress_mass, fortress_moat
    from fortress_geom import build_fortress_parts
    from render_iso import load_osm

    parts = build_fortress_parts(load_osm(OSM_PATH))
    return fortress_moat(parts), fortress_mass(parts)


def _moat_ring_road(moat, mass, liman):
    if moat is None or moat.is_empty:
        return None
    ring = moat.buffer(7.2, join_style=2).difference(moat.buffer(1.1, join_style=2))
    if mass is not None and not mass.is_empty:
        ring = ring.difference(mass.buffer(0.8, join_style=2))
    if liman is not None and not liman.is_empty:
        ring = ring.difference(liman)
    if ring.is_empty:
        return None
    if not ring.is_valid:
        ring = make_valid(ring)
    return None if ring.is_empty else ring


def _raster_polys(polys: list[Polygon], meta: dict, shape_hw: tuple[int, int], x0: int, y0: int) -> np.ndarray:
    img = Image.new("L", (shape_hw[1], shape_hw[0]), 0)
    draw = ImageDraw.Draw(img)
    minx, maxy, ppm = meta["minx"], meta["maxy"], meta["px_per_m"]
    for poly in polys:
        pts = [((x - minx) * ppm - x0, (maxy - y) * ppm - y0) for x, y in poly.exterior.coords]
        if len(pts) >= 3:
            draw.polygon(pts, fill=255)
    return np.asarray(img) > 0


def dilate_px(mask: np.ndarray, radius: int) -> np.ndarray:
    if radius <= 0:
        return mask
    return ndimage.distance_transform_edt(~mask) <= radius


def _keep_large(mask: np.ndarray, min_size: int, connectivity: int = 2) -> np.ndarray:
    labeled = label(mask, connectivity=connectivity)
    keep = np.zeros_like(mask, dtype=bool)
    for region in regionprops(labeled):
        if region.area >= min_size:
            keep[labeled == region.label] = True
    return keep


def _drop_blobs(mask: np.ndarray, max_fill: float = 0.30, max_span: int = 52) -> np.ndarray:
    labeled = label(mask, connectivity=2)
    keep = np.zeros_like(mask, dtype=bool)
    for region in regionprops(labeled):
        minr, minc, maxr, maxc = region.bbox
        height, width = maxr - minr, maxc - minc
        fill = region.area / max(height * width, 1)
        if region.area < 28:
            continue
        if region.area > 2200 and fill > max_fill:
            continue
        if min(height, width) > max_span and fill > max_fill + 0.06:
            continue
        keep[labeled == region.label] = True
    return keep


def _thin_ribbons(mask: np.ndarray, max_half_width: int = 8) -> np.ndarray:
    if not mask.any():
        return mask
    core = skeletonize(mask)
    return binary_dilation(core, disk(max_half_width)) & mask


def _neighbor_count(skel: np.ndarray) -> np.ndarray:
    kernel = np.array([[1, 1, 1], [1, 0, 1], [1, 1, 1]], dtype=np.uint8)
    return ndimage.convolve(skel.astype(np.uint8), kernel, mode="constant")


def _prune_skeleton(skel: np.ndarray, min_len: int = 16) -> np.ndarray:
    out = skel.copy()
    for _ in range(10):
        nbr = _neighbor_count(out)
        ends = out & (nbr == 1)
        if not ends.any():
            break
        drop = np.zeros_like(out)
        ey, ex = np.where(ends)
        for y, x in zip(ey, ex):
            path = [(int(y), int(x))]
            prev = None
            cy, cx = int(y), int(x)
            while len(path) < min_len:
                nbrs = []
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        if dy == 0 and dx == 0:
                            continue
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < out.shape[0] and 0 <= nx < out.shape[1] and out[ny, nx]:
                            if prev is None or (ny, nx) != prev:
                                nbrs.append((ny, nx))
                if len(nbrs) != 1:
                    break
                prev = (cy, cx)
                cy, cx = nbrs[0]
                path.append((cy, cx))
            if len(path) < min_len and nbr[cy, cx] <= 1:
                for py, px in path:
                    drop[py, px] = True
        out[drop] = False
    return out


def _contour_component(component: np.ndarray, meta: dict, x0: int, y0: int, min_area: float) -> Polygon | None:
    contours = find_contours(component.astype(float), 0.5)
    if not contours:
        return None
    contour = max(contours, key=len)
    if len(contour) < 6:
        return None
    coords = [_px_to_utm(x0 + col, y0 + row, meta) for row, col in contour]
    poly = _as_polygon(Polygon(coords))
    if poly is None or poly.area < min_area:
        return None
    return poly.simplify(0.8, preserve_topology=True)


def _street_ribbons(street_mask: np.ndarray, meta: dict, x0: int, y0: int) -> list[Polygon]:
    """Split a connected street mesh into local ribbon polygons the renderer can fill."""
    polys: list[Polygon] = []
    step = 56
    pad = 6
    height, width = street_mask.shape
    for row in range(0, height, step):
        for col in range(0, width, step):
            r0, c0 = max(0, row - pad), max(0, col - pad)
            r1, c1 = min(height, row + step + pad), min(width, col + step + pad)
            tile = street_mask[r0:r1, c0:c1]
            if not tile.any():
                continue
            labeled = label(tile, connectivity=2)
            for region in regionprops(labeled):
                if region.area < 14:
                    continue
                component = np.zeros(tile.shape, dtype=bool)
                component[region.slice] = region.image
                poly = _contour_component(component, meta, x0 + c0, y0 + r0, min_area=12)
                if poly is not None and poly.area < 18000:
                    polys.append(poly)
    return polys


def _contour_blocks(mask: np.ndarray, meta: dict, x0: int, y0: int) -> list[Polygon]:
    polys: list[Polygon] = []
    labeled = label(mask)
    for region in regionprops(labeled):
        if region.area < 40:
            continue
        component = np.zeros(mask.shape, dtype=bool)
        minr, minc, maxr, maxc = region.bbox
        component[minr:maxr, minc:maxc] = region.image
        poly = _contour_component(component, meta, x0, y0, min_area=80)
        if poly is not None and 80 < poly.area < 800000:
            polys.append(poly)
    return polys


def _kauffer_channels(crop: np.ndarray) -> dict[str, np.ndarray]:
    rgb = crop[:, :, :3].astype(np.int16)
    valid = crop[:, :, 3] > 80
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = mx - mn
    gray = (r.astype(np.int16) + g.astype(np.int16) + b.astype(np.int16)) / 3.0
    red = valid & (r > 140) & (r > g + 30) & (r > b + 30)
    water = valid & (b > r + 8) & (b > g + 4) & (b > 90)
    garden = valid & (g > r + 14) & (g > b + 8) & (g > 120)
    return {
        "valid": valid,
        "r": r,
        "g": g,
        "b": b,
        "sat": sat,
        "gray": gray,
        "red": red,
        "water": water,
        "garden": garden,
    }


def extract_kauffer_roads(crop: np.ndarray, town_mask: np.ndarray, fort_mask: np.ndarray) -> np.ndarray:
    ch = _kauffer_channels(crop)
    r, g, b, sat, gray = ch["r"], ch["g"], ch["b"], ch["sat"], ch["gray"]
    yellow = (
        ch["valid"]
        & ~ch["red"]
        & ~ch["water"]
        & ~ch["garden"]
        & (r > 168)
        & (g > 138)
        & (b < 138)
        & (r > b + 38)
        & (g > b + 18)
        & (sat > 32)
        & (r < 228)
        & (g < 210)
    )
    yellow = binary_opening(yellow, disk(1))
    yellow = binary_closing(yellow, disk(3))
    yellow = _drop_blobs(yellow)
    yellow = _thin_ribbons(yellow, max_half_width=7)
    yellow = binary_closing(yellow, disk(2))
    yellow = _keep_large(yellow, 40, connectivity=2)

    pale_road = (
        ch["valid"]
        & town_mask
        & ~ch["red"]
        & ~fort_mask
        & (r > 178)
        & (g > 158)
        & (b < 188)
        & (r > b + 22)
        & (g > b + 8)
        & (sat > 26)
        & (sat < 115)
        & (r.astype(np.int16) + g.astype(np.int16) > 2 * b.astype(np.int16) + 28)
        & (gray > 155)
    )
    rb = (r.astype(np.int16) - b.astype(np.int16)).astype(np.float32)
    rb_med = ndimage.median_filter(rb, size=15)
    contrast = pale_road & ((rb > rb_med + 6) | dilate_px(yellow, 6))
    cand = binary_closing(binary_opening(yellow | contrast, disk(1)), disk(3))
    cand = _drop_blobs(cand, max_fill=0.34, max_span=48)
    cand = binary_closing(_thin_ribbons(cand, 7), disk(3))
    labeled = label(cand, connectivity=2)
    keep = np.zeros_like(cand)
    seed = dilate_px(yellow, 4)
    for region in regionprops(labeled):
        sl = region.slice
        comp = labeled[sl] == region.label
        if region.area < 36:
            continue
        touches = np.any(comp & seed[sl])
        minr, minc, maxr, maxc = region.bbox
        span = max(maxr - minr, maxc - minc)
        if touches or (region.area >= 80 and span >= 28):
            keep[sl][comp] = True
    return keep


def extract_se_corridors(
    crop: np.ndarray,
    crop_box: tuple[int, int, int, int],
    fort_mask: np.ndarray,
    liman_mask: np.ndarray,
) -> np.ndarray:
    ch = _kauffer_channels(crop)
    x0, y0, _x1, _y1 = crop_box
    sx0, sy0, sx1, sy1 = SE_WINDOW
    window = np.zeros(ch["valid"].shape, dtype=bool)
    window[max(0, sy0 - y0) : sy1 - y0, max(0, sx0 - x0) : sx1 - x0] = True
    red = ch["red"]
    built = dilate_px(red, 20)
    dens = ndimage.uniform_filter(red.astype(np.float32), size=31)
    med = ndimage.median_filter(ch["gray"].astype(np.float32), size=15)
    # Pale alleys in the dense quarter are brighter and less green than the yards.
    alley = (
        window
        & ch["valid"]
        & ~red
        & ~fort_mask
        & built
        & ~liman_mask
        & (ch["gray"] > 162)
        & (ch["g"].astype(np.int16) < ch["r"].astype(np.int16) + 18)
        & (ch["sat"] < 52)
        & ((ch["gray"] > med + 4) | (ch["gray"] > 185))
        & (dens > 0.03)
    )
    alley = binary_opening(alley, disk(1))
    alley = binary_closing(alley, disk(2))
    alley = _thin_ribbons(alley, max_half_width=5)
    alley = _drop_blobs(alley, max_fill=0.42, max_span=40)
    return _keep_large(alley, 18, connectivity=2)


def extract_fig1_black_streets(shape_hw: tuple[int, int], crop: tuple[int, int, int, int]) -> np.ndarray:
    if not FIG1_PATH.exists():
        return np.zeros(shape_hw, dtype=bool)
    overlay = np.asarray(Image.open(FIG1_PATH).convert("RGBA"))
    x0, y0, x1, y1 = crop
    piece = overlay[y0:y1, x0:x1]
    rgb = piece[:, :, :3].astype(np.int16)
    valid = piece[:, :, 3] > 40
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    red = valid & (r > 140) & (r > g + 20) & (r > b + 10)
    black = valid & (r < 88) & (g < 88) & (b < 88) & ~red
    black = binary_closing(black, disk(1))
    return black


def _liman_mask(meta: dict, shape_hw: tuple[int, int], x0: int, y0: int) -> np.ndarray:
    if not OSM_PATH.exists():
        return np.zeros(shape_hw, dtype=bool)
    sys.path.insert(0, str(ROOT / "tools"))
    from liman_geom import liman_polygon

    liman = liman_polygon(json.loads(OSM_PATH.read_text(encoding="utf-8")))
    if liman is None or liman.is_empty:
        return np.zeros(shape_hw, dtype=bool)
    parts = [liman] if liman.geom_type == "Polygon" else [g for g in liman.geoms if g.geom_type == "Polygon"]
    return _raster_polys(parts, meta, shape_hw, x0, y0)


def _fortress_mask(meta: dict, shape_hw: tuple[int, int], x0: int, y0: int) -> np.ndarray:
    if not FORT_PATH.exists():
        return np.zeros(shape_hw, dtype=bool)
    fort = json.loads(FORT_PATH.read_text(encoding="utf-8"))
    to_utm = Transformer.from_crs(WGS84, "EPSG:32636", always_xy=True)
    fort_polys = []
    for feat in fort.get("features") or []:
        kind = (feat.get("properties") or {}).get("kind")
        if kind not in {"courtyard_citadel", "courtyard_military", "courtyard_civil", "citadel"}:
            continue
        geom = shape(feat["geometry"])
        if geom.geom_type == "Polygon":
            fort_polys.append(Polygon([to_utm.transform(x, y) for x, y in geom.exterior.coords]).buffer(3.0))
    if not fort_polys:
        return np.zeros(shape_hw, dtype=bool)
    fort_union = unary_union(fort_polys)
    fort_parts = [fort_union] if fort_union.geom_type == "Polygon" else [g for g in fort_union.geoms if g.geom_type == "Polygon"]
    return _raster_polys(fort_parts, meta, shape_hw, x0, y0)


def _connect_point(skel: np.ndarray, gx: float, gy: float, max_dist: float) -> np.ndarray:
    if not skel.any():
        return skel
    ys, xs = np.where(skel)
    dist = (xs - gx) ** 2 + (ys - gy) ** 2
    idx = int(np.argmin(dist))
    if dist[idx] > max_dist ** 2:
        return skel
    x1, y1 = int(xs[idx]), int(ys[idx])
    steps = int(max(abs(x1 - gx), abs(y1 - gy))) + 1
    out = skel.copy()
    for t in range(steps + 1):
        x = int(round(gx + (x1 - gx) * t / steps))
        y = int(round(gy + (y1 - gy) * t / steps))
        if 0 <= y < out.shape[0] and 0 <= x < out.shape[1]:
            out[y, x] = True
    return out


def _connect_gates(skel: np.ndarray, meta: dict, x0: int, y0: int) -> np.ndarray:
    minx, maxy, ppm = meta["minx"], meta["maxy"], meta["px_per_m"]
    out = skel
    for gate in _load_utm("gate"):
        gx = (gate.x - minx) * ppm - x0
        gy = (maxy - gate.y) * ppm - y0
        out = _connect_point(out, gx, gy, 110)
    kx, ky = KILIYA_GATE_PX
    out = _connect_point(out, kx - x0, ky - y0, 90)
    return out


def trace_streets_and_blocks() -> tuple[list[Polygon], list[Polygon], np.ndarray, tuple[int, int, int, int]]:
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    Image.MAX_IMAGE_PIXELS = None
    overlay = np.asarray(Image.open(KAUFFER_PATH).convert("RGBA"))
    x0, y0, x1, y1 = CROP
    crop = overlay[y0:y1, x0:x1]
    ch = _kauffer_channels(crop)

    town_polys = _load_utm("town")
    town = unary_union(town_polys) if town_polys else None
    town_raw = np.ones(ch["valid"].shape, dtype=bool)
    if town is not None:
        town_parts = [town] if town.geom_type == "Polygon" else list(town.geoms)
        town_raw = _raster_polys(town_parts, meta, ch["valid"].shape, x0, y0)
    town_mask = dilate_px(town_raw, 110)
    fort_mask = _fortress_mask(meta, ch["valid"].shape, x0, y0)
    liman = _liman_mask(meta, ch["valid"].shape, x0, y0)

    print("Extracting Kauffer roads…", file=sys.stderr)
    roads = extract_kauffer_roads(crop, town_mask, fort_mask)
    se = extract_se_corridors(crop, CROP, fort_mask, liman)
    kauffer = roads | se
    print(f"  roads={int(roads.sum())} se={int(se.sum())}", file=sys.stderr)

    # Keep approach roads that leave the Fig. 1 town polygon.
    road_reach = dilate_px(town_raw, 40) | dilate_px(kauffer & dilate_px(town_raw, 90), 220)
    land = (
        ch["valid"]
        & road_reach
        & ~fort_mask
        & ~(liman & ~dilate_px(kauffer, 4))
        & ~(ch["water"] & ~dilate_px(kauffer, 2))
    )

    kauffer = binary_closing(kauffer & land, disk(4))
    kauffer_skel = _prune_skeleton(skeletonize(kauffer), min_len=14)

    fig1 = extract_fig1_black_streets(kauffer.shape, CROP) & land
    fig1_skel = skeletonize(binary_closing(fig1, disk(1)))
    # Fill gaps from Fig. 1 only where the two sheets already share an axis.
    fig1_fill = fig1_skel & dilate_px(kauffer_skel, 8)
    merged = _keep_large(kauffer_skel | fig1_fill, 28, connectivity=2)
    merged = _connect_gates(merged, meta, x0, y0)
    merged = _prune_skeleton(merged, min_len=12)
    street_mask = dilate_px(merged, 2) & land
    street_mask = _keep_large(street_mask, 24, connectivity=2)

    # Kauffer draws the fortress schematically, so the traced moat road sits off
    # the real OSM ditch. Keep the fortress fixed and put that street on the moat.
    moat, mass = _fortress_moat_mass()
    liman_geom = None
    if OSM_PATH.exists():
        from liman_geom import liman_polygon

        liman_geom = liman_polygon(json.loads(OSM_PATH.read_text(encoding="utf-8")))
    ring = _moat_ring_road(moat, mass, liman_geom)
    if moat is not None and ring is not None:
        ppm = meta["px_per_m"]
        moat_mask = _raster_polys(_geom_parts(moat), meta, street_mask.shape, x0, y0)
        ring_mask = _raster_polys(_geom_parts(ring), meta, street_mask.shape, x0, y0)
        near_moat = dilate_px(moat_mask, int(round(34 * ppm)))
        gate_keep = np.zeros(street_mask.shape, dtype=bool)
        minx, maxy = meta["minx"], meta["maxy"]
        for gate in _load_utm("gate"):
            gx = int(round((gate.x - minx) * ppm - x0))
            gy = int(round((maxy - gate.y) * ppm - y0))
            if 0 <= gy < gate_keep.shape[0] and 0 <= gx < gate_keep.shape[1]:
                gate_keep[gy, gx] = True
        kx, ky = KILIYA_GATE_PX
        kgx, kgy = int(round(kx - x0)), int(round(ky - y0))
        if 0 <= kgy < gate_keep.shape[0] and 0 <= kgx < gate_keep.shape[1]:
            gate_keep[kgy, kgx] = True
        gate_keep = dilate_px(gate_keep, int(round(16 * ppm)))
        shifted = street_mask & near_moat & ~dilate_px(ring_mask, 2) & ~gate_keep
        street_mask = (street_mask & ~shifted) | ring_mask
        street_mask = binary_closing(street_mask, disk(5))
        street_mask = _keep_large(street_mask, 24, connectivity=2)
        print(
            f"  moat ring={int(ring_mask.sum())} removed shifted={int(shifted.sum())}",
            file=sys.stderr,
        )

    print(f"  street pixels={int(street_mask.sum())}", file=sys.stderr)
    streets = _street_ribbons(street_mask, meta, x0, y0)

    walls = _load_utm("outer_wall")
    block_mask = land & ~dilate_px(street_mask, 3)
    if walls:
        wall_u = unary_union([w.buffer(5.0) if w.geom_type == "LineString" else w for w in walls])
        wall_parts = [wall_u] if wall_u.geom_type == "Polygon" else [g for g in getattr(wall_u, "geoms", []) if g.geom_type == "Polygon"]
        if wall_parts:
            wall_mask = _raster_polys(wall_parts, meta, street_mask.shape, x0, y0)
            block_mask &= ~dilate_px(wall_mask, 2)
    gardens = _load_utm("garden")
    if gardens:
        garden_u = unary_union(gardens)
        garden_parts = [garden_u] if garden_u.geom_type == "Polygon" else [g for g in garden_u.geoms if g.geom_type == "Polygon"]
        if garden_parts:
            block_mask &= ~_raster_polys(garden_parts, meta, street_mask.shape, x0, y0)
    blocks = _contour_blocks(block_mask, meta, x0, y0)
    return streets, blocks, street_mask, CROP


def write_streets(streets: list[Polygon], blocks: list[Polygon]) -> None:
    to_ll = Transformer.from_crs("EPSG:32636", WGS84, always_xy=True)
    data = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    features = [
        feat
        for feat in data.get("features") or []
        if (feat.get("properties") or {}).get("kind") not in {"street", "block"}
    ]
    for poly in streets:
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": "street", "name": ""},
                "geometry": mapping(Polygon([to_ll.transform(x, y) for x, y in poly.exterior.coords])),
            }
        )
    for poly in blocks:
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": "block", "name": ""},
                "geometry": mapping(Polygon([to_ll.transform(x, y) for x, y in poly.exterior.coords])),
            }
        )
    GEOJSON_PATH.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")


def write_preview(street_mask: np.ndarray, crop: tuple[int, int, int, int]) -> None:
    overlay = Image.open(KAUFFER_PATH).convert("RGB")
    preview = overlay.crop(crop)
    arr = np.asarray(preview).copy()
    arr[street_mask] = (220, 40, 30)
    Image.fromarray(arr).save(PREVIEW_PATH)


def write_compare() -> None:
    Image.MAX_IMAGE_PIXELS = None
    top = Image.open(ROOT / "output" / "akkerman-ottoman-topdown.png").convert("RGBA")
    fig = Image.open(FIG1_PATH).convert("RGBA")
    kauffer = Image.open(KAUFFER_PATH).convert("RGBA")
    fig.putalpha(fig.getchannel("A").point(lambda a: int(a * 0.42)))
    kauffer.putalpha(kauffer.getchannel("A").point(lambda a: int(a * 0.48)))
    frame = Image.alpha_composite(top, fig)
    frame = Image.alpha_composite(frame, kauffer).convert("RGB")
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    geo = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    to_utm = Transformer.from_crs(WGS84, "EPSG:32636", always_xy=True)
    draw = ImageDraw.Draw(frame)
    minx, maxy, ppm = meta["minx"], meta["maxy"], meta["px_per_m"]
    for feat in geo.get("features") or []:
        if (feat.get("properties") or {}).get("kind") != "street":
            continue
        geom = shape(feat["geometry"])
        if geom.geom_type != "Polygon":
            continue
        pts = []
        for lon, lat in geom.exterior.coords:
            x, y = to_utm.transform(lon, lat)
            pts.append(((x - minx) * ppm, (maxy - y) * ppm))
        if len(pts) >= 3:
            draw.line(pts + [pts[0]], fill=(220, 30, 20), width=2)
    x0, y0, x1, y1 = CROP
    frame.crop((x0 - 80, y0 - 40, x1 + 80, y1 + 80)).save(COMPARE_PATH)


def main() -> int:
    if not KAUFFER_PATH.exists() or not GEOJSON_PATH.exists():
        print("Missing Kauffer overlay or Ottoman GeoJSON", file=sys.stderr)
        return 1
    streets, blocks, street_mask, crop = trace_streets_and_blocks()
    write_streets(streets, blocks)
    write_preview(street_mask, crop)
    write_compare()
    print(f"Wrote streets={len(streets)} blocks={len(blocks)}", file=sys.stderr)
    print(f"Wrote {PREVIEW_PATH}", file=sys.stderr)
    print(f"Wrote {COMPARE_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
