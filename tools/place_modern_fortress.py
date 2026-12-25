#!/usr/bin/env python3
"""Fit the modern fortress onto the current Kauffer fortress and preview the seat."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from shapely.affinity import rotate, scale, translate
from shapely.geometry import Polygon
from shapely.ops import unary_union

from fortress_geom import FortressPart, build_fortress_parts
from kauffer_geom import load_kauffer
from kauffer_scan import m_to_crop

ROOT = Path(__file__).resolve().parent.parent
PREVIEW_PATH = ROOT / "output" / "kauffer-modern-fortress-fit.png"
FIT_PATH = ROOT / "output" / "kauffer-modern-fortress-fit.json"
TOPDOWN_PATH = ROOT / "output" / "akkerman-ottoman-topdown.png"

SKIP_KINDS = {"shore"}


def _union(geoms: list) -> Polygon | None:
    parts = [g for g in geoms if g is not None and not g.is_empty]
    if not parts:
        return None
    geom = unary_union(parts)
    if geom.is_empty:
        return None
    return geom


def _modern_parts() -> list[FortressPart]:
    return [part for part in build_fortress_parts({}) if part.kind not in SKIP_KINDS]


def _modern_hull(parts: list[FortressPart]):
    mass = _union([p.geometry for p in parts if p.kind in ("wall", "tower", "citadel")])
    if mass is None:
        raise RuntimeError("Modern fortress walls are missing")
    return mass.convex_hull, mass.centroid


def _kauffer_hull(layers: dict):
    fort = _union(
        layers.get("wall", [])
        + layers.get("moat", [])
        + layers.get("citadel", [])
        + layers.get("courtyard", [])
    )
    if fort is None:
        raise RuntimeError("Kauffer fortress layers are missing")
    return fort.convex_hull, fort.centroid


def _apply(geom, rot_deg: float, sc: float, origin: tuple[float, float], shift: tuple[float, float]):
    moved = scale(geom, sc, sc, origin=origin)
    moved = rotate(moved, rot_deg, origin=origin, use_radians=False)
    return translate(moved, shift[0], shift[1])


def estimate_fit(parts: list[FortressPart] | None = None, layers: dict | None = None) -> dict:
    parts = parts if parts is not None else _modern_parts()
    layers = layers if layers is not None else load_kauffer()["layers"]
    src_hull, src_centroid = _modern_hull(parts)
    dst_hull, _dst_centroid = _kauffer_hull(layers)
    origin = (src_centroid.x, src_centroid.y)
    dst_center = (dst_hull.centroid.x, dst_hull.centroid.y)

    best = None
    for sc in np.linspace(0.90, 1.04, 15):
        for rot in np.linspace(-38.0, -18.0, 41):
            fitted = _apply(src_hull, float(rot), float(sc), origin, (0.0, 0.0))
            shift = (dst_center[0] - fitted.centroid.x, dst_center[1] - fitted.centroid.y)
            seated = translate(fitted, shift[0], shift[1])
            iou = seated.intersection(dst_hull).area / max(seated.union(dst_hull).area, 1.0)
            if best is None or iou > best["iou"]:
                best = {
                    "iou": float(iou),
                    "rotation_deg": float(rot),
                    "scale": float(sc),
                    "origin": [origin[0], origin[1]],
                    "shift": [shift[0], shift[1]],
                    "hausdorff_m": float(seated.hausdorff_distance(dst_hull)),
                }
    if best is None:
        raise RuntimeError("Could not fit the modern fortress")

    # Local refine around the coarse peak.
    rot0, sc0 = best["rotation_deg"], best["scale"]
    for sc in np.linspace(sc0 - 0.02, sc0 + 0.02, 9):
        for rot in np.linspace(rot0 - 1.5, rot0 + 1.5, 13):
            fitted = _apply(src_hull, float(rot), float(sc), origin, (0.0, 0.0))
            shift = (dst_center[0] - fitted.centroid.x, dst_center[1] - fitted.centroid.y)
            seated = translate(fitted, shift[0], shift[1])
            iou = seated.intersection(dst_hull).area / max(seated.union(dst_hull).area, 1.0)
            if iou > best["iou"]:
                best = {
                    "iou": float(iou),
                    "rotation_deg": float(rot),
                    "scale": float(sc),
                    "origin": [origin[0], origin[1]],
                    "shift": [shift[0], shift[1]],
                    "hausdorff_m": float(seated.hausdorff_distance(dst_hull)),
                }
    return best


def transform_geom(geom, fit: dict):
    origin = (fit["origin"][0], fit["origin"][1])
    shift = (fit["shift"][0], fit["shift"][1])
    return _apply(geom, fit["rotation_deg"], fit["scale"], origin, shift)


def load_fitted_fortress() -> dict:
    parts = _modern_parts()
    packed = load_kauffer()
    fit = estimate_fit(parts, packed["layers"])
    fitted = [
        FortressPart(
            transform_geom(part.geometry, fit),
            part.height,
            part.kind,
            part.width_m,
            part.name,
            part.shape,
        )
        for part in parts
    ]
    return {"parts": fitted, "fit": fit, "meta": packed["meta"], "layers": packed["layers"]}


def fortress_block(parts: list[FortressPart]):
    return _union([p.geometry for p in parts if p.kind in ("wall", "tower", "citadel", "moat") or p.kind.startswith("courtyard")])


def _draw_outline(draw: ImageDraw.ImageDraw, geom, meta: dict, color: tuple[int, int, int], width: int) -> None:
    if geom is None or geom.is_empty:
        return
    polys = [geom] if geom.geom_type == "Polygon" else list(getattr(geom, "geoms", []))
    for poly in polys:
        if poly.geom_type != "Polygon":
            continue
        pts = [m_to_crop(x, y, meta) for x, y in poly.exterior.coords]
        if len(pts) >= 2:
            draw.line(pts, fill=color, width=width)
        for hole in poly.interiors:
            hpts = [m_to_crop(x, y, meta) for x, y in hole.coords]
            if len(hpts) >= 2:
                draw.line(hpts, fill=color, width=width)


def write_preview(fitted: dict) -> None:
    meta = fitted["meta"]
    if TOPDOWN_PATH.exists():
        img = Image.open(TOPDOWN_PATH).convert("RGB")
    else:
        img = Image.new("RGB", (int(meta["width"]), int(meta["height"])), "#cbb892")
    draw = ImageDraw.Draw(img)
    layers = fitted["layers"]
    kauffer = _union(
        layers.get("wall", [])
        + layers.get("moat", [])
        + layers.get("citadel", [])
        + layers.get("courtyard", [])
    )
    _draw_outline(draw, kauffer.convex_hull if kauffer is not None else None, meta, (240, 200, 40), 3)
    colors = {
        "moat": (40, 70, 90),
        "courtyard_civil": (180, 150, 90),
        "courtyard_military": (90, 140, 80),
        "courtyard_citadel": (210, 190, 120),
        "wall": (20, 180, 220),
        "tower": (20, 180, 220),
        "citadel": (40, 210, 90),
        "minaret": (230, 230, 210),
    }
    order = [
        "moat",
        "courtyard_civil",
        "courtyard_military",
        "courtyard_citadel",
        "wall",
        "tower",
        "citadel",
        "minaret",
    ]
    by_kind: dict[str, list] = {}
    for part in fitted["parts"]:
        by_kind.setdefault(part.kind, []).append(part.geometry)
    for kind in order:
        for geom in by_kind.get(kind, []):
            _draw_outline(draw, geom, meta, colors.get(kind, (20, 180, 220)), 3)
    PREVIEW_PATH.parent.mkdir(parents=True, exist_ok=True)
    img.save(PREVIEW_PATH, optimize=True)


def main() -> int:
    fitted = load_fitted_fortress()
    write_preview(fitted)
    FIT_PATH.write_text(json.dumps(fitted["fit"], indent=2), encoding="utf-8")
    fit = fitted["fit"]
    print(
        f"Fit iou={fit['iou']:.3f} rot={fit['rotation_deg']:.2f}deg "
        f"scale={fit['scale']:.3f} hausdorff={fit['hausdorff_m']:.1f}m",
        file=sys.stderr,
    )
    print(f"Wrote {PREVIEW_PATH}", file=sys.stderr)
    print(f"Wrote {FIT_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
