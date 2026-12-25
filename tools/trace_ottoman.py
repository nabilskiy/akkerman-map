#!/usr/bin/env python3
"""Trace the 1770-1793 Akkerman topography from the georeferenced scan."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy import ndimage
from shapely.geometry import Point, Polygon, mapping
from shapely.ops import unary_union
from shapely.validation import make_valid
from skimage.measure import find_contours, label
from skimage.morphology import binary_closing, binary_dilation, disk, skeletonize

from liman_geom import liman_polygon
from ottoman_rampart import write_rampart_geojson

ROOT = Path(__file__).resolve().parent.parent
OVERLAY_PATH = ROOT / "output" / "ottoman-overlay.png"
META_PATH = ROOT / "output" / "akkerman-topdown.json"
FORT_PATH = ROOT / "data" / "fortress.geojson"
OSM_PATH = ROOT / "output" / "osm.json"
OUT_PATH = ROOT / "data" / "akkerman-1770.geojson"
PREVIEW_PATH = ROOT / "output" / "ottoman-trace-preview.png"

WGS84 = "EPSG:4326"

# Top-down pixels of the numbered mosque marks on the georeferenced sheet.
MOSQUES = (
    ("Султанська мечеть", 8949, 1627),
    ("Мечеть Шаріф", 8943, 1826),
    ("Мечеть Нахші-Джамі", 8683, 1624),
    ("Свинцева мечеть", 8953, 2093),
    ("Мечеть Алі-паша", 9076, 2103),
    ("Мечеть Хан-Джамі", 9336, 1755),
)


def _px_to_utm(px: float, py: float, meta: dict) -> tuple[float, float]:
    x = meta["minx"] + px / meta["px_per_m"]
    y = meta["maxy"] - py / meta["px_per_m"]
    return x, y


def _utm_poly_to_lonlat(poly: Polygon, to_ll: Transformer) -> list[list[float]]:
    return [list(to_ll.transform(x, y)) for x, y in poly.exterior.coords]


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


def _contour_poly(
    mask: np.ndarray,
    meta: dict,
    x0: int,
    y0: int,
    min_px: int = 40,
    min_area: float = 25,
) -> list[Polygon]:
    polys: list[Polygon] = []
    labeled = label(mask)
    for region in range(1, int(labeled.max()) + 1):
        component = labeled == region
        if int(component.sum()) < min_px:
            continue
        contours = find_contours(component.astype(float), 0.5)
        if not contours:
            continue
        contour = max(contours, key=len)
        if len(contour) < 6:
            continue
        coords = [_px_to_utm(x0 + col, y0 + row, meta) for row, col in contour]
        poly = _as_polygon(Polygon(coords))
        if poly is None or poly.area < min_area:
            continue
        polys.append(poly.simplify(1.1, preserve_topology=True))
    return polys


def _fortress_union(meta: dict) -> Polygon:
    to_utm = Transformer.from_crs(WGS84, meta["crs"], always_xy=True)
    fort = json.loads(FORT_PATH.read_text(encoding="utf-8"))
    parts = []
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
        coords = feat["geometry"]["coordinates"][0]
        parts.append(Polygon([to_utm.transform(lon, lat) for lon, lat in coords]))
    return unary_union(parts)


def _feature(kind: str, geom, name: str = "", **props) -> dict:
    return {
        "type": "Feature",
        "properties": {"kind": kind, "name": name, **props},
        "geometry": mapping(geom),
    }


def _raster_fortress(fortress: Polygon, meta: dict, shape: tuple[int, int], x0: int, y0: int) -> np.ndarray:
    minx, maxy, ppm = meta["minx"], meta["maxy"], meta["px_per_m"]
    fort_img = Image.new("L", (shape[1], shape[0]), 0)
    draw = ImageDraw.Draw(fort_img)
    geoms = fortress.geoms if fortress.geom_type == "MultiPolygon" else [fortress]
    for geom in geoms:
        if geom.geom_type != "Polygon":
            continue
        pts = [((x - minx) * ppm - x0, (maxy - y) * ppm - y0) for x, y in geom.exterior.coords]
        draw.polygon(pts, fill=255)
    return np.asarray(fort_img) > 0


def _small_dots(ink: np.ndarray) -> np.ndarray:
    labeled = label(ink)
    dots = np.zeros_like(ink)
    for region in range(1, int(labeled.max()) + 1):
        ys, xs = np.where(labeled == region)
        n = len(xs)
        if n < 3 or n > 36:
            continue
        if (xs.max() - xs.min()) > 8 or (ys.max() - ys.min()) > 8:
            continue
        dots[labeled == region] = True
    return dots


def main() -> int:
    if not OVERLAY_PATH.exists() or not META_PATH.exists():
        print("Missing ottoman overlay or top-down meta", file=sys.stderr)
        return 1

    Image.MAX_IMAGE_PIXELS = None
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    to_ll = Transformer.from_crs(meta["crs"], WGS84, always_xy=True)
    overlay = np.asarray(Image.open(OVERLAY_PATH).convert("RGBA"))
    alpha = overlay[:, :, 3] > 40
    ys, xs = np.where(alpha)
    if len(xs) == 0:
        print("Overlay is empty", file=sys.stderr)
        return 1
    pad = 8
    x0, x1 = max(0, int(xs.min()) - pad), min(overlay.shape[1], int(xs.max()) + pad)
    y0, y1 = max(0, int(ys.min()) - pad), min(overlay.shape[0], int(ys.max()) + pad)
    crop = overlay[y0:y1, x0:x1]
    rgb = crop[:, :, :3].astype(np.int16)
    valid = crop[:, :, 3] > 40
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = mx - mn

    red = valid & (r > 140) & (r > g + 20) & (r > b + 10)
    blue = valid & (b > r + 18) & (b > g + 8) & (b > 90)
    green = valid & (g > r + 12) & (g > b + 8) & (g > 130) & (r < 230)
    yellow = valid & (r > 190) & (g > 150) & (b < 110) & (r > b + 60)
    black = valid & (r < 85) & (g < 85) & (b < 85) & ~red
    dot_ink = valid & ~red & (r < 170) & (g < 170) & (b < 170) & (r > 35)
    house_gray = valid & ~red & ~green & ~blue & ~yellow & (sat < 28) & (mn > 105) & (mx < 195)

    green = binary_closing(green, disk(2))
    red_block = binary_dilation(red, disk(2))
    ink = black & ~red_block

    fortress = _fortress_union(meta)
    fort_mask = _raster_fortress(fortress, meta, ink.shape, x0, y0)
    fort_block = binary_dilation(fort_mask, disk(6))

    gardens = _contour_poly(green & ~fort_block, meta, x0, y0, min_px=120, min_area=80)
    gardens = [poly for poly in gardens if not poly.intersects(fortress.buffer(8))]
    gardens.sort(key=lambda p: p.area, reverse=True)

    dots = _small_dots(dot_ink & ~fort_block & ~green)
    cemetery_mask = binary_closing(binary_dilation(dots, disk(8)), disk(12))
    cemetery_mask = ndimage.binary_fill_holes(cemetery_mask)
    # Keep only regions that actually contain a field of dots.
    cem_lab = label(cemetery_mask)
    cem_keep = np.zeros_like(cemetery_mask)
    for region in range(1, int(cem_lab.max()) + 1):
        component = cem_lab == region
        if int(dots[component].sum()) < 18:
            continue
        cem_keep[component] = True
    cemetery_mask = cem_keep
    cemeteries = _contour_poly(cemetery_mask, meta, x0, y0, min_px=400, min_area=800)
    cemeteries = [
        poly
        for poly in cemeteries
        if not poly.intersects(fortress.buffer(10))
        and not any(poly.intersection(garden).area > poly.area * 0.45 for garden in gardens)
    ]
    cemeteries.sort(key=lambda p: p.area, reverse=True)

    thick = binary_closing(ink & ~fort_block, disk(1))
    opened = ndimage.binary_opening(thick, structure=np.ones((4, 4)))
    outer_lab = label(opened)
    outer_keep = np.zeros_like(opened)
    for region in range(1, int(outer_lab.max()) + 1):
        ys_r, xs_r = np.where(outer_lab == region)
        if len(xs_r) < 180:
            continue
        if (xs_r.max() - xs_r.min()) > 140 or (ys_r.max() - ys_r.min()) > 140:
            outer_keep[outer_lab == region] = True
    outer_keep = binary_closing(outer_keep, disk(6))
    outer_polys = _contour_poly(binary_dilation(outer_keep, disk(1)), meta, x0, y0, min_px=80, min_area=40)

    street_mask = ink & ~fort_block & ~binary_dilation(outer_keep, disk(2)) & ~dots
    street_mask = binary_closing(street_mask, disk(1))
    street_skel = skeletonize(street_mask)
    street_poly = _contour_poly(
        binary_dilation(street_skel, disk(2)), meta, x0, y0, min_px=30, min_area=18
    )

    house_mask = house_gray & ~fort_block & ~green & ~cemetery_mask
    houses = _contour_poly(house_mask, meta, x0, y0, min_px=16, min_area=12)
    houses = [poly for poly in houses if 12 < poly.area < 240]

    town_seed = binary_dilation(street_mask | house_mask | fort_mask, disk(12))
    town_seed = ndimage.binary_fill_holes(town_seed)
    town_lab = label(town_seed)
    if town_lab.max() > 0:
        sizes = ndimage.sum(town_seed, town_lab, range(1, int(town_lab.max()) + 1))
        keep_id = int(np.argmax(sizes)) + 1
        town_seed = town_lab == keep_id
    town_polys = _contour_poly(town_seed, meta, x0, y0, min_px=800, min_area=2000)
    town = unary_union(town_polys) if town_polys else None

    def in_town(poly: Polygon, pad_m: float = 30) -> bool:
        if town is None:
            return True
        return town.buffer(pad_m).contains(poly.centroid)

    streets = [poly for poly in street_poly if in_town(poly, 40)]
    houses = [poly for poly in houses if in_town(poly, 25)]
    outer_polys = [poly for poly in outer_polys if in_town(poly, 90)]
    gardens = [poly for poly in gardens if poly.area > 1500]
    street_union = unary_union(streets) if streets else None
    liman = None
    if OSM_PATH.exists():
        liman = liman_polygon(json.loads(OSM_PATH.read_text(encoding="utf-8")))
    cleaned_cemeteries = []
    for poly in cemeteries:
        if poly.area < 2500:
            continue
        if street_union is not None and poly.intersection(street_union.buffer(4)).area > poly.area * 0.18:
            continue
        if liman is not None and not liman.is_empty:
            # Pier labels and shore lettering can look like cemetery dots.
            if liman.contains(poly.centroid) or poly.intersection(liman).area > poly.area * 0.45:
                continue
            clipped = _as_polygon(poly.difference(liman.buffer(1.5)))
            if clipped is None or clipped.area < 2500:
                continue
            poly = clipped
        cleaned_cemeteries.append(poly)
    cemeteries = cleaned_cemeteries

    block_mask = town_seed & ~binary_dilation(street_mask, disk(4)) & ~fort_block & ~green & ~cemetery_mask
    blocks = _contour_poly(block_mask, meta, x0, y0, min_px=80, min_area=80)
    blocks = [poly for poly in blocks if 80 < poly.area < 25000 and in_town(poly, 10)]

    # Houses now come from the 1793 Kauffer sheet, not from a procedural fill.
    if False and len(houses) < 180:
        rng = np.random.default_rng(1770)
        occupied = unary_union(houses) if houses else None
        for block in blocks:
            minx_b, miny_b, maxx_b, maxy_b = block.bounds
            step = 10.0
            x = minx_b + 3.0
            row = 0
            while x < maxx_b - 3.0:
                y = miny_b + 3.0
                while y < maxy_b - 3.0:
                    jx = x + float(rng.uniform(-1.0, 1.0))
                    jy = y + float(rng.uniform(-1.0, 1.0))
                    w = float(rng.uniform(5.0, 7.8))
                    h = float(rng.uniform(4.2, 6.6))
                    house = Polygon(
                        [
                            (jx - w / 2, jy - h / 2),
                            (jx + w / 2, jy - h / 2),
                            (jx + w / 2, jy + h / 2),
                            (jx - w / 2, jy + h / 2),
                        ]
                    )
                    if block.buffer(-1.1).contains(house) and (
                        occupied is None or not occupied.buffer(1.4).intersects(house)
                    ):
                        houses.append(house)
                    y += step
                x += step + (1.4 if row % 2 else 0)
                row += 1

    if False and town is not None and len(houses) < 900:
        rng = np.random.default_rng(1793)
        occupied_pts = [house.centroid for house in houses]
        street_block = unary_union(streets).buffer(3.2) if streets else None
        garden_block = unary_union(gardens).buffer(2.0) if gardens else None
        cemetery_block = unary_union(cemeteries).buffer(2.0) if cemeteries else None
        minx_t, miny_t, maxx_t, maxy_t = town.bounds
        step = 11.5
        x = minx_t + 4.0
        row = 0
        while x < maxx_t - 4.0:
            y = miny_t + 4.0
            while y < maxy_t - 4.0:
                jx = x + float(rng.uniform(-1.4, 1.4))
                jy = y + float(rng.uniform(-1.4, 1.4))
                w = float(rng.uniform(5.0, 8.0))
                h = float(rng.uniform(4.2, 6.8))
                house = Polygon(
                    [
                        (jx - w / 2, jy - h / 2),
                        (jx + w / 2, jy - h / 2),
                        (jx + w / 2, jy + h / 2),
                        (jx - w / 2, jy + h / 2),
                    ]
                )
                pt = house.centroid
                if (
                    town.buffer(-6.0).contains(house)
                    and not fortress.buffer(8).intersects(house)
                    and (street_block is None or not street_block.intersects(house))
                    and (garden_block is None or not garden_block.intersects(house))
                    and (cemetery_block is None or not cemetery_block.intersects(house))
                    and all(pt.distance(other) > 7.2 for other in occupied_pts)
                    and rng.random() > 0.18
                ):
                    houses.append(house)
                    occupied_pts.append(pt)
                y += step
            x += step + (1.6 if row % 2 else 0)
            row += 1

    features: list[dict] = []
    if town is not None:
        for part in town.geoms if town.geom_type == "MultiPolygon" else [town]:
            features.append(
                _feature("town", Polygon([to_ll.transform(x, y) for x, y in part.exterior.coords]))
            )
    for poly in gardens:
        features.append(_feature("garden", Polygon(_utm_poly_to_lonlat(poly, to_ll)), "Сад"))
    for i, poly in enumerate(cemeteries):
        features.append(
            _feature("cemetery", Polygon(_utm_poly_to_lonlat(poly, to_ll)), "Кладовище")
        )
    for poly in streets:
        features.append(_feature("street", Polygon(_utm_poly_to_lonlat(poly, to_ll))))
    # The continuous outer rampart and city gates are written after the town trace.
    for poly in blocks:
        features.append(_feature("block", Polygon(_utm_poly_to_lonlat(poly, to_ll))))
    for poly in houses:
        features.append(_feature("house", Polygon(_utm_poly_to_lonlat(poly, to_ll))))
    for name, px, py in MOSQUES:
        x, y = _px_to_utm(px, py, meta)
        lon, lat = to_ll.transform(x, y)
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": "mosque", "name": name},
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
            }
        )

    OUT_PATH.write_text(
        json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False),
        encoding="utf-8",
    )

    preview = Image.new("RGB", (crop.shape[1], crop.shape[0]), (90, 130, 80))
    pd = ImageDraw.Draw(preview)
    minx, maxy, ppm = meta["minx"], meta["maxy"], meta["px_per_m"]

    def draw_utm(poly: Polygon, fill: str) -> None:
        pts = [((x - minx) * ppm - x0, (maxy - y) * ppm - y0) for x, y in poly.exterior.coords]
        pd.polygon(pts, fill=fill)

    if town is not None:
        for part in town.geoms if town.geom_type == "MultiPolygon" else [town]:
            draw_utm(part, "#cbb892")
    for poly in gardens:
        draw_utm(poly, "#7eaa62")
    for poly in cemeteries:
        draw_utm(poly, "#8d9178")
    for poly in streets:
        draw_utm(poly, "#c4b08c")
    for poly in blocks:
        draw_utm(poly, "#d8c7a2")
    for poly in houses:
        draw_utm(poly, "#b08968")
    for poly in outer_polys:
        draw_utm(poly, "#5c5348")
    for _name, px, py in MOSQUES:
        pd.ellipse((px - x0 - 5, py - y0 - 5, px - x0 + 5, py - y0 + 5), fill="#d4b15a")
    preview.save(PREVIEW_PATH)

    print(
        f"Wrote {OUT_PATH} gardens={len(gardens)} cemeteries={len(cemeteries)} "
        f"streets={len(streets)} blocks={len(blocks)} houses={len(houses)} "
        f"outer={len(outer_polys)} mosques={len(MOSQUES)}",
        file=sys.stderr,
    )
    print(f"Wrote {PREVIEW_PATH}", file=sys.stderr)
    walls, gates = write_rampart_geojson()
    print(f"Wrote rampart walls={walls} gates={gates}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
