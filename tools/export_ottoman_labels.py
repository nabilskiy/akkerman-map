#!/usr/bin/env python3
"""Export Ottoman-period labels for the isometric and top-down maps."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from pyproj import Transformer

from config import UTM_EPSG
from iso_math import iso_project
from ottoman_geom import load_ottoman

ROOT = Path(__file__).resolve().parent.parent
ISO_META = ROOT / "output" / "akkerman-ottoman.json"
TOP_META = ROOT / "output" / "akkerman-ottoman-topdown.json"
FORT_PATH = ROOT / "data" / "fortress.geojson"
OUT_PATH = ROOT / "output" / "labels-ottoman.json"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)


def _iso_xy(x: float, y: float, meta: dict) -> list[float]:
    sx, sy = iso_project(x, y, 0.0, meta["ox"], meta["oy"])
    return [round(sx - meta["min_sx"] + meta["margin"], 1), round(sy - meta["min_sy"] + meta["margin"], 1)]


def _top_xy(x: float, y: float, meta: dict) -> list[float]:
    return [
        round((x - meta["minx"]) * meta["px_per_m"], 1),
        round((meta["maxy"] - y) * meta["px_per_m"], 1),
    ]


def _place(name: str, kind: str, priority: int, x: float, y: float, iso_meta: dict, top_meta: dict) -> dict:
    return {
        "n": name,
        "k": kind,
        "p": priority,
        "i": _iso_xy(x, y, iso_meta),
        "t": _top_xy(x, y, top_meta),
    }


def main() -> int:
    if not ISO_META.exists() or not TOP_META.exists():
        print("Missing Ottoman map meta", file=sys.stderr)
        return 1
    iso_meta = json.loads(ISO_META.read_text(encoding="utf-8"))
    top_meta = json.loads(TOP_META.read_text(encoding="utf-8"))
    ottoman = load_ottoman()
    places = []

    fort = json.loads(FORT_PATH.read_text(encoding="utf-8"))
    for feat in fort.get("features") or []:
        props = feat.get("properties") or {}
        kind = props.get("kind")
        name = (props.get("name") or "").strip()
        if kind == "citadel":
            coords = feat["geometry"]["coordinates"][0]
            xs, ys = zip(*[_to_utm.transform(lon, lat) for lon, lat in coords])
            places.append(_place("Цитадель", "fortress", 1, sum(xs) / len(xs), sum(ys) / len(ys), iso_meta, top_meta))
        elif kind in {"tower", "minaret"} and name:
            coords = feat["geometry"]["coordinates"][0]
            xs, ys = zip(*[_to_utm.transform(lon, lat) for lon, lat in coords])
            label = "Мінарет" if kind == "minaret" else name
            places.append(_place(label, "tower", 3, sum(xs) / len(xs), sum(ys) / len(ys), iso_meta, top_meta))

    # Fortress centroid from walls.
    wall_pts = []
    for feat in fort.get("features") or []:
        if (feat.get("properties") or {}).get("kind") != "wall":
            continue
        wall_pts.extend(_to_utm.transform(lon, lat) for lon, lat in feat["geometry"]["coordinates"][0])
    if wall_pts:
        places.append(
            _place(
                "Аккерманська фортеця",
                "fortress",
                0,
                sum(p[0] for p in wall_pts) / len(wall_pts),
                sum(p[1] for p in wall_pts) / len(wall_pts),
                iso_meta,
                top_meta,
            )
        )

    gate = _to_utm.transform(30.350711, 46.200511)
    places.append(_place("Кілійські ворота", "tower", 1, gate[0], gate[1], iso_meta, top_meta))

    for name, pt in ottoman["layers"]["mosque"]:
        places.append(_place(name, "mosque", 1, pt.x, pt.y, iso_meta, top_meta))
    for name, pt in ottoman["layers"]["gate"]:
        places.append(_place(name, "tower", 1, pt.x, pt.y, iso_meta, top_meta))
    for name, pt in ottoman["layers"].get("water_gate", []):
        places.append(_place(name, "tower", 1, pt.x, pt.y, iso_meta, top_meta))
    for name, pt in ottoman["layers"].get("well", []):
        places.append(_place(name, "civic", 2, pt.x, pt.y, iso_meta, top_meta))
    for name, pt in ottoman["layers"].get("mahalle", []):
        places.append(_place(name, "mahalle", 2, pt.x, pt.y, iso_meta, top_meta))
    for kind, label_kind, priority in (
        ("church", "church", 1),
        ("hammam", "hammam", 1),
        ("market", "market", 1),
        ("civic", "civic", 1),
        ("pier", "pier", 1),
        ("ruin", "ruin", 1),
        ("glacis", "park", 2),
    ):
        for name, poly in ottoman["layers"].get(kind, []):
            if not name:
                continue
            places.append(_place(name, label_kind, priority, poly.centroid.x, poly.centroid.y, iso_meta, top_meta))
    for name, poly in ottoman["layers"]["cemetery"]:
        places.append(_place(name or "Кладовище", "cemetery", 1, poly.centroid.x, poly.centroid.y, iso_meta, top_meta))
    for name, poly in ottoman["layers"]["garden"]:
        if name:
            places.append(_place(name, "park", 2, poly.centroid.x, poly.centroid.y, iso_meta, top_meta))
            continue
        if poly.area < 8000:
            continue
        places.append(_place("Сад", "park", 2, poly.centroid.x, poly.centroid.y, iso_meta, top_meta))

    liman = _to_utm.transform(30.3478, 46.2062)
    places.append(_place("Дністровський лиман", "water", 0, liman[0], liman[1], iso_meta, top_meta))

    payload = {
        "iso": {"width": iso_meta["width"], "height": iso_meta["height"]},
        "top": {"width": top_meta["width"], "height": top_meta["height"]},
        "places": places,
        "streets": [],
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {OUT_PATH} places={len(places)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
