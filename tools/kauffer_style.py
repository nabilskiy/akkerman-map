"""Drawing helpers for the digitized 1793 Kauffer sheet."""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from shapely.geometry import Polygon
from shapely.ops import unary_union
from shapely.validation import make_valid
from scipy import ndimage
from skimage.measure import find_contours, label, regionprops
from skimage.morphology import binary_closing, binary_dilation, binary_opening, disk, skeletonize

from kauffer_scan import m_to_crop, scan_to_m

STREET_EDGE_M = 0.32
STREET_RADIUS_PX = 5
WALL_DRAW_M = 0.85
HOUSE_MIN_AREA_M = 7.5


def _as_polygon(geom) -> Polygon | None:
    if geom is None or geom.is_empty:
        return None
    if not geom.is_valid:
        geom = make_valid(geom)
    if geom.geom_type == "Polygon":
        return geom
    if geom.geom_type == "MultiPolygon":
        return max(geom.geoms, key=lambda part: part.area)
    return None


def complete_house(poly: Polygon) -> Polygon | None:
    """Turn a digitized blob into a solid house footprint without moving it."""
    house = _as_polygon(poly)
    if house is None:
        return None
    rect = house.minimum_rotated_rectangle
    if rect.geom_type == "Polygon" and not rect.is_empty:
        if rect.area <= max(house.area * 1.48, HOUSE_MIN_AREA_M) and rect.area >= house.area * 0.92:
            house = rect
    if house.area < HOUSE_MIN_AREA_M:
        grown = house.buffer(((HOUSE_MIN_AREA_M / max(house.area, 0.4)) ** 0.5 - 1.0) * 1.6, join_style=2)
        house = _as_polygon(grown) or house
    return house


def _paint_geom(draw: ImageDraw.ImageDraw, geom, meta: dict, fill: int) -> None:
    if geom is None or geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        pts = [m_to_crop(x, y, meta) for x, y in geom.exterior.coords]
        if len(pts) >= 3:
            draw.polygon(pts, fill=fill)
        for hole in geom.interiors:
            hpts = [m_to_crop(x, y, meta) for x, y in hole.coords]
            if len(hpts) >= 3:
                draw.polygon(hpts, fill=0 if fill else 255)
        return
    for part in getattr(geom, "geoms", []):
        _paint_geom(draw, part, meta, fill)


def _mask_from_geom(geom, meta: dict) -> np.ndarray:
    img = Image.new("L", (int(meta["width"]), int(meta["height"])), 0)
    _paint_geom(ImageDraw.Draw(img), geom, meta, 255)
    return np.asarray(img) > 0


def _poly_from_component(component: np.ndarray, meta: dict) -> Polygon | None:
    pad = np.pad(component, 1, constant_values=False)
    filled = ndimage.binary_fill_holes(pad)
    contours = find_contours(filled.astype(float), 0.5)
    if not contours:
        return None
    contour = max(contours, key=len) - 1.0
    if len(contour) < 6:
        return None
    coords = [scan_to_m(meta["crop"][0] + col, meta["crop"][1] + row, meta) for row, col in contour]
    holes = []
    hole_mask = filled & ~pad
    if hole_mask.any():
        for hole in find_contours(hole_mask.astype(float), 0.5):
            if len(hole) < 6:
                continue
            hole = hole - 1.0
            holes.append([scan_to_m(meta["crop"][0] + col, meta["crop"][1] + row, meta) for row, col in hole])
    return _as_polygon(Polygon(coords, holes))


def _neighbors(skel: np.ndarray, y: int, x: int) -> list[tuple[int, int]]:
    h, w = skel.shape
    out = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == 0 and dx == 0:
                continue
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and skel[ny, nx]:
                out.append((ny, nx))
    return out


def _prune_skeleton(skel: np.ndarray, min_len: int = 14) -> np.ndarray:
    work = skel.copy()
    changed = True
    while changed:
        changed = False
        ys, xs = np.where(work)
        ends = [(int(y), int(x)) for y, x in zip(ys, xs) if len(_neighbors(work, int(y), int(x))) <= 1]
        for y, x in ends:
            if not work[y, x]:
                continue
            path = [(y, x)]
            prev = None
            cy, cx = y, x
            while True:
                nxt = [p for p in _neighbors(work, cy, cx) if p != prev]
                if len(nxt) != 1:
                    break
                prev = (cy, cx)
                cy, cx = nxt[0]
                path.append((cy, cx))
                if len(_neighbors(work, cy, cx)) >= 3:
                    break
            if 1 < len(path) < min_len and len(_neighbors(work, path[-1][0], path[-1][1])) >= 3:
                for py, px in path[:-1]:
                    work[py, px] = False
                changed = True
    return work


def union_streets(
    polys: list[Polygon],
    meta: dict,
    blocked=None,
    water=None,
) -> list[Polygon]:
    if not polys:
        return []
    street = np.zeros((int(meta["height"]), int(meta["width"])), dtype=bool)
    canvas = Image.new("L", (int(meta["width"]), int(meta["height"])), 0)
    draw = ImageDraw.Draw(canvas)
    for poly in polys:
        _paint_geom(draw, poly, meta, 255)
    street = np.asarray(canvas) > 0
    if blocked is not None and not blocked.is_empty:
        street &= ~_mask_from_geom(blocked.buffer(1.0, join_style=1), meta)
    if water is not None and not water.is_empty:
        street &= ~_mask_from_geom(water.buffer(2.4, join_style=1), meta)
    street = binary_closing(street, disk(2))
    skel = _prune_skeleton(skeletonize(street), 18)
    ribbon = binary_dilation(skel, disk(STREET_RADIUS_PX))
    ribbon = binary_closing(ribbon, disk(2))
    ribbon = binary_opening(ribbon, disk(1))
    out = []
    for region in regionprops(label(ribbon, connectivity=2)):
        minr, minc, maxr, maxc = region.bbox
        span = max(maxr - minr, maxc - minc)
        if region.area < 36 or span < 16:
            continue
        if maxc < 1750 and (region.area < 220 or span < 70):
            continue
        component = np.zeros_like(ribbon)
        component[minr:maxr, minc:maxc] = region.image
        poly = _poly_from_component(component, meta)
        if poly is None or poly.area < 8:
            continue
        cleaned = _as_polygon(poly.simplify(0.35, preserve_topology=True))
        if cleaned is not None and cleaned.area >= 8:
            out.append(cleaned)
    return out


def draw_wall(poly: Polygon) -> Polygon | None:
    wall = _as_polygon(poly)
    if wall is None:
        return None
    return _as_polygon(wall.buffer(WALL_DRAW_M, join_style=2))
