#!/usr/bin/env python3
"""Digitize water, fortress, streets, houses and yards from the Kauffer sheet."""

from __future__ import annotations

import json
import sys
import time

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import ConvexHull
from shapely.geometry import LineString, Point, Polygon, mapping
from shapely.ops import unary_union
from shapely.validation import make_valid
from skimage.draw import polygon as draw_polygon
from skimage.measure import find_contours, label, regionprops
from skimage.morphology import (
    binary_closing,
    binary_dilation,
    binary_opening,
    disk,
    skeletonize,
)

from kauffer_scan import CROP_PATH, GEOJSON_PATH, META_PATH, PREVIEW_PATH, load_meta, m_to_crop, scan_to_m

# West of the town the sheet is open field and approach roads.
WEST_FIELD_X = 1580

# Fortress window on the original scan, around Itche Kalé.
FORT_SCAN = (3050, 400, 3920, 1220)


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


def _ring_coords(contour, meta: dict, row0: int = 0, col0: int = 0) -> list[tuple[float, float]]:
    x0, y0, _x1, _y1 = meta["crop"]
    return [scan_to_m(x0 + col0 + col, y0 + row0 + row, meta) for row, col in contour]


def _contour_poly(component: np.ndarray, meta: dict, min_pts: int = 6) -> Polygon | None:
    rows = np.flatnonzero(component.any(axis=1))
    cols = np.flatnonzero(component.any(axis=0))
    if len(rows) == 0 or len(cols) == 0:
        return None
    r0, r1 = int(rows[0]), int(rows[-1]) + 1
    c0, c1 = int(cols[0]), int(cols[-1]) + 1
    crop = component[r0:r1, c0:c1]
    # Pad so contours close when a region touches the crop or mask edge.
    pad = np.pad(crop, 1, constant_values=False)
    filled = ndimage.binary_fill_holes(pad)
    contours = find_contours(filled.astype(float), 0.5)
    if not contours:
        return None
    contour = max(contours, key=len)
    if len(contour) < min_pts:
        return None
    # Undo pad offset.
    contour = contour - 1.0
    holes = []
    hole_mask = filled & ~pad
    if hole_mask.any():
        for hole in find_contours(hole_mask.astype(float), 0.5):
            if len(hole) >= min_pts:
                holes.append(_ring_coords(hole - 1.0, meta, r0, c0))
    return _as_polygon(Polygon(_ring_coords(contour, meta, r0, c0), holes))


def _keep_large(mask: np.ndarray, min_size: int) -> np.ndarray:
    labeled = label(mask, connectivity=2)
    keep = np.zeros_like(mask, dtype=bool)
    counts = np.bincount(labeled.ravel())
    for lab, area in enumerate(counts):
        if lab and area >= min_size:
            keep[labeled == lab] = True
    return keep


def _region_mask(region, shape: tuple[int, int]) -> np.ndarray:
    component = np.zeros(shape, dtype=bool)
    minr, minc, maxr, maxc = region.bbox
    component[minr:maxr, minc:maxc] = region.image
    return component


def _polys_from_mask(mask: np.ndarray, meta: dict, min_area_px: int, min_pts: int, simplify: float) -> list[Polygon]:
    polys = []
    for region in regionprops(label(mask, connectivity=2)):
        if region.area < min_area_px:
            continue
        poly = _contour_poly(_region_mask(region, mask.shape), meta, min_pts=min_pts)
        if poly is None or poly.area <= 0:
            continue
        simple = poly.simplify(simplify, preserve_topology=True)
        if simple.geom_type == "Polygon" and not simple.is_empty:
            polys.append(simple)
        elif simple.geom_type == "MultiPolygon":
            polys.extend([g for g in simple.geoms if g.area > 0])
    return polys


