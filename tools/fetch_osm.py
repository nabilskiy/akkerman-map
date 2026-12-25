#!/usr/bin/env python3
"""Fetch OSM features in the project bbox via Overpass."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

from config import (
    BBOX_EAST,
    BBOX_NORTH,
    BBOX_SOUTH,
    BBOX_WEST,
    FORTRESS_BBOX_EAST,
    FORTRESS_BBOX_NORTH,
    FORTRESS_BBOX_SOUTH,
    FORTRESS_BBOX_WEST,
)

OVERPASS_ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.osm.ch/api/interpreter",
]

FS = FORTRESS_BBOX_SOUTH
FW = FORTRESS_BBOX_WEST
FN = FORTRESS_BBOX_NORTH
FE = FORTRESS_BBOX_EAST

CITY_QUERY = f"""
[out:json][timeout:180];
(
  way["building"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  relation["building"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["highway"~"^(primary|secondary|tertiary|residential|unclassified|service|living_street|pedestrian)$"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["natural"="water"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["natural"="wetland"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["waterway"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["landuse"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  relation["landuse"="cemetery"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  relation["natural"="water"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  relation["natural"="wetland"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
);
out geom;
>;
out geom;
"""

FORTRESS_QUERY = f"""
[out:json][timeout:90];
(
  way["barrier"]({FS},{FW},{FN},{FE});
  way["historic"]({FS},{FW},{FN},{FE});
  way["ruins"]({FS},{FW},{FN},{FE});
  way["man_made"~"tower|fortification"]({FS},{FW},{FN},{FE});
  way["building"~"castle|ruins|fortress"]({FS},{FW},{FN},{FE});
  way["building:part"]({FS},{FW},{FN},{FE});
  relation["historic"]({FS},{FW},{FN},{FE});
  relation["building"]({FS},{FW},{FN},{FE});
  relation["barrier"]({FS},{FW},{FN},{FE});
  node["man_made"="tower"]({FS},{FW},{FN},{FE});
  node["historic"]({FS},{FW},{FN},{FE});
);
out geom;
>;
out geom;
"""


def _query_overpass(query: str) -> dict:
    headers = {
        "User-Agent": "akkerman-atlas/0.2 (local dev)",
        "Accept": "application/json",
    }
    last_err: Exception | None = None
    for url in OVERPASS_ENDPOINTS:
        try:
            resp = requests.post(url, data=query, headers=headers, timeout=180)
            resp.raise_for_status()
            payload = resp.json()
            if not isinstance(payload, dict) or "elements" not in payload:
                raise ValueError(f"Overpass response without elements from {url}")
            if not payload.get("elements"):
                raise ValueError(f"Overpass response with no elements from {url}")
            return payload
        except Exception as e:
            last_err = e
            print(f"Failed {url}: {e}", file=sys.stderr)
    raise SystemExit(last_err)


def _merge_elements(a: dict, b: dict) -> dict:
    seen: set[tuple[str, int]] = set()
    merged: list[dict] = []
    for data in (a, b):
        for el in data.get("elements", []):
            key = (el["type"], el["id"])
            if key in seen:
                continue
            seen.add(key)
            merged.append(el)
    out = dict(a)
    out["elements"] = merged
    return out


def main() -> int:
    out = Path(__file__).resolve().parent.parent / "output" / "osm.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    print("Querying Overpass (city)…", file=sys.stderr)
    city = _query_overpass(CITY_QUERY)
    print("Querying Overpass (fortress detail)…", file=sys.stderr)
    fortress = _query_overpass(FORTRESS_QUERY)
    data = _merge_elements(city, fortress)
    out.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {out} ({len(data.get('elements', []))} elements)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())