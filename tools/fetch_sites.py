#!/usr/bin/env python3
"""Fetch OSM detail and elevation for Sonyachna, Kishinevska and Parkova sites."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import requests

from config import SITE_FRAMES
from fetch_osm import _merge_elements, _query_overpass

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
ELEV_PATH = ROOT / "output" / "sites_elevation.json"


def _site_query(south: float, west: float, north: float, east: float) -> str:
    bbox = f"{south},{west},{north},{east}"
    return f"""
[out:json][timeout:120];
(
  nwr["leisure"]({bbox});
  nwr["sport"]({bbox});
  nwr["landuse"]({bbox});
  nwr["natural"]({bbox});
  nwr["amenity"~"^(playground|fountain|shelter|bench)$"]({bbox});
  way["highway"~"^(footway|path|track|steps|cycleway|pedestrian|raceway|service)$"]({bbox});
  way["barrier"]({bbox});
  nwr["man_made"]({bbox});
  node["natural"="tree"]({bbox});
  way["natural"="tree_row"]({bbox});
);
out geom;
>;
out geom;
"""


def fetch_elevation() -> dict:
    samples: list[dict] = []
    url = "https://api.open-meteo.com/v1/elevation"
    headers = {"User-Agent": "akkerman-atlas/0.2 (local dev)"}
    for name, (south, west, north, east) in SITE_FRAMES.items():
        steps = 7
        lats: list[float] = []
        lons: list[float] = []
        for i in range(steps):
            lat = south + (north - south) * i / (steps - 1)
            for j in range(steps):
                lon = west + (east - west) * j / (steps - 1)
                lats.append(lat)
                lons.append(lon)
        resp = requests.get(
            url,
            params={
                "latitude": ",".join(f"{v:.6f}" for v in lats),
                "longitude": ",".join(f"{v:.6f}" for v in lons),
            },
            timeout=60,
            headers=headers,
        )
        resp.raise_for_status()
        elev = resp.json().get("elevation") or []
        if len(elev) != len(lats):
            raise SystemExit(f"Elevation grid mismatch for {name}: {len(elev)} != {len(lats)}")
        for lat, lon, z in zip(lats, lons, elev):
            samples.append(
                {
                    "site": name,
                    "lat": lat,
                    "lon": lon,
                    "elev_m": float(z),
                    "south": south,
                    "west": west,
                    "north": north,
                    "east": east,
                }
            )
        time.sleep(0.4)
    return {"source": "Open-Meteo elevation", "samples": samples}


def main() -> int:
    if not OSM_PATH.exists():
        print("Missing output/osm.json — run fetch_osm.py first", file=sys.stderr)
        return 1
    city = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    fetched = 0
    for name, frame in SITE_FRAMES.items():
        print(f"Querying Overpass ({name})…", file=sys.stderr)
        extra = None
        last_err: Exception | None = None
        for attempt in range(5):
            try:
                extra = _query_overpass(_site_query(*frame))
                break
            except (Exception, SystemExit) as exc:
                last_err = exc if isinstance(exc, Exception) else Exception(str(exc))
                wait = 8 * (attempt + 1)
                print(f"{name} fetch failed ({exc}); retry in {wait}s", file=sys.stderr)
                time.sleep(wait)
        if extra is None:
            raise SystemExit(last_err)
        before = len(city.get("elements", []))
        city = _merge_elements(city, extra)
        added = len(city.get("elements", [])) - before
        fetched += len(extra.get("elements", []))
        print(f"Merged {name}: +{added} new, {len(extra.get('elements', []))} fetched", file=sys.stderr)
    OSM_PATH.write_text(json.dumps(city, ensure_ascii=False), encoding="utf-8")
    print(
        f"Wrote {OSM_PATH} ({len(city.get('elements', []))} elements, fetched {fetched})",
        file=sys.stderr,
    )
    print("Fetching elevation grids…", file=sys.stderr)
    ELEV_PATH.write_text(json.dumps(fetch_elevation(), ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {ELEV_PATH}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