def _channels(rgb: np.ndarray) -> dict[str, np.ndarray]:
    r = rgb[:, :, 0].astype(np.int16)
    g = rgb[:, :, 1].astype(np.int16)
    b = rgb[:, :, 2].astype(np.int16)
    gray = (r.astype(np.float32) + g + b) / 3.0
    red = (r > 145) & (r > g + 38) & (r > b + 32) & (g < 155)
    yellow = (
        (r > 158)
        & (g > 128)
        & (b < 148)
        & (r > b + 32)
        & (g > b + 16)
        & ((r - g) < 42)
        & (gray > 145)
        & ~red
    )
    cyan = (b > r + 8) & (b + 6 >= g) & (b > 105) & (g > 90)
    yard = (g > r + 10) & (g > b + 4) & (g > 112) & (r < 165) & ~red
    dark = gray < 90
    return {
        "r": r,
        "g": g,
        "b": b,
        "gray": gray,
        "red": red,
        "yellow": yellow,
        "cyan": cyan,
        "yard": yard,
        "dark": dark,
    }


def _fort_window(shape: tuple[int, int], meta: dict) -> np.ndarray:
    x0, y0, _x1, _y1 = meta["crop"]
    fx0, fy0, fx1, fy1 = FORT_SCAN
    win = np.zeros(shape, dtype=bool)
    win[max(0, fy0 - y0) : fy1 - y0, max(0, fx0 - x0) : fx1 - x0] = True
    return win


# Shore anchors in crop pixels, measured on the painted liman edge.
NORTH_SHORE = (
    (1490, 246),
    (1560, 252),
    (1600, 268),
    (1660, 322),
    (1700, 330),
    (1780, 360),
    (1860, 378),
    (1940, 402),
    (2020, 418),
    (2100, 428),
    (2180, 416),
    (2260, 444),
    (2340, 468),
    (2420, 492),
    (2500, 508),
    (2580, 522),
    (2660, 526),
    (2740, 512),
    (2820, 504),
    (2900, 500),
    (2980, 502),
    (3060, 518),
    (3140, 522),
    (3220, 510),
    (3300, 500),
    (3380, 512),
    (3460, 506),
    (3540, 502),
    (3610, 528),
)
EAST_SHORE = (
    (500, 3618),
    (540, 3634),
    (580, 3656),
    (620, 3678),
    (660, 3704),
    (700, 3722),
    (760, 3758),
    (820, 3780),
    (900, 3800),
    (980, 3814),
    (1060, 3820),
    (1140, 3816),
    (1220, 3834),
    (1300, 3856),
    (1380, 3884),
    (1460, 3912),
    (1540, 3936),
    (1620, 3934),
    (1700, 3942),
    (1780, 3948),
    (1860, 3946),
    (1940, 3984),
    (2020, 4008),
    (2100, 4038),
    (2180, 4062),
    (2260, 4066),
    (2340, 4080),
    (2369, 4084),
)


def _cyan_shore(ch: dict) -> np.ndarray:
    r, g, b, gray = ch["r"], ch["g"], ch["b"], ch["gray"]
    return (b > r + 14) & (b + 4 >= g) & (b > 118) & (g > 95) & (gray < 215)


