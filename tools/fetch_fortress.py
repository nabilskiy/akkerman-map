#!/usr/bin/env python3
"""Fetch paths, trees and elevation around the fortress and adjacent streets."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

from config import FORT_EAST, FORT_NORTH, FORT_SOUTH, FORT_WEST
from fetch_osm import _merge_elements, _query_overpass

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
ELEV_PATH = ROOT / "output" / "fortress_elevation.json"

FORT_QUERY = f"""
[out:json][timeout:60];
(
  way["highway"~"^(footway|path|pedestrian|steps)$"]({FORT_SOUTH},{FORT_WEST},{FORT_NORTH},{FORT_EAST});
  way["landuse"~"^(grass|recreation_ground|village_green)$"]({FORT_SOUTH},{FORT_WEST},{FORT_NORTH},{FORT_EAST});
  node["natural"="tree"]({FORT_SOUTH},{FORT_WEST},{FORT_NORTH},{FORT_EAST});
  way["natural"="tree_row"]({FORT_SOUTH},{FORT_WEST},{FORT_NORTH},{FORT_EAST});
  node["historic"~"monument|memorial"]({FORT_SOUTH},{FORT_WEST},{FORT_NORTH},{FORT_EAST});
  node["tourism"="artwork"]({FORT_SOUTH},{FORT_WEST},{FORT_NORTH},{FORT_EAST});
);
out geom;
>;
out geom;
"""


def fetch_elevation() -> dict:
    lats: list[float] = []
    lons: list[float] = []
    steps = 8
    for i in range(steps):
        lat = FORT_SOUTH + (FORT_NORTH - FORT_SOUTH) * i / (steps - 1)
        for j in range(steps):
            lon = FORT_WEST + (FORT_EAST - FORT_WEST) * j / (steps - 1)
            lats.append(lat)
            lons.append(lon)
    url = "https://api.open-meteo.com/v1/elevation"
    resp = requests.get(
        url,
        params={"latitude": ",".join(f"{v:.6f}" for v in lats), "longitude": ",".join(f"{v:.6f}" for v in lons)},
        timeout=60,
        headers={"User-Agent": "akkerman-atlas/0.2 (local dev)"},
    )
    resp.raise_for_status()
    elev = resp.json().get("elevation") or []
    if len(elev) != len(lats):
        raise SystemExit(f"Elevation grid mismatch: {len(elev)} != {len(lats)}")
    samples = [
        {"lat": lat, "lon": lon, "elev_m": float(z)}
        for lat, lon, z in zip(lats, lons, elev)
    ]
    return {
        "source": "Open-Meteo elevation",
        "south": FORT_SOUTH,
        "west": FORT_WEST,
        "north": FORT_NORTH,
        "east": FORT_EAST,
        "samples": samples,
    }


def main() -> int:
    if not OSM_PATH.exists():
        print("Missing output/osm.json — run fetch_osm.py first", file=sys.stderr)
        return 1
    print("Querying Overpass (fortress streets)…", file=sys.stderr)
    extra = _query_overpass(FORT_QUERY)
    city = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    merged = _merge_elements(city, extra)
    OSM_PATH.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
    print(
        f"Merged fortress streets into {OSM_PATH} ({len(merged.get('elements', []))} elements, +{len(extra.get('elements', []))} fetched)",
        file=sys.stderr,
    )

    print("Fetching fortress elevation grid…", file=sys.stderr)
    grid = fetch_elevation()
    ELEV_PATH.write_text(json.dumps(grid, indent=2), encoding="utf-8")
    zs = [s["elev_m"] for s in grid["samples"]]
    print(f"Wrote {ELEV_PATH} ({min(zs):.1f}–{max(zs):.1f} m)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
