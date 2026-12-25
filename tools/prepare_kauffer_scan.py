#!/usr/bin/env python3
"""Crop the 1793 Kauffer scan and record the sheet scale."""

from __future__ import annotations

import json
import sys

from PIL import Image

from kauffer_scan import (
    CROP_PATH,
    MAP_CROP,
    META_PATH,
    SCALE_PX,
    SCALE_TOISES,
    SCAN_PATH,
    TOISE_M,
)


def main() -> int:
    if not SCAN_PATH.exists():
        print(f"Missing scan {SCAN_PATH}", file=sys.stderr)
        return 1
    Image.MAX_IMAGE_PIXELS = None
    scan = Image.open(SCAN_PATH).convert("RGB")
    x0, y0, x1, y1 = MAP_CROP
    crop = scan.crop(MAP_CROP)
    CROP_PATH.parent.mkdir(parents=True, exist_ok=True)
    crop.save(CROP_PATH)
    scale_px = float(SCALE_PX[1] - SCALE_PX[0])
    scale_m = SCALE_TOISES * TOISE_M
    px_per_m = scale_px / scale_m
    meta = {
        "scan": "docs/maps_1700/Топографічна_карта_Аккерману_(1793).jpg",
        "crop": [x0, y0, x1, y1],
        "width": crop.size[0],
        "height": crop.size[1],
        "scale_px": scale_px,
        "scale_toises": SCALE_TOISES,
        "scale_m": round(scale_m, 3),
        "px_per_m": round(px_per_m, 6),
        "north_up": True,
    }
    META_PATH.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"Wrote {CROP_PATH} ({crop.size[0]}×{crop.size[1]})", file=sys.stderr)
    print(f"Scale {scale_px:.0f}px = {SCALE_TOISES:.0f} toises = {scale_m:.1f}m, {px_per_m:.3f} px/m", file=sys.stderr)
    print(f"Wrote {META_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