def extract_water(ch: dict, meta: dict) -> tuple[list[Polygon], np.ndarray]:
    h, w = ch["gray"].shape
    cyan = _cyan_shore(ch)
    water = np.zeros((h, w), dtype=bool)

    nx = np.array([p[0] for p in NORTH_SHORE], dtype=float)
    ny = np.array([p[1] for p in NORTH_SHORE], dtype=float)
    x0, x1 = int(nx[0]), int(nx[-1])
    north = np.interp(np.arange(w), nx, ny)
    for x in range(x0, x1 + 1):
        expect = int(round(north[x]))
        y0, y1 = max(0, expect - 28), min(h, expect + 30)
        hits = np.flatnonzero(cyan[y0:y1, x])
        if len(hits) >= 3:
            north[x] = y0 + int(hits[-1])
    north = ndimage.median_filter(north, size=15)
    for x in range(x0, min(w, x1 + 1)):
        water[: int(north[x]) + 2, x] = True
    # The north-east liman is faded on the sheet, but it is still water.
    water[:500, min(w, x1) :] = True

    ey = np.array([p[0] for p in EAST_SHORE], dtype=float)
    ex = np.array([p[1] for p in EAST_SHORE], dtype=float)
    y0, y1 = int(ey[0]), min(h - 1, int(ey[-1]))
    east = np.interp(np.arange(h), ey, ex)
    for y in range(y0, y1 + 1):
        expect = int(round(east[y]))
        xa, xb = max(0, expect - 28), min(w, expect + 36)
        hits = np.flatnonzero(cyan[y, xa:xb])
        if len(hits) >= 3:
            east[y] = xa + int(hits[0])
    east = ndimage.median_filter(east, size=11)
    for y in range(y0, y1 + 1):
        water[y, max(0, int(east[y]) - 1) :] = True

    water = ndimage.binary_fill_holes(binary_closing(water, disk(2)))
    water = _keep_large(water, 4000)
    polys = _polys_from_mask(water, meta, min_area_px=2000, min_pts=12, simplify=1.2)
    return polys, water


def _crop_xy(poly: Polygon, meta: dict) -> tuple[float, float]:
    return m_to_crop(poly.centroid.x, poly.centroid.y, meta)


def extract_houses(ch: dict, fort_wall: np.ndarray, meta: dict) -> list[Polygon]:
    red = binary_opening(ch["red"], disk(1))
    red = binary_closing(red, disk(1))
    houses = []
    for region in regionprops(label(red, connectivity=2)):
        if region.area < 16 or region.area > 2400:
            continue
        minr, minc, maxr, maxc = region.bbox
        span = max(maxr - minr, maxc - minc)
        if span > 78:
            continue
        ratio = max(maxr - minr, maxc - minc) / max(min(maxr - minr, maxc - minc), 1)
        if region.area > 520 and ratio > 3.4:
            continue
        # Road wash in the west field is reddish and is not a house.
        if maxc < WEST_FIELD_X:
            continue
        component = _region_mask(region, red.shape)
        if fort_wall[component].mean() > 0.55:
            continue
        poly = _contour_poly(component, meta)
        if poly is None or poly.area < 5 or poly.area > 620:
            continue
        houses.append(poly.simplify(0.4, preserve_topology=True))
    return houses


def extract_yards(ch: dict, water_mask: np.ndarray, meta: dict) -> list[Polygon]:
    near = binary_dilation(ch["red"], disk(11))
    yard = binary_closing(ch["yard"] & near & ~ch["red"] & ~water_mask, disk(2))
    polys = []
    for region in regionprops(label(yard, connectivity=2)):
        if region.area < 36 or region.area > 8000:
            continue
        filled = ndimage.binary_fill_holes(_region_mask(region, yard.shape))
        poly = _contour_poly(filled, meta, min_pts=8)
        if poly is None or poly.area < 10 or poly.area > 2000:
            continue
        if _crop_xy(poly, meta)[0] < WEST_FIELD_X + 40:
            continue
        polys.append(poly.simplify(0.8, preserve_topology=True))
    return polys


def extract_gardens(ch: dict, yards: list[Polygon], water_mask: np.ndarray, meta: dict) -> list[Polygon]:
    garden = binary_closing(ch["yard"] & ~ch["red"] & ~water_mask, disk(3))
    garden = _keep_large(garden, 900)
    polys = []
    yard_union = unary_union(yards) if yards else None
    for region in regionprops(label(garden, connectivity=2)):
        if region.area < 900 or region.area > 50000:
            continue
        poly = _contour_poly(ndimage.binary_fill_holes(_region_mask(region, garden.shape)), meta, min_pts=10)
        if poly is None or poly.area < 180:
            continue
        if _crop_xy(poly, meta)[0] < WEST_FIELD_X + 40:
            continue
        if yard_union is not None and poly.intersection(yard_union).area > poly.area * 0.55:
            continue
        polys.append(poly.simplify(1.0, preserve_topology=True))
    return polys


