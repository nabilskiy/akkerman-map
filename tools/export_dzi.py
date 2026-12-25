#!/usr/bin/env python3
"""Slice the isometric PNG into Deep Zoom tiles for the viewer."""

from __future__ import annotations

import math
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
TILE_SIZE = 512
OVERLAP = 1


def main() -> int:
    stem = sys.argv[1] if len(sys.argv) > 1 else "akkerman-modern"
    src_path = ROOT / "output" / f"{stem}.png"
    dzi_path = ROOT / "output" / f"{stem}.dzi"
    tiles_dir = ROOT / "output" / f"{stem}_files"
    if not src_path.exists():
        print(f"Missing output/{stem}.png — render the map first", file=sys.stderr)
        return 1
    Image.MAX_IMAGE_PIXELS = None
    image = Image.open(src_path).convert("RGB")
    width, height = image.size
    max_level = int(math.ceil(math.log2(max(width, height))))
    if tiles_dir.exists():
        for path in tiles_dir.rglob("*"):
            if path.is_file():
                path.unlink()
    tiles_dir.mkdir(parents=True, exist_ok=True)

    for level in range(max_level + 1):
        scale = 2 ** (max_level - level)
        level_w = max(1, int(math.ceil(width / scale)))
        level_h = max(1, int(math.ceil(height / scale)))
        level_img = image if scale == 1 else image.resize((level_w, level_h), Image.Resampling.BOX)
        level_dir = tiles_dir / str(level)
        level_dir.mkdir(parents=True, exist_ok=True)
        cols = int(math.ceil(level_w / TILE_SIZE))
        rows = int(math.ceil(level_h / TILE_SIZE))
        for row in range(rows):
            for col in range(cols):
                x0 = max(0, col * TILE_SIZE - OVERLAP)
                y0 = max(0, row * TILE_SIZE - OVERLAP)
                x1 = min(level_w, (col + 1) * TILE_SIZE + OVERLAP)
                y1 = min(level_h, (row + 1) * TILE_SIZE + OVERLAP)
                tile = level_img.crop((x0, y0, x1, y1))
                tile.save(level_dir / f"{col}_{row}.jpg", quality=86, optimize=True)
        print(f"DZI level {level}: {level_w}×{level_h}, tiles {cols * rows}", file=sys.stderr)

    dzi_path.write_text(
        (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Image TileSize="{tile}" Overlap="{overlap}" Format="jpg" '
            'xmlns="http://schemas.microsoft.com/deepzoom/2008">\n'
            '  <Size Width="{width}" Height="{height}"/>\n'
            "</Image>\n"
        ).format(tile=TILE_SIZE, overlap=OVERLAP, width=width, height=height),
        encoding="utf-8",
    )
    print(f"Wrote {dzi_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
