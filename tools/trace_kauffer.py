#!/usr/bin/env python3
"""Trace 1793 Kauffer houses and yards onto the Ottoman GeoJSON."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from scipy import ndimage
from shapely.affinity import translate
from shapely.geometry import Point, Polygon, mapping, shape
from shapely.ops import nearest_points, unary_union
from shapely.validation import make_valid
from skimage.measure import find_contours, label, regionprops
from skimage.morphology import binary_closing, binary_dilation, binary_opening, disk

ROOT = Path(__file__).resolve().parent.parent
OVERLAY_PATH = ROOT / "output" / "kauffer-overlay.png"
META_PATH = ROOT / "output" / "akkerman-topdown.json"
GEOJSON_PATH = ROOT / "data" / "akkerman-1770.geojson"
OSM_PATH = ROOT / "output" / "osm.json"
PREVIEW_PATH = ROOT / "output" / "kauffer-trace-preview.png"

WGS84 = "EPSG:4326"
# Old-town window on the north-up top-down map, matching the Kauffer street crop.
CROP = (7100, 1150, 10680, 3600)
# Houses sit in yards beside a street; empty 1793 plots stay empty.
STREET_NEAR_M = 42.0
# Houses sit just outside the road along the real fortress moat.
MOAT_CLEAR_M = 10.5
MOAT_PULL_M = 110.0


def _px_to_utm(px: float, py: float, meta: dict) -> tuple[float, float]:
    x = meta["minx"] + px / meta["px_per_m"]
    y = meta["maxy"] - py / meta["px_per_m"]
    return x, y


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


def _region_poly(component: np.ndarray, meta: dict, x0: int, y0: int) -> Polygon | None:
    contours = find_contours(component.astype(float), 0.5)
    if not contours:
        return None
    contour = max(contours, key=len)
    if len(contour) < 6:
        return None
    coords = [_px_to_utm(x0 + col, y0 + row, meta) for row, col in contour]
    return _as_polygon(Polygon(coords))


def _side_pull_m(centroid, mass) -> float:
    if mass is None or mass.is_empty:
        return 18.0
    dx = centroid.x - mass.centroid.x
    dy = centroid.y - mass.centroid.y
    # Southwest corner houses still sit off the real moat after the south pull.
    if dx < -80 and dy < -80:
        return 62.0
    if dy < -30 and abs(dx) < abs(dy) + 40:
        return 28.0
    if dx > 30:
        return 12.0
    if dx < -30:
        # West suburb houses sit well off the real west ditch.
        return 100.0
    return 8.0


def _full_pull_to(centroid, mass) -> float:
    if mass is None or mass.is_empty:
        return 78.0
    dx = centroid.x - mass.centroid.x
    dy = centroid.y - mass.centroid.y
    if (dx < -80 and dy < -80) or (dx < -30 and not (dy < -30 and abs(dx) < abs(dy) + 40)):
        return MOAT_PULL_M
    return 78.0


def _inside_fortress(centroid, moat, mass, courts) -> bool:
    if courts is not None and not courts.is_empty and courts.contains(centroid):
        return True
    if mass is not None and not mass.is_empty and mass.contains(centroid):
        return True
    if moat is not None and not moat.is_empty and moat.convex_hull.contains(centroid):
        return True
    return False


def _outward_unit(centroid, moat, mass) -> tuple[float, float]:
    if mass is not None and not mass.is_empty:
        vx = centroid.x - mass.centroid.x
        vy = centroid.y - mass.centroid.y
    else:
        nearest = nearest_points(centroid, moat.boundary)[1]
        vx = centroid.x - nearest.x
        vy = centroid.y - nearest.y
    norm = max((vx * vx + vy * vy) ** 0.5, 0.1)
    return vx / norm, vy / norm


def _push_outside_moat(poly: Polygon, moat, mass) -> Polygon:
    ux, uy = _outward_unit(poly.centroid, moat, mass)
    pushed = poly
    for _ in range(24):
        if (
            pushed.distance(moat) >= MOAT_CLEAR_M - 0.3
            and not moat.contains(pushed.centroid)
            and (mass is None or not mass.contains(pushed.centroid))
        ):
            return pushed
        pushed = translate(pushed, xoff=ux * 1.6, yoff=uy * 1.6)
    return pushed


def _pull_to_moat(poly: Polygon, moat, mass, courts=None) -> Polygon:
    if moat is None or poly.is_empty:
        return poly
    centroid = poly.centroid
    on_moat = moat.contains(centroid) or poly.intersects(moat.buffer(0.4))
    if _inside_fortress(centroid, moat, mass, courts) and not on_moat:
        return poly
    dist = poly.distance(moat)
    if on_moat or dist < MOAT_CLEAR_M:
        return _push_outside_moat(poly, moat, mass)
    if dist >= MOAT_PULL_M:
        return poly
    full_to = _full_pull_to(centroid, mass)
    weight = 1.0 if dist <= full_to else max(0.0, 1.0 - (dist - full_to) / max(MOAT_PULL_M - full_to, 0.1))
    target = max(MOAT_CLEAR_M, dist - _side_pull_m(centroid, mass) * weight)
    move = dist - target
    if move < 0.3:
        return poly
    nearest = nearest_points(centroid, moat.boundary)[1]
    vx = nearest.x - centroid.x
    vy = nearest.y - centroid.y
    norm = max((vx * vx + vy * vy) ** 0.5, 0.1)
    pulled = translate(poly, xoff=vx / norm * move, yoff=vy / norm * move)
    if (
        pulled.distance(moat) < MOAT_CLEAR_M - 0.3
        or moat.contains(pulled.centroid)
        or (mass is not None and mass.contains(pulled.centroid))
    ):
        return _push_outside_moat(pulled, moat, mass)
    return pulled


def _load_layer(kind: str) -> list:
    data = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    geoms = []
    to_utm = Transformer.from_crs(WGS84, "EPSG:32636", always_xy=True)
    for feat in data.get("features") or []:
        if (feat.get("properties") or {}).get("kind") != kind:
            continue
        geom = shape(feat["geometry"])
        if geom.geom_type == "Polygon":
            geoms.append(Polygon([to_utm.transform(x, y) for x, y in geom.exterior.coords]))
        elif geom.geom_type == "LineString":
            geoms.append(shape({"type": "LineString", "coordinates": [to_utm.transform(x, y) for x, y in geom.coords]}))
        elif geom.geom_type == "Point":
            geoms.append(Point(*to_utm.transform(geom.x, geom.y)))
    return geoms


def trace_houses_and_yards() -> tuple[list[Polygon], list[Polygon]]:
    Image.MAX_IMAGE_PIXELS = None
    overlay = np.asarray(Image.open(OVERLAY_PATH).convert("RGBA"))
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    x0, y0, x1, y1 = CROP
    crop = overlay[y0:y1, x0:x1]
    rgb = crop[:, :, :3].astype(int)
    alpha = crop[:, :, 3]
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    red = (alpha > 80) & (r > 120) & (r > g + 35) & (r > b + 35) & (g < 145)
    red = binary_opening(red, disk(1))
    red = binary_closing(red, disk(1))

    houses: list[Polygon] = []
    for region in regionprops(label(red)):
        if region.area < 10:
            continue
        component = np.zeros(red.shape, dtype=bool)
        minr, minc, maxr, maxc = region.bbox
        component[minr:maxr, minc:maxc] = region.image
        poly = _region_poly(component, meta, x0, y0)
        if poly is None or poly.area < 8 or poly.area > 220:
            continue
        houses.append(poly.simplify(0.8, preserve_topology=True))
    print(f"raw houses={len(houses)}", file=sys.stderr)

    yard_tone = (
        (alpha > 80)
        & (g > r + 3)
        & (g > b + 2)
        & (g > 90)
        & (g < 175)
        & (r > 75)
        & (r < 165)
        & (b > 65)
        & (b < 160)
        & ~red
    )
    yard_tone = binary_closing(yard_tone, disk(2))
    near_house = binary_dilation(red, disk(5))
    yards: list[Polygon] = []
    for region in regionprops(label(yard_tone)):
        if region.area < 40:
            continue
        component = np.zeros(yard_tone.shape, dtype=bool)
        minr, minc, maxr, maxc = region.bbox
        component[minr:maxr, minc:maxc] = region.image
        if not np.any(component & near_house):
            continue
        filled = ndimage.binary_fill_holes(component)
        poly = _region_poly(filled, meta, x0, y0)
        if poly is None or poly.area < 30 or poly.area > 4000:
            continue
        yards.append(poly.simplify(1.0, preserve_topology=True))
    print(f"raw yards={len(yards)}", file=sys.stderr)

    yard_union = unary_union(yards) if yards else None
    for house in houses:
        if yard_union is None or not yard_union.intersects(house.buffer(1.5)):
            yards.append(house.buffer(3.2, join_style=2))

    walls = _load_layer("outer_wall")
    gates = _load_layer("gate")
    streets = _load_layer("street")
    wall_block = unary_union([line.buffer(5.0) for line in walls]) if walls else None
    gate_block = unary_union([pt.buffer(12.0) for pt in gates]) if gates else None
    street_union = unary_union(streets) if streets else None
    street_near = street_union.buffer(STREET_NEAR_M) if street_union is not None else None
    liman = None
    moat = None
    mass = None
    courts = None
    if OSM_PATH.exists():
        from fortress_detail import fortress_courtyards, fortress_mass, fortress_moat
        from fortress_geom import build_fortress_parts
        from liman_geom import liman_polygon
        from render_iso import load_osm

        osm = load_osm(OSM_PATH)
        liman = liman_polygon(json.loads(OSM_PATH.read_text(encoding="utf-8")))
        parts = build_fortress_parts(osm)
        moat = fortress_moat(parts)
        mass = fortress_mass(parts)
        courts = fortress_courtyards(parts)

    kept_houses = []
    dropped_street = 0
    dropped_water = 0
    for house in houses:
        if liman is not None and liman.contains(house.centroid):
            dropped_water += 1
            continue
        if moat is not None:
            house = _pull_to_moat(house, moat, mass, courts)
            if moat.contains(house.centroid) or house.intersects(moat.buffer(1.5)):
                continue
        if wall_block is not None and wall_block.intersects(house):
            continue
        if gate_block is not None and gate_block.intersects(house):
            continue
        if street_near is not None and not street_near.buffer(MOAT_CLEAR_M).intersects(house):
            dropped_street += 1
            continue
        kept_houses.append(house)
    houses = kept_houses
    print(f"kept houses={len(houses)} dropped street={dropped_street} water={dropped_water}", file=sys.stderr)

    kept_yards = []
    house_union = unary_union(houses) if houses else None
    pulled_yards = [_pull_to_moat(yard, moat, mass, courts) if moat is not None else yard for yard in yards]
    for yard in pulled_yards:
        if house_union is None or not yard.intersects(house_union.buffer(2.0)):
            continue
        if wall_block is not None and yard.intersection(wall_block).area > yard.area * 0.45:
            continue
        if liman is not None and liman.contains(yard.centroid):
            continue
        if moat is not None and (moat.contains(yard.centroid) or yard.distance(moat) < 4.0):
            continue
        kept_yards.append(yard)
    return houses, kept_yards


def write_houses(houses: list[Polygon], yards: list[Polygon]) -> None:
    to_ll = Transformer.from_crs("EPSG:32636", WGS84, always_xy=True)
    data = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    features = [
        feat
        for feat in data.get("features") or []
        if (feat.get("properties") or {}).get("kind") not in {"house", "yard"}
    ]
    for yard in yards:
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": "yard", "name": ""},
                "geometry": mapping(Polygon([to_ll.transform(x, y) for x, y in yard.exterior.coords])),
            }
        )
    for house in houses:
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": "house", "name": ""},
                "geometry": mapping(Polygon([to_ll.transform(x, y) for x, y in house.exterior.coords])),
            }
        )
    GEOJSON_PATH.write_text(json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")


def write_preview(houses: list[Polygon], yards: list[Polygon]) -> None:
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    overlay = Image.open(OVERLAY_PATH).convert("RGB")
    preview = overlay.crop(CROP)
    draw = ImageDraw.Draw(preview, "RGBA")
    minx, maxy, ppm = meta["minx"], meta["maxy"], meta["px_per_m"]
    x0, y0, _x1, _y1 = CROP

    def ring(poly: Polygon):
        return [((x - minx) * ppm - x0, (maxy - y) * ppm - y0) for x, y in poly.exterior.coords]

    streets = _load_layer("street")
    for street in streets:
        if street.geom_type == "Polygon":
            draw.polygon(ring(street), outline=(196, 150, 70, 180))
    for yard in yards:
        draw.polygon(ring(yard), outline=(40, 90, 40, 220))
    for house in houses:
        draw.polygon(ring(house), outline=(180, 30, 20, 255))
    preview.save(PREVIEW_PATH)


def main() -> int:
    if not OVERLAY_PATH.exists() or not GEOJSON_PATH.exists():
        print("Missing Kauffer overlay or Ottoman GeoJSON", file=sys.stderr)
        return 1
    houses, yards = trace_houses_and_yards()
    write_houses(houses, yards)
    write_preview(houses, yards)
    print(f"Wrote houses={len(houses)} yards={len(yards)}", file=sys.stderr)
    print(f"Wrote {PREVIEW_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