def _interp_seed(waypoints: list[tuple[int, int]], x: int) -> float:
    xs = np.array([p[0] for p in waypoints], dtype=float)
    ys = np.array([p[1] for p in waypoints], dtype=float)
    return float(np.interp(x, xs, ys))


def _snap_path(
    waypoints: list[tuple[int, int]],
    x0: int,
    x1: int,
    score: np.ndarray,
    gray: np.ndarray,
    half: int,
    reject_dark: float | None = None,
) -> list[tuple[int, float]]:
    path = []
    for x in range(x0, x1):
        seed = _interp_seed(waypoints, x)
        a = max(0, int(round(seed - half)))
        c = min(gray.shape[0], int(round(seed + half)) + 1)
        col = score[a:c, x].copy()
        if reject_dark is not None:
            col[gray[a:c, x] < reject_dark] = -1e6
        ys = np.arange(a, c)
        pen = 0.18 * (ys - seed) ** 2
        yi = float(ys[np.argmax(col - pen)])
        path.append((x, yi))
    smooth = gaussian_filter1d([p[1] for p in path], 5)
    return [(path[i][0], float(smooth[i])) for i in range(len(path))]


def _path_poly(path: list[tuple[int, float]], meta: dict, width_px: float) -> Polygon | None:
    x0, y0, _x1, _y1 = meta["crop"]
    coords = [scan_to_m(x0 + x, y0 + y, meta) for x, y in path]
    if len(coords) < 2:
        return None
    line = LineString(coords)
    poly = line.buffer(width_px / meta["px_per_m"], cap_style=2, join_style=2)
    return _as_polygon(poly)


def extract_approach_roads(ch: dict, meta: dict) -> list[Polygon]:
    r, g, b, gray = ch["r"].astype(np.float32), ch["g"].astype(np.float32), ch["b"].astype(np.float32), ch["gray"]
    ochre = (r - b) + 0.35 * (g - b)
    local = ndimage.median_filter(gray, size=21)
    dark_score = local - gray
    # Crop-pixel seeds sit on the painted wash, below the French road names.
    tatar = _snap_path(
        [(12, 738), (200, 742), (400, 744), (600, 746), (800, 744), (1000, 742), (1200, 738), (1400, 734), (1600, 728), (1760, 722)],
        12,
        1780,
        ochre,
        gray,
        half=12,
        reject_dark=132,
    )
    bender = _snap_path(
        [(12, 1094), (200, 1096), (400, 1098), (600, 1100), (800, 1102), (1000, 1100), (1200, 1096), (1400, 1094), (1600, 1090), (1800, 1086)],
        12,
        1820,
        ochre,
        gray,
        half=11,
        reject_dark=118,
    )
    south = _snap_path(
        [(40, 1148), (200, 1152), (400, 1144), (600, 1136), (800, 1132), (1000, 1136), (1200, 1142), (1400, 1148), (1600, 1152), (1800, 1154)],
        40,
        1840,
        ochre,
        gray,
        half=12,
        reject_dark=118,
    )
    southwest = _snap_path(
        [(40, 1352), (200, 1388), (400, 1436), (600, 1480), (800, 1520), (1000, 1554), (1200, 1576), (1400, 1590), (1600, 1592)],
        40,
        1640,
        ochre,
        gray,
        half=12,
        reject_dark=124,
    )
    town_sw = _snap_path(
        [(1620, 1496), (1760, 1524), (1900, 1556), (2040, 1588), (2200, 1640), (2360, 1704), (2500, 1768)],
        1620,
        2520,
        ochre,
        gray,
        half=14,
        reject_dark=124,
    )
    grecs = _snap_path(
        [(2240, 1948), (2360, 1956), (2480, 1968), (2680, 1998), (2880, 2034), (3080, 2078), (3280, 2126), (3480, 2174)],
        2240,
        3520,
        dark_score,
        gray,
        half=12,
    )
    polys = []
    for path, width in (
        (tatar, 5.5),
        (bender, 7.5),
        (south, 8.0),
        (southwest, 5.5),
        (town_sw, 6.0),
        (grecs, 6.5),
    ):
        poly = _path_poly(path, meta, width)
        if poly is not None and poly.area > 20:
            polys.append(poly)
    return polys


