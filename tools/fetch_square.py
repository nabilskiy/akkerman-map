#!/usr/bin/env python3
"""Fetch paths, trees and park detail for Mykhailivskyi Square."""

from __future__ import annotations

import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

from config import SQUARE_EAST, SQUARE_NORTH, SQUARE_SOUTH, SQUARE_WEST
from fetch_osm import _merge_elements, _query_overpass

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"

SQUARE_QUERY = f"""
[out:json][timeout:60];
(
  way["leisure"="park"]({SQUARE_SOUTH},{SQUARE_WEST},{SQUARE_NORTH},{SQUARE_EAST});
  relation["leisure"="park"]({SQUARE_SOUTH},{SQUARE_WEST},{SQUARE_NORTH},{SQUARE_EAST});
  way["highway"~"^(footway|path|pedestrian|steps)$"]({SQUARE_SOUTH},{SQUARE_WEST},{SQUARE_NORTH},{SQUARE_EAST});
  way["landuse"~"^(grass|recreation_ground|village_green)$"]({SQUARE_SOUTH},{SQUARE_WEST},{SQUARE_NORTH},{SQUARE_EAST});
  node["natural"="tree"]({SQUARE_SOUTH},{SQUARE_WEST},{SQUARE_NORTH},{SQUARE_EAST});
  way["natural"="tree_row"]({SQUARE_SOUTH},{SQUARE_WEST},{SQUARE_NORTH},{SQUARE_EAST});
  node["historic"~"monument|memorial"]({SQUARE_SOUTH},{SQUARE_WEST},{SQUARE_NORTH},{SQUARE_EAST});
  node["tourism"="artwork"]({SQUARE_SOUTH},{SQUARE_WEST},{SQUARE_NORTH},{SQUARE_EAST});
  node["amenity"="fountain"]({SQUARE_SOUTH},{SQUARE_WEST},{SQUARE_NORTH},{SQUARE_EAST});
  way["amenity"="fountain"]({SQUARE_SOUTH},{SQUARE_WEST},{SQUARE_NORTH},{SQUARE_EAST});
);
out geom;
>;
out geom;
"""

KEEP_NODE = (
    ("natural", "tree"),
    ("tourism", "artwork"),
    ("amenity", "fountain"),
)
KEEP_WAY_KEYS = {
    "leisure": {"park", "garden"},
    "highway": {"footway", "path", "pedestrian", "steps"},
    "landuse": {"grass", "recreation_ground", "village_green"},
    "natural": {"tree_row"},
    "amenity": {"fountain"},
}


def _wanted_way(tags: dict[str, str]) -> bool:
    if tags.get("historic") in {"monument", "memorial"}:
        return True
    return any(tags.get(key) in values for key, values in KEEP_WAY_KEYS.items())


def _wanted_node(tags: dict[str, str]) -> bool:
    if tags.get("historic") in {"monument", "memorial"}:
        return True
    return any(tags.get(key) == value for key, value in KEEP_NODE)


def _fetch_osm_map() -> dict:
    url = "https://api.openstreetmap.org/api/0.6/map"
    resp = requests.get(
        url,
        params={"bbox": f"{SQUARE_WEST},{SQUARE_SOUTH},{SQUARE_EAST},{SQUARE_NORTH}"},
        timeout=90,
        headers={"User-Agent": "akkerman-atlas/0.2 (local dev)"},
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    nodes: dict[int, dict] = {}
    for node in root.findall("node"):
        tags = {tag.get("k"): tag.get("v") for tag in node.findall("tag") if tag.get("k")}
        nodes[int(node.get("id"))] = {
            "type": "node",
            "id": int(node.get("id")),
            "lat": float(node.get("lat")),
            "lon": float(node.get("lon")),
            "tags": tags,
        }
    elements: list[dict] = []
    for node in nodes.values():
        if _wanted_node(node["tags"]):
            elements.append(node)
    for way in root.findall("way"):
        tags = {tag.get("k"): tag.get("v") for tag in way.findall("tag") if tag.get("k")}
        if not _wanted_way(tags):
            continue
        refs = [int(nd.get("ref")) for nd in way.findall("nd")]
        geom = []
        for ref in refs:
            nd = nodes.get(ref)
            if nd is None:
                continue
            geom.append({"lat": nd["lat"], "lon": nd["lon"]})
        if len(geom) < 2:
            continue
        elements.append(
            {
                "type": "way",
                "id": int(way.get("id")),
                "nodes": refs,
                "geometry": geom,
                "tags": tags,
            }
        )
    return {"elements": elements}


def _has_square(data: dict) -> bool:
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        name = tags.get("name") or tags.get("name:uk") or ""
        if tags.get("leisure") == "park" and "сквер" in name.lower():
            return True
        if el.get("id") == 217286886:
            return True
    return False


def main() -> int:
    if not OSM_PATH.exists():
        print("Missing output/osm.json — run fetch_osm.py first", file=sys.stderr)
        return 1
    print("Querying Overpass (Mykhailivskyi Square)…", file=sys.stderr)
    try:
        square = _query_overpass(SQUARE_QUERY)
    except (Exception, SystemExit) as exc:
        print(f"Overpass failed ({exc}); falling back to OSM map API", file=sys.stderr)
        square = _fetch_osm_map()
    if not _has_square(square):
        print("Overpass returned no square polygon; falling back to OSM map API", file=sys.stderr)
        square = _fetch_osm_map()
    if not _has_square(square):
        print("Mykhailivskyi Square polygon was not fetched", file=sys.stderr)
        return 1
    city = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    merged = _merge_elements(city, square)
    OSM_PATH.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
    print(
        f"Merged square into {OSM_PATH} ({len(merged.get('elements', []))} elements, +{len(square.get('elements', []))} fetched)",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
