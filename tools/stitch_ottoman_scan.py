#!/usr/bin/env python3
"""Stitch Fig. 1 of the 1770-1793 Akkerman topography into a north-up scan."""

from __future__ import annotations

import sys
from io import BytesIO
from pathlib import Path

import numpy as np
import pypdf
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
PDF_PATH = ROOT / "docs" / "55240648.pdf"
OUT_PATH = ROOT / "docs" / "akkerman-1770-1793.png"
FIG_PAGE = 12  # 0-based; the figure is split into horizontal strips


def main() -> int:
    if not PDF_PATH.exists():
        print(f"Missing {PDF_PATH}", file=sys.stderr)
        return 1
    reader = pypdf.PdfReader(str(PDF_PATH))
    strips = [Image.open(BytesIO(im.data)).convert("RGB") for im in reader.pages[FIG_PAGE].images]
    if len(strips) < 2:
        print("Figure strips not found", file=sys.stderr)
        return 1
    width = strips[0].width
    height = sum(strip.height for strip in strips)
    stitched = Image.new("RGB", (width, height), "white")
    y = 0
    # PDF image order is bottom strip first.
    for strip in reversed(strips):
        stitched.paste(strip, (0, y))
        y += strip.height
    # The printed north arrow points left; rotate so north is up.
    north = stitched.rotate(-90, expand=True)
    arr = np.asarray(north)
    mask = np.any(arr < 250, axis=2)
    ys, xs = np.where(mask)
    pad = 16
    crop = north.crop(
        (
            max(0, int(xs.min()) - pad),
            max(0, int(ys.min()) - pad),
            min(north.width, int(xs.max()) + pad),
            min(north.height, int(ys.max()) + pad),
        )
    )
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    crop.save(OUT_PATH)
    print(f"Wrote {OUT_PATH} {crop.size}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
