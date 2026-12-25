#!/usr/bin/env python3
"""Fetch churches and the central stadium into osm.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import requests

from fetch_osm import _merge_elements

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
STADIUM_BBOX = "30.3496,46.1888,30.3534,46.1916"
STADIUM_WAYS = {
    478526492,
    199767406,
    199767407,
    478526493,
    478526495,
    478526537,
    478526544,
    478526558,
}


def _osm_map(bbox: str) -> dict:
    headers = {"User-Agent": "akkerman-atlas/0.2 (local dev)"}
    resp = requests.get(
        "https://api.openstreetmap.org/api/0.6/map.json",
        params={"bbox": bbox},
        headers=headers,
        timeout=60,
    )
    resp.raise_for_status()
    raw = resp.json()
    nodes = {el["id"]: el for el in raw.get("elements") or [] if el.get("type") == "node"}
    elements = []
    for el in raw.get("elements") or []:
        if el.get("type") != "way" or el.get("id") not in STADIUM_WAYS:
            continue
        geom = []
        for nid in el.get("nodes") or []:
            node = nodes.get(nid)
            if node:
                geom.append({"lat": node["lat"], "lon": node["lon"]})
        elements.append(
            {
                "type": "way",
                "id": el["id"],
                "tags": el.get("tags") or {},
                "geometry": geom,
            }
        )
    return {"elements": elements}


def main() -> int:
    if not OSM_PATH.exists():
        print("Missing output/osm.json — run fetch_osm.py first", file=sys.stderr)
        return 1
    extra = _osm_map(STADIUM_BBOX)
    city = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    merged = _merge_elements(city, extra)
    OSM_PATH.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
    print(
        f"Merged landmarks into {OSM_PATH} ({len(merged.get('elements', []))} elements, +{len(extra.get('elements', []))} fetched)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