def extract_streets(ch: dict, water_mask: np.ndarray, fort_block: np.ndarray, meta: dict) -> list[Polygon]:
    r, g, b, gray = ch["r"], ch["g"], ch["b"], ch["gray"]
    yellow = ch["yellow"] & ~water_mask
    thick = binary_opening(yellow, disk(7))
    ribbon = yellow & ~binary_dilation(thick, disk(2))
    # West field roads are traced from the painted wash in extract_approach_roads.
    west_road = np.zeros_like(yellow)
    # Pale alleys in the dense south-east quarter.
    se = np.zeros_like(yellow)
    se[1450:2280, 3050:4100] = True
    green = (g > r + 8) & (g > ch["b"] + 2)
    local_se = ndimage.median_filter(gray, size=15)
    pale = se & ~ch["red"] & ~water_mask & ~green & (gray > local_se + 10) & (gray > 155)
    pale = binary_closing(pale, disk(1))
    pale_thick = binary_opening(pale, disk(4))
    pale_rib = pale & ~binary_dilation(pale_thick, disk(1))
    street = binary_closing(ribbon | west_road | pale_rib, disk(3))
    street = street & ~fort_block & ~binary_dilation(water_mask, disk(2))
    street = _keep_large(street, 40)
    # Drop compact speckles; keep elongated road pieces.
    keep = np.zeros_like(street)
    for region in regionprops(label(street, connectivity=2)):
        minr, minc, maxr, maxc = region.bbox
        span = max(maxr - minr, maxc - minc)
        min_span = 90 if maxc < 1750 else 22
        min_area = 120 if maxc < 1750 else 48
        if region.area >= min_area and span >= min_span:
            keep[_region_mask(region, street.shape)] = True
    street = keep
    skel = skeletonize(street)
    ribbon = binary_dilation(skel, disk(2))
    polys = []
    for region in regionprops(label(ribbon, connectivity=2)):
        minr, minc, maxr, maxc = region.bbox
        span = max(maxr - minr, maxc - minc)
        if region.area < 28:
            continue
        if maxc < 1750 and (region.area < 90 or span < 70):
            continue
        poly = _contour_poly(_region_mask(region, ribbon.shape), meta, min_pts=6)
        if poly is None or poly.area < 6:
            continue
        polys.append(poly.simplify(0.7, preserve_topology=True))
    return polys


def _hull_mask(mask: np.ndarray) -> np.ndarray:
    ys, xs = np.where(mask)
    hull = np.zeros_like(mask)
    if len(xs) < 3:
        return hull
    pts = np.column_stack([xs, ys])
    verts = pts[ConvexHull(pts).vertices]
    rr, cc = draw_polygon(verts[:, 1], verts[:, 0], shape=mask.shape)
    hull[rr, cc] = True
    return hull


def _fill_small_holes(mask: np.ndarray, max_hole: int) -> np.ndarray:
    filled = np.zeros_like(mask)
    for region in regionprops(label(mask, connectivity=2)):
        component = _region_mask(region, mask.shape)
        closed = ndimage.binary_fill_holes(component)
        extra = closed & ~component
        filled |= closed if extra.sum() <= max_hole else component
    return filled


