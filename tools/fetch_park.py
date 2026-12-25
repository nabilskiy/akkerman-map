#!/usr/bin/env python3
"""Fetch park, paths, greenery and elevation for the Park Peremohy test district."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

from config import PARK_EAST, PARK_NORTH, PARK_SOUTH, PARK_WEST
from fetch_osm import _merge_elements, _query_overpass

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
ELEV_PATH = ROOT / "output" / "park_elevation.json"

PARK_QUERY = f"""
[out:json][timeout:60];
(
  way["leisure"="park"]({PARK_SOUTH},{PARK_WEST},{PARK_NORTH},{PARK_EAST});
  relation["leisure"="park"]({PARK_SOUTH},{PARK_WEST},{PARK_NORTH},{PARK_EAST});
  way["leisure"="garden"]({PARK_SOUTH},{PARK_WEST},{PARK_NORTH},{PARK_EAST});
  way["highway"~"^(footway|path|pedestrian|steps)$"]({PARK_SOUTH},{PARK_WEST},{PARK_NORTH},{PARK_EAST});
  way["landuse"~"^(grass|recreation_ground|village_green)$"]({PARK_SOUTH},{PARK_WEST},{PARK_NORTH},{PARK_EAST});
  node["natural"="tree"]({PARK_SOUTH},{PARK_WEST},{PARK_NORTH},{PARK_EAST});
  way["natural"="tree_row"]({PARK_SOUTH},{PARK_WEST},{PARK_NORTH},{PARK_EAST});
  node["historic"~"monument|memorial"]({PARK_SOUTH},{PARK_WEST},{PARK_NORTH},{PARK_EAST});
  way["historic"~"monument|memorial"]({PARK_SOUTH},{PARK_WEST},{PARK_NORTH},{PARK_EAST});
  node["tourism"="artwork"]({PARK_SOUTH},{PARK_WEST},{PARK_NORTH},{PARK_EAST});
);
out geom;
>;
out geom;
"""


def fetch_elevation() -> dict:
    # Coarse grid over the test frame. Open-Meteo uses a public elevation model.
    lats: list[float] = []
    lons: list[float] = []
    steps = 8
    for i in range(steps):
        lat = PARK_SOUTH + (PARK_NORTH - PARK_SOUTH) * i / (steps - 1)
        for j in range(steps):
            lon = PARK_WEST + (PARK_EAST - PARK_WEST) * j / (steps - 1)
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
        "south": PARK_SOUTH,
        "west": PARK_WEST,
        "north": PARK_NORTH,
        "east": PARK_EAST,
        "samples": samples,
    }


def main() -> int:
    if not OSM_PATH.exists():
        print("Missing output/osm.json — run fetch_osm.py first", file=sys.stderr)
        return 1
    print("Querying Overpass (Park Peremohy district)…", file=sys.stderr)
    park = _query_overpass(PARK_QUERY)
    city = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    merged = _merge_elements(city, park)
    OSM_PATH.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
    print(
        f"Merged park district into {OSM_PATH} ({len(merged.get('elements', []))} elements, +{len(park.get('elements', []))} fetched)",
        file=sys.stderr,
    )

    print("Fetching elevation grid…", file=sys.stderr)
    grid = fetch_elevation()
    ELEV_PATH.write_text(json.dumps(grid, indent=2), encoding="utf-8")
    zs = [s["elev_m"] for s in grid["samples"]]
    print(f"Wrote {ELEV_PATH} ({min(zs):.1f}–{max(zs):.1f} m)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
