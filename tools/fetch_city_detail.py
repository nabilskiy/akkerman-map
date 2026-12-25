#!/usr/bin/env python3
"""Fetch parks, trees, railway, port piers and market detail for the whole city."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from config import BBOX_EAST, BBOX_NORTH, BBOX_SOUTH, BBOX_WEST
from fetch_osm import _merge_elements, _query_overpass

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"

CITY_DETAIL_QUERY = f"""
[out:json][timeout:180];
(
  way["leisure"~"^(park|garden)$"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  relation["leisure"~"^(park|garden)$"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["highway"~"^(footway|path|pedestrian|steps)$"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["landuse"~"^(grass|recreation_ground|village_green|railway|retail|forest)$"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  relation["landuse"="forest"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["natural"~"^(wood|scrub|wetland)$"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  relation["natural"~"^(wood|scrub|wetland)$"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  node["natural"="tree"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["natural"="tree_row"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  node["historic"~"monument|memorial"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  node["tourism"="artwork"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  node["amenity"="fountain"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["amenity"="fountain"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["railway"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["public_transport"="platform"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["man_made"~"^(pier|quay|breakwater)$"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  node["amenity"="ferry_terminal"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["amenity"="marketplace"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
);
out geom;
>;
out geom;
"""


def main() -> int:
    if not OSM_PATH.exists():
        print("Missing output/osm.json — run fetch_osm.py first", file=sys.stderr)
        return 1
    print("Querying Overpass (city parks, rail, port, trees)…", file=sys.stderr)
    extra = None
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            extra = _query_overpass(CITY_DETAIL_QUERY)
            break
        except (Exception, SystemExit) as exc:
            last_err = exc if isinstance(exc, Exception) else Exception(str(exc))
            wait = 8 * (attempt + 1)
            print(f"City detail fetch failed ({exc}); retry in {wait}s", file=sys.stderr)
            time.sleep(wait)
    if extra is None:
        raise SystemExit(last_err)
    city = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    merged = _merge_elements(city, extra)
    OSM_PATH.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
    print(
        f"Merged city detail into {OSM_PATH} ({len(merged.get('elements', []))} elements, +{len(extra.get('elements', []))} fetched)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
