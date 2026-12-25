#!/usr/bin/env python3
"""Warp the 1793 Kauffer map of Akkerman onto the north-up city plan."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from pyproj import Transformer
from skimage.transform import SimilarityTransform, warp

ROOT = Path(__file__).resolve().parent.parent
POINTS_PATH = ROOT / "data" / "kauffer_control_points.json"
META_PATH = ROOT / "output" / "akkerman-topdown.json"
TOPDOWN_PATH = ROOT / "output" / "akkerman-topdown.png"
OUT_PATH = ROOT / "output" / "kauffer-overlay.png"
CHECK_PATH = ROOT / "output" / "kauffer-align-check.png"


def _lonlat_to_px(lon: float, lat: float, meta: dict, to_utm: Transformer) -> tuple[float, float]:
    x, y = to_utm.transform(lon, lat)
    px = (x - meta["minx"]) * meta["px_per_m"]
    py = (meta["maxy"] - y) * meta["px_per_m"]
    return px, py


def main() -> int:
    if not POINTS_PATH.exists() or not META_PATH.exists() or not TOPDOWN_PATH.exists():
        print("Missing control points or top-down map", file=sys.stderr)
        return 1

    spec = json.loads(POINTS_PATH.read_text(encoding="utf-8"))
    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    scan_path = ROOT / spec["scan"]
    if not scan_path.exists():
        print(f"Missing scan {scan_path}", file=sys.stderr)
        return 1

    to_utm = Transformer.from_crs("EPSG:4326", meta["crs"], always_xy=True)
    fit_pts = [pt for pt in spec["points"] if pt.get("fit", True)]
    src = []
    dst = []
    for pt in fit_pts:
        src.append(pt["scan_xy"])
        dst.append(_lonlat_to_px(pt["lon"], pt["lat"], meta, to_utm))
    if len(src) < 2:
        print("Need at least 2 fit control points", file=sys.stderr)
        return 1

    src_xy = np.array(src, dtype=float)
    dst_xy = np.array(dst, dtype=float)
    forward = SimilarityTransform()
    if not forward.estimate(src_xy, dst_xy):
        print("Could not estimate Kauffer transform", file=sys.stderr)
        return 1
    inverse = SimilarityTransform()
    if not inverse.estimate(dst_xy, src_xy):
        print("Could not estimate Kauffer inverse transform", file=sys.stderr)
        return 1
    print(
        f"Similarity scale={forward.scale:.4f} rot={np.degrees(forward.rotation):.2f} deg",
        file=sys.stderr,
    )
    for pt in spec["points"]:
        target = np.array(_lonlat_to_px(pt["lon"], pt["lat"], meta, to_utm))
        pred = forward(np.array([pt["scan_xy"]], dtype=float))[0]
        err = float(np.linalg.norm(pred - target))
        role = "fit" if pt.get("fit", True) else "check"
        print(f"  {role} {pt['name']}: {err:.1f}px -> {pred[0]:.1f},{pred[1]:.1f}", file=sys.stderr)

    Image.MAX_IMAGE_PIXELS = None
    scan = np.asarray(Image.open(scan_path).convert("RGB"))
    warped = warp(
        scan,
        inverse_map=inverse,
        output_shape=(meta["height"], meta["width"]),
        order=1,
        cval=0,
        preserve_range=True,
    ).astype(np.uint8)
    alpha = warp(
        np.ones(scan.shape[:2], dtype=float),
        inverse_map=inverse,
        output_shape=(meta["height"], meta["width"]),
        order=1,
        cval=0,
    )
    overlay = Image.fromarray(np.dstack([warped, np.clip(alpha * 255, 0, 255).astype(np.uint8)]))
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    overlay.save(OUT_PATH)

    base = Image.open(TOPDOWN_PATH).convert("RGBA")
    faded = overlay.copy()
    faded.putalpha(faded.getchannel("A").point(lambda a: int(a * 0.55)))
    check = Image.alpha_composite(base, faded).convert("RGB")
    check.save(CHECK_PATH, optimize=True)

    print(f"Wrote {OUT_PATH}", file=sys.stderr)
    print(f"Wrote {CHECK_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