def _drop_small_holes(poly: Polygon, max_area: float) -> Polygon | None:
    if poly is None or poly.is_empty:
        return None
    holes = [hole for hole in poly.interiors if Polygon(hole).area >= max_area]
    return _as_polygon(Polygon(poly.exterior.coords, holes))


def _clean_layer(polys: list[Polygon], buf: float, min_area: float, max_hole: float) -> list[Polygon]:
    if not polys:
        return []
    merged = unary_union(polys)
    if merged.is_empty:
        return []
    if buf:
        merged = merged.buffer(buf, join_style=2)
    out = []
    geoms = [merged] if merged.geom_type == "Polygon" else list(getattr(merged, "geoms", []))
    for geom in geoms:
        if geom.geom_type != "Polygon" or geom.area < min_area:
            continue
        cleaned = _drop_small_holes(geom, max_hole)
        if cleaned is not None and cleaned.area >= min_area:
            out.append(cleaned.simplify(0.55, preserve_topology=True))
    return out


def extract_fortress(ch: dict, meta: dict) -> dict[str, list]:
    win = _fort_window(ch["red"].shape, meta)
    cyan = _cyan_shore(ch)
    water = binary_dilation(cyan, disk(5))
    red = binary_opening(ch["red"] & win, disk(1))

    blob = ndimage.binary_fill_holes(binary_closing(binary_dilation(red, disk(9)), disk(5))) & win
    labeled = label(blob, connectivity=2)
    body = np.zeros_like(win)
    if labeled.max():
        body = labeled == max(regionprops(labeled), key=lambda region: region.area).label
    dist_in = ndimage.distance_transform_edt(body)
    dist_out = ndimage.distance_transform_edt(~body)
    near_edge = (body & (dist_in <= 14)) | ((~body) & (dist_out <= 8))
    seed_walls = binary_closing(red & near_edge & win, disk(2))
    hull = _hull_mask(seed_walls) if seed_walls.any() else body
    if not hull.any():
        hull = body
    interior = ndimage.binary_erosion(hull, disk(6)) if hull.any() else np.zeros_like(win)

    dist_h_in = ndimage.distance_transform_edt(hull) if hull.any() else np.zeros(win.shape)
    dist_h_out = ndimage.distance_transform_edt(~hull) if hull.any() else np.zeros(win.shape)
    edge = (hull & (dist_h_in <= 12)) | ((~hull) & (dist_h_out <= 8))
    wall_mask = binary_closing(red & edge & win, disk(2))
    wall_mask = binary_dilation(wall_mask, disk(1))
    # Keep the inner wall between Itche Kalé and Diché Kalé when it is drawn in red.
    if interior.any():
        inner = red & interior & ~ndimage.binary_erosion(interior, disk(18))
        for region in regionprops(label(inner, connectivity=2)):
            minr, minc, maxr, maxc = region.bbox
            span = max(maxr - minr, maxc - minc)
            if region.area >= 40 and span >= 28:
                wall_mask[_region_mask(region, wall_mask.shape)] = True
    walls = _clean_layer(
        _polys_from_mask(wall_mask, meta, min_area_px=40, min_pts=8, simplify=0.6),
        buf=0.55,
        min_area=8,
        max_hole=40,
    )

    dark = binary_closing(ch["dark"] & win & ~water, disk(5))
    moat = dark & ~interior & (dist_h_out <= 24) & win & ~water
    moat = binary_closing(moat, disk(4))
    keep_moat = np.zeros_like(moat)
    near_curtain = binary_dilation(wall_mask | hull, disk(10))
    for region in regionprops(label(moat, connectivity=2)):
        if region.area < 80:
            continue
        component = _region_mask(region, moat.shape)
        if not np.any(component & near_curtain):
            continue
        keep_moat[component] = True
    moat = _fill_small_holes(keep_moat, 2200) & ~interior
    moat_polys = _clean_layer(
        _polys_from_mask(moat, meta, min_area_px=80, min_pts=8, simplify=0.7),
        buf=0.35,
        min_area=12,
        max_hole=80,
    )

    towers = []
    gates = []
    red = binary_opening(ch["red"] & win, disk(1))
    near_wall = binary_dilation(wall_mask, disk(4)) | binary_dilation(moat, disk(3))
    interior_core = ndimage.binary_erosion(interior, disk(9)) if interior.any() else np.zeros_like(win)
    for region in regionprops(label(red, connectivity=2)):
        if region.area < 20 or region.area > 280:
            continue
        minr, minc, maxr, maxc = region.bbox
        hh, ww = maxr - minr, maxc - minc
        if min(hh, ww) < 5:
            continue
        ratio = max(hh, ww) / max(min(hh, ww), 1)
        component = _region_mask(region, red.shape)
        if not np.any(component & near_wall):
            continue
        if interior_core.any() and component[interior_core].mean() > 0.45:
            continue
        poly = _contour_poly(component, meta)
        if poly is None:
            continue
        if ratio < 1.55 and 18 <= region.area <= 220:
            towers.append(poly.centroid)
        elif region.area >= 40:
            gates.append(poly.centroid)

    citadel = []
    if interior.any():
        north = np.zeros_like(interior)
        rows = np.where(interior.any(axis=1))[0]
        if len(rows):
            cut = rows[0] + int(0.42 * (rows[-1] - rows[0]))
            north[:cut, :] = True
        cit_mask = binary_closing(ch["red"] & interior & north, disk(2))
        citadel = _polys_from_mask(cit_mask, meta, min_area_px=80, min_pts=6, simplify=0.5)
        citadel = sorted(citadel, key=lambda p: p.area, reverse=True)[:1]

    courtyards = []
    if interior.any():
        court = interior & ~ch["red"] & ~wall_mask
        courtyards = _polys_from_mask(court, meta, min_area_px=300, min_pts=10, simplify=0.8)

    return {
        "wall": walls,
        "moat": moat_polys,
        "tower": towers,
        "gate": gates,
        "citadel": citadel,
        "courtyard": courtyards,
        "wall_mask": wall_mask,
        "block_mask": binary_dilation(moat | wall_mask, disk(2)),
    }


