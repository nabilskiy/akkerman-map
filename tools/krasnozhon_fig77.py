"""Extract Fig. 77 from Krasnozhon PDF and build georeferenced fortress vectors."""

from __future__ import annotations

import json
from pathlib import Path

import fitz
import numpy as np
from PIL import Image
from pyproj import Transformer
from shapely.geometry import MultiPolygon, Point, Polygon, box, mapping
from shapely.ops import unary_union
from shapely.validation import make_valid

from config import (
    COURTYARD_HEIGHT_M,
    FORTRESS_BBOX_EAST,
    FORTRESS_BBOX_NORTH,
    FORTRESS_BBOX_SOUTH,
    FORTRESS_BBOX_WEST,
    UTM_EPSG,
    WALL_HEIGHT_M,
)

ROOT = Path(__file__).resolve().parents[1]
PDF_PATH = ROOT / "docs" / "54257379.pdf"
FIG_PAGE = 105  # 1-based (рис. 77)
OUT_GEOJSON = ROOT / "data" / "krasnozhon_fig77.geojson"
OUT_DEBUG = ROOT / "output" / "krasnozhon_fig77-warped.png"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

_fx0, _fy0 = _to_utm.transform(FORTRESS_BBOX_WEST, FORTRESS_BBOX_SOUTH)
_fx1, _fy1 = _to_utm.transform(FORTRESS_BBOX_EAST, FORTRESS_BBOX_NORTH)
FORTRESS_UTM_BOX = box(min(_fx0, _fx1), min(_fy0, _fy1), max(_fx0, _fx1), max(_fy0, _fy1))

# Crop on rendered page (2× zoom): только рамка рис. 77 без подписи
CROP = (88, 205, 1155, 915)


def _fig_ink_bounds(mask: np.ndarray) -> tuple[float, float, float, float]:
    from skimage import measure

    h, w = mask.shape
    labels = measure.label(mask)
    best_label, best_score = 0, 0
    for label in range(1, labels.max() + 1):
        ys, xs = np.where(labels == label)
        if len(xs) < 400:
            continue
        cy = ys.mean()
        if cy > h * 0.88:
            continue
        score = len(xs)
        if score > best_score:
            best_score = score
            best_label = label
    if best_label == 0:
        ys, xs = np.where(mask)
    else:
        ys, xs = np.where(labels == best_label)
    return float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())


def _similarity_to_osm(
    fig_bounds: tuple[float, float, float, float],
    osm_bounds: tuple[float, float, float, float],
) -> tuple[float, ...]:
    fx0, fy0, fx1, fy1 = fig_bounds
    ox0, oy0, ox1, oy1 = osm_bounds
    fcx, fcy = (fx0 + fx1) / 2, (fy0 + fy1) / 2
    ocx, ocy = (ox0 + ox1) / 2, (oy0 + oy1) / 2
    fw, fh = max(fx1 - fx0, 1), max(fy1 - fy0, 1)
    ow, oh = max(ox1 - ox0, 1), max(oy1 - oy0, 1)
    scale = min(ow / fw, oh / fh) * 0.94
    a = scale
    e = -scale
    xoff = ocx - a * fcx
    yoff = ocy - e * fcy
    return (a, 0.0, 0.0, e, xoff, yoff)


def _crop_to_utm(col: float, row: float, aff: tuple[float, ...]) -> tuple[float, float]:
    a, b, d, e, xoff, yoff = aff
    return a * col + b * row + xoff, d * col + e * row + yoff


def render_fig_page() -> Image.Image:
    doc = fitz.open(str(PDF_PATH))
    page = doc[FIG_PAGE - 1]
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    doc.close()
    return img.crop(CROP)


def _wall_mask(rgb: np.ndarray) -> np.ndarray:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    red = (r.astype(int) > 155) & (g < 130) & (b < 130)
    dark = (r < 145) & (g < 145) & (b < 145)
    ink = dark & ~red
    return ink


def _walls_from_ink(mask: np.ndarray, aff: tuple[float, ...]) -> MultiPolygon | Polygon:
    h, w = mask.shape
    dots = []
    step = 2
    buf_m = 3.8
    for row in range(0, h, step):
        for col in range(0, w, step):
            if not mask[row, col]:
                continue
            ux, uy = _crop_to_utm(float(col), float(row), aff)
            dots.append(Point(ux, uy).buffer(buf_m, resolution=8))
    if not dots:
        raise RuntimeError("No wall ink in Fig. 77 crop")
    walls = unary_union(dots)
    walls = walls.buffer(2.2, join_style=2).buffer(-1.4, join_style=2)
    walls = make_valid(walls.intersection(FORTRESS_UTM_BOX.buffer(25)))
    return walls


