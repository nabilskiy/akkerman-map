#!/usr/bin/env python3
"""Fetch school campuses, buildings, pitches and playgrounds."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from config import BBOX_EAST, BBOX_NORTH, BBOX_SOUTH, BBOX_WEST
from fetch_osm import _merge_elements, _query_overpass

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"

SCHOOL_QUERY = f"""
[out:json][timeout:120];
(
  nwr["amenity"="school"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  nwr["amenity"="music_school"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  nwr["building"="school"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["leisure"="pitch"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["leisure"="track"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["leisure"="playground"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["leisure"="sports_centre"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
  way["highway"~"^(footway|path|pedestrian|steps)$"]({BBOX_SOUTH},{BBOX_WEST},{BBOX_NORTH},{BBOX_EAST});
);
out geom;
>;
out geom;
"""


def main() -> int:
    if not OSM_PATH.exists():
        print("Missing output/osm.json — run fetch_osm.py first", file=sys.stderr)
        return 1
    print("Querying Overpass (schools, pitches, playgrounds)…", file=sys.stderr)
    extra = None
    last_err: Exception | None = None
    for attempt in range(4):
        try:
            extra = _query_overpass(SCHOOL_QUERY)
            break
        except (Exception, SystemExit) as exc:
            last_err = exc if isinstance(exc, Exception) else Exception(str(exc))
            wait = 8 * (attempt + 1)
            print(f"School fetch failed ({exc}); retry in {wait}s", file=sys.stderr)
            time.sleep(wait)
    if extra is None:
        raise SystemExit(last_err)
    city = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    merged = _merge_elements(city, extra)
    OSM_PATH.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
    print(
        f"Merged schools into {OSM_PATH} ({len(merged.get('elements', []))} elements, +{len(extra.get('elements', []))} fetched)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