def _feature(kind: str, geom, name: str = "") -> dict:
    return {"type": "Feature", "properties": {"kind": kind, "name": name}, "geometry": mapping(geom)}


def write_preview(meta: dict, layers: dict) -> None:
    base = Image.open(CROP_PATH).convert("RGBA")
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay, "RGBA")
    colors = {
        "water": (30, 90, 200, 90),
        "street": (220, 160, 40, 170),
        "yard": (40, 140, 70, 110),
        "garden": (20, 120, 40, 90),
        "house": (200, 30, 20, 200),
        "moat": (20, 20, 20, 140),
        "wall": (160, 40, 40, 180),
        "citadel": (180, 20, 80, 200),
        "courtyard": (80, 80, 40, 70),
    }

    def ring(poly: Polygon):
        x0, y0, _x1, y1 = meta["crop"]
        ppm = meta["px_per_m"]
        return [((x * ppm + x0) - x0, y1 - y * ppm - y0) for x, y in poly.exterior.coords]

    def hole_ring(hole):
        x0, y0, _x1, y1 = meta["crop"]
        ppm = meta["px_per_m"]
        return [((x * ppm + x0) - x0, y1 - y * ppm - y0) for x, y in hole.coords]

    for kind in ("water", "garden", "yard", "street", "courtyard", "moat", "wall", "citadel", "house"):
        for geom in layers.get(kind, []):
            if geom.geom_type != "Polygon":
                continue
            pts = ring(geom)
            if len(pts) < 3:
                continue
            draw.polygon(pts, outline=colors[kind][:3] + (255,), fill=colors[kind])
            for hole in geom.interiors:
                hpts = hole_ring(hole)
                if len(hpts) >= 3:
                    draw.polygon(hpts, fill=(0, 0, 0, 0))
    for kind, color in (("tower", (255, 220, 40, 255)), ("gate", (255, 255, 255, 255))):
        for pt in layers.get(kind, []):
            cx, cy = m_to_crop(pt.x, pt.y, meta)
            draw.ellipse((cx - 4, cy - 4, cx + 4, cy + 4), outline=color, width=2)
    Image.alpha_composite(base, overlay).convert("RGB").save(PREVIEW_PATH)


