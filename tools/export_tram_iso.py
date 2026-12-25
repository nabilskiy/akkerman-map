#!/usr/bin/env python3
"""Project the horse-tram route onto the isometric map pixels."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString

from config import UTM_EPSG
from iso_math import iso_project

ROOT = Path(__file__).resolve().parent.parent
META_PATH = ROOT / "output" / "akkerman-modern.json"
TRAM_PATH = ROOT / "data" / "horse_tram.geojson"
OUT_PATH = ROOT / "output" / "horse_tram_iso.json"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"


def _to_pixel(lon: float, lat: float, meta: dict, to_utm: Transformer) -> list[float]:
    x, y = to_utm.transform(lon, lat)
    sx, sy = iso_project(x, y, 0.0, meta["ox"], meta["oy"])
    px = sx - meta["min_sx"] + meta["margin"]
    py = sy - meta["min_sy"] + meta["margin"]
    return [round(px, 2), round(py, 2)]


def main() -> int:
    if not META_PATH.exists():
        print("Missing output/akkerman-modern.json — run render_iso.py first", file=sys.stderr)
        return 1
    if not TRAM_PATH.exists():
        print("Missing data/horse_tram.geojson", file=sys.stderr)
        return 1

    meta = json.loads(META_PATH.read_text(encoding="utf-8"))
    tram = json.loads(TRAM_PATH.read_text(encoding="utf-8"))
    to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

    path: list[list[float]] = []
    stop: list[float] | None = None
    length_m = 0.0
    for feat in tram.get("features") or []:
        geom = feat.get("geometry") or {}
        kind = (feat.get("properties") or {}).get("kind")
        if geom.get("type") == "LineString":
            coords = geom["coordinates"]
            path = [_to_pixel(lon, lat, meta, to_utm) for lon, lat in coords]
            utm = [to_utm.transform(lon, lat) for lon, lat in coords]
            if len(utm) >= 2:
                length_m = LineString(utm).length
        elif geom.get("type") == "Point" and kind == "stop":
            lon, lat = geom["coordinates"]
            stop = _to_pixel(lon, lat, meta, to_utm)

    if len(path) < 2:
        print("Horse-tram route is empty", file=sys.stderr)
        return 1

    # Akkermanika: 12 versts per hour, 1 verst = 1.0668 km.
    speed_mps = 12 * 1.0668 * 1000 / 3600
    loop_seconds = length_m / speed_mps if speed_mps else 90
    payload = {
        "width": meta["width"],
        "height": meta["height"],
        "path": path,
        "stop": stop or path[0],
        "length_m": round(length_m, 1),
        "speed_mps": round(speed_mps, 3),
        "loop_seconds": round(loop_seconds, 1),
        "pause_seconds": 4.0,
        "iso_scale": meta.get("iso_scale", 3.2),
    }
    OUT_PATH.write_text(json.dumps(payload), encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(path)} points)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