def extract_fig77_vectors(osm_wall_bounds: tuple[float, float, float, float]) -> dict:
    img = render_fig_page()
    rgb = np.array(img)
    mask = _wall_mask(rgb)
    fig_bounds = _fig_ink_bounds(mask)
    aff = _similarity_to_osm(fig_bounds, osm_wall_bounds)
    walls = _walls_from_ink(mask, aff)

    from fortress_geom import FortressPart, _courtyards_from_walls, _clean_poly

    wall_parts: list[FortressPart] = []
    wall_geoms = walls.geoms if walls.geom_type == "MultiPolygon" else [walls]
    for g in wall_geoms:
        cp = _clean_poly(g)
        if cp and cp.area > 40:
            wall_parts.append(FortressPart(cp, WALL_HEIGHT_M, "wall"))
    court_parts = _courtyards_from_walls(wall_parts)
    courtyards: list[tuple[str, Polygon]] = []
    if len(court_parts) >= 3:
        by_north = sorted(court_parts, key=lambda p: p.geometry.centroid.y, reverse=True)
        for name, part in zip(
            ("courtyard_citadel", "courtyard_military", "courtyard_civil"),
            by_north[:3],
        ):
            courtyards.append((name, part.geometry))
    else:
        for i, part in enumerate(court_parts[:3]):
            courtyards.append((f"courtyard_{i}", part.geometry))

    features = []
    for poly in walls.geoms if walls.geom_type == "MultiPolygon" else [walls]:
        if poly.area < 30:
            continue
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": "wall", "source": "krasnozhon_fig77"},
                "geometry": mapping(poly),
            }
        )
    for name, poly in courtyards:
        features.append(
            {
                "type": "Feature",
                "properties": {"kind": name, "source": "krasnozhon_fig77"},
                "geometry": mapping(poly),
            }
        )

    return {
        "type": "FeatureCollection",
        "properties": {
            "source": "Krasnozhon 2012, Fig. 77",
            "affine": aff,
        },
        "features": features,
    }


def load_fig77_geojson(path: Path | None = None) -> dict | None:
    path = path or OUT_GEOJSON
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_debug_warp(osm_wall_bounds: tuple[float, float, float, float]) -> None:
    img = render_fig_page()
    rgb = np.array(img)
    mask = _wall_mask(rgb)
    aff = _similarity_to_osm(_fig_ink_bounds(mask), osm_wall_bounds)
    minx, miny, maxx, maxy = osm_wall_bounds
    pad = 45
    scale = 2.5
    out_w = int((maxx - minx) * scale + pad * 2)
    out_h = int((maxy - miny) * scale + pad * 2)
    canvas = Image.new("RGB", (out_w, out_h), "#1a2530")

    def tx(x: float, y: float) -> tuple[int, int]:
        return int((x - minx) * scale + pad), int(out_h - ((y - miny) * scale + pad))

    h, w = rgb.shape[:2]
    for row in range(0, h, 2):
        for col in range(0, w, 2):
            if not mask[row, col]:
                continue
            ux, uy = _crop_to_utm(float(col), float(row), aff)
            x, y = tx(ux, uy)
            if 0 <= x < out_w and 0 <= y < out_h:
                canvas.putpixel((x, y), (200, 180, 150))

    OUT_DEBUG.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(OUT_DEBUG)


def main() -> int:
    try:
        from skimage import measure  # noqa: F401
    except ImportError:
        print("Installing scikit-image for vectorization...")
        import subprocess
        import sys

        subprocess.check_call([sys.executable, "-m", "pip", "install", "scikit-image", "-q"])

    from render_iso import load_osm
    from fortress_geom import _dedupe_overlapping_walls, build_fortress_parts_raw

    data = load_osm(ROOT / "output" / "osm.json")
    raw = build_fortress_parts_raw(data)
    walls = _dedupe_overlapping_walls([p for p in raw if p.kind == "wall"])
    if not walls:
        print("No OSM walls for GCP", flush=True)
        return 1
    u = unary_union([p.geometry for p in walls])
    bounds = u.bounds

    write_debug_warp(bounds)
    fc = extract_fig77_vectors(bounds)
    OUT_GEOJSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_GEOJSON, "w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False, indent=2)
    print(f"Wrote {OUT_GEOJSON} ({len(fc['features'])} features)")
    print(f"Debug {OUT_DEBUG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())