def main() -> int:
    if not CROP_PATH.exists() or not META_PATH.exists():
        print("Run tools/prepare_kauffer_scan.py first", file=sys.stderr)
        return 1
    Image.MAX_IMAGE_PIXELS = None
    t0 = time.time()
    meta = load_meta()
    rgb = np.asarray(Image.open(CROP_PATH).convert("RGB"))
    ch = _channels(rgb)
    print(f"channels {time.time() - t0:.1f}s", file=sys.stderr)

    water, water_mask = extract_water(ch, meta)
    print(f"water {len(water)} {time.time() - t0:.1f}s", file=sys.stderr)
    water_mask = binary_dilation(water_mask, disk(1))

    fort = extract_fortress(ch, meta)
    print(
        f"fort walls={len(fort['wall'])} moat={len(fort['moat'])} towers={len(fort['tower'])} {time.time() - t0:.1f}s",
        file=sys.stderr,
    )
    houses = extract_houses(ch, fort["wall_mask"], meta)
    print(f"houses {len(houses)} {time.time() - t0:.1f}s", file=sys.stderr)
    yards = extract_yards(ch, water_mask, meta)
    print(f"yards {len(yards)} {time.time() - t0:.1f}s", file=sys.stderr)
    gardens = extract_gardens(ch, yards, water_mask, meta)
    print(f"gardens {len(gardens)} {time.time() - t0:.1f}s", file=sys.stderr)
    streets = extract_streets(ch, water_mask, fort["block_mask"], meta)
    streets.extend(extract_approach_roads(ch, meta))
    print(f"streets {len(streets)} {time.time() - t0:.1f}s", file=sys.stderr)

    features = []
    for poly in water:
        features.append(_feature("water", poly))
    for poly in gardens:
        features.append(_feature("garden", poly))
    for poly in yards:
        features.append(_feature("yard", poly))
    for poly in streets:
        features.append(_feature("street", poly))
    for poly in houses:
        features.append(_feature("house", poly))
    for poly in fort["moat"]:
        features.append(_feature("moat", poly))
    for poly in fort["wall"]:
        features.append(_feature("wall", poly))
    for poly in fort["citadel"]:
        features.append(_feature("citadel", poly, "Itche Kalé"))
    for poly in fort["courtyard"]:
        features.append(_feature("courtyard", poly))
    for pt in fort["tower"]:
        features.append(_feature("tower", pt))
    for pt in fort["gate"]:
        features.append(_feature("gate", pt))

    GEOJSON_PATH.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")
    layers = {
        "water": water,
        "garden": gardens,
        "yard": yards,
        "street": streets,
        "house": houses,
        "moat": fort["moat"],
        "wall": fort["wall"],
        "citadel": fort["citadel"],
        "courtyard": fort["courtyard"],
        "tower": fort["tower"],
        "gate": fort["gate"],
    }
    write_preview(meta, layers)
    counts = {}
    for feat in features:
        counts[feat["properties"]["kind"]] = counts.get(feat["properties"]["kind"], 0) + 1
    print("kinds " + " ".join(f"{k}={v}" for k, v in sorted(counts.items())), file=sys.stderr)
    print(f"Wrote {GEOJSON_PATH}", file=sys.stderr)
    print(f"Wrote {PREVIEW_PATH}", file=sys.stderr)
    print(f"done {time.time() - t0:.1f}s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
