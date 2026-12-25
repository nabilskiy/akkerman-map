#!/usr/bin/env python3
"""Export named places and streets as isometric and top-down labels."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from config import UTM_EPSG
from iso_math import iso_project
from landmark_detail import landmark_kind

ROOT = Path(__file__).resolve().parent.parent
OSM_PATH = ROOT / "output" / "osm.json"
ISO_META = ROOT / "output" / "akkerman-modern.json"
TOP_META = ROOT / "output" / "akkerman-topdown.json"
FORT_PATH = ROOT / "data" / "fortress.geojson"
OUT_PATH = ROOT / "output" / "labels.json"

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

STREET_HW = {
    "primary",
    "secondary",
    "tertiary",
    "residential",
    "unclassified",
    "living_street",
    "pedestrian",
}
MAJOR_LANDMARKS = {
    "townhall",
    "cinema",
    "culture",
    "arts",
    "hospital",
    "museum",
    "hotel_rus",
    "court",
    "police",
    "fire",
    "library",
    "library_brick",
    "gymnasium",
    "college",
    "post",
    "customs",
    "mansion_yar",
    "mansion_dmit",
    "mansion",
    "ferry",
    "port",
}


def _name(tags: dict) -> str:
    return (tags.get("name:uk") or tags.get("name") or tags.get("name:ru") or "").strip()


def _short_street(name: str) -> str:
    for suffix in (" вулиця", " улица", " провулок", " переулок"):
        if name.lower().endswith(suffix):
            return name[: -len(suffix)].strip()
    return name


def _short_place(name: str) -> str:
    replacements = {
        "Відділ обслуговування дітей та юнацтва Білгород-Дністровської публічної бібліотеки": "Дитяча бібліотека",
        "Євангельська Пресвітеріанська Церква м. Білгорода-Дністровського": "Пресвітеріанська церква",
        "церква Святого Архангела Михаїла УПЦ МП": "Церква Михаїла",
        "Свято-Георгіївська (Болгарська) церква": "Болгарська церква",
        "Білгород-Дністровська фортеця": "Аккерманська фортеця",
        "Білгород-Дністровський морський торговельний порт": "Порт",
        "Розкопки давнього міста Тіра": "Розкопки Тіри",
    }
    return replacements.get(name, name)


def _utm_point(lon: float, lat: float) -> tuple[float, float]:
    return _to_utm.transform(lon, lat)


def _iso_xy(x: float, y: float, meta: dict) -> list[float]:
    sx, sy = iso_project(x, y, 0.0, meta["ox"], meta["oy"])
    return [round(sx - meta["min_sx"] + meta["margin"], 1), round(sy - meta["min_sy"] + meta["margin"], 1)]


def _top_xy(x: float, y: float, meta: dict) -> list[float]:
    return [
        round((x - meta["minx"]) * meta["px_per_m"], 1),
        round((meta["maxy"] - y) * meta["px_per_m"], 1),
    ]


def _way_poly(geom: list[dict]) -> Polygon | None:
    if not geom or len(geom) < 4:
        return None
    coords = [_utm_point(pt["lon"], pt["lat"]) for pt in geom]
    if coords[0] != coords[-1]:
        coords.append(coords[0])
    poly = Polygon(coords)
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.is_empty or poly.geom_type != "Polygon" or poly.area < 8:
        return None
    return poly


def _way_line(geom: list[dict]) -> LineString | None:
    if not geom or len(geom) < 2:
        return None
    line = LineString([_utm_point(pt["lon"], pt["lat"]) for pt in geom])
    return line if line.length >= 18 else None


def _relation_poly(rel: dict) -> Polygon | None:
    parts = []
    for mem in rel.get("members") or []:
        if mem.get("role") not in ("outer", ""):
            continue
        poly = _way_poly(mem.get("geometry") or [])
        if poly is not None:
            parts.append(poly)
    if not parts:
        return None
    merged = unary_union(parts)
    if merged.geom_type == "MultiPolygon":
        merged = max(merged.geoms, key=lambda g: g.area)
    return merged if merged.geom_type == "Polygon" and not merged.is_empty else None


def _angle(p0: list[float], p1: list[float]) -> float:
    ang = math.degrees(math.atan2(p1[1] - p0[1], p1[0] - p0[0]))
    if ang > 90:
        ang -= 180
    if ang < -90:
        ang += 180
    return round(ang, 1)


def _place(name: str, kind: str, priority: int, x: float, y: float, iso_meta: dict, top_meta: dict) -> dict:
    return {
        "n": _short_place(name),
        "k": kind,
        "p": priority,
        "i": _iso_xy(x, y, iso_meta),
        "t": _top_xy(x, y, top_meta),
    }


def _street_priority(hw: str) -> int:
    if hw in {"primary", "secondary"}:
        return 2
    if hw in {"tertiary", "pedestrian"}:
        return 3
    return 4


def main() -> int:
    for path in (OSM_PATH, ISO_META, TOP_META, FORT_PATH):
        if not path.exists():
            print(f"Missing {path}", file=sys.stderr)
            return 1

    data = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    iso_meta = json.loads(ISO_META.read_text(encoding="utf-8"))
    top_meta = json.loads(TOP_META.read_text(encoding="utf-8"))
    fort = json.loads(FORT_PATH.read_text(encoding="utf-8"))

    places: list[dict] = []
    seen: set[str] = set()

    def add_place(name: str, kind: str, priority: int, geom) -> None:
        if not name or geom is None or geom.is_empty:
            return
        label = _short_place(name)
        key = f"{kind}:{label.lower()}"
        if key in seen:
            return
        seen.add(key)
        pt = geom.centroid if hasattr(geom, "centroid") else geom
        places.append(_place(name, kind, priority, pt.x, pt.y, iso_meta, top_meta))

    # Fortress from the cleaned GeoJSON, not the raw OSM site ring.
    fort_geoms = []
    for feat in fort.get("features") or []:
        props = feat.get("properties") or {}
        coords = (feat.get("geometry") or {}).get("coordinates") or []
        if not coords:
            continue
        ring = [_utm_point(lon, lat) for lon, lat in coords[0]]
        if len(ring) < 4:
            continue
        poly = Polygon(ring)
        if poly.is_empty:
            continue
        fort_geoms.append(poly)
        name = props.get("name") or ""
        kind = props.get("kind")
        if kind == "citadel":
            add_place("Цитадель", "fortress", 1, poly)
        elif kind == "tower" and name:
            add_place(name, "tower", 5, poly)
        elif kind == "minaret":
            add_place("Мінарет", "tower", 5, poly)
    if fort_geoms:
        add_place("Аккерманська фортеця", "fortress", 0, unary_union(fort_geoms))

    streets: dict[str, dict] = {}

    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        name = _name(tags)
        etype = el.get("type")

        if etype == "node" and "lat" in el:
            pt = Point(*_utm_point(el["lon"], el["lat"]))
            if tags.get("railway") == "station":
                add_place("Вокзал", "station", 1, pt)
            elif tags.get("historic") == "castle" and name:
                add_place(name, "fortress", 0, pt)
            continue

        if etype == "way":
            geom = el.get("geometry") or []
            hw = tags.get("highway")
            if hw in STREET_HW and name:
                line = _way_line(geom)
                if line is None:
                    continue
                prev = streets.get(name)
                if prev is None or line.length > prev["len"]:
                    mid = line.interpolate(0.5, normalized=True)
                    ahead = line.interpolate(min(line.length, line.project(mid) + 12))
                    streets[name] = {
                        "len": line.length,
                        "hw": hw,
                        "x": mid.x,
                        "y": mid.y,
                        "ax": ahead.x,
                        "ay": ahead.y,
                    }
                continue

            poly = _way_poly(geom)
            if poly is None:
                continue
            if tags.get("leisure") == "park" and name:
                add_place(name, "park", 2, poly)
            elif tags.get("amenity") in {"school", "music_school"} or tags.get("building") == "school":
                if name:
                    add_place(name, "school", 2, poly)
            elif tags.get("amenity") == "place_of_worship" or tags.get("building") in {
                "church",
                "cathedral",
                "chapel",
                "synagogue",
            }:
                if name:
                    add_place(name, "church", 2, poly)
            elif tags.get("amenity") == "marketplace" or "ринок" in name.lower():
                if name:
                    add_place(name, "market", 1, poly)
            elif tags.get("leisure") == "stadium":
                add_place(name or "Стадіон «Дністровець»", "stadium", 1, poly)
            elif tags.get("landuse") == "cemetery" or tags.get("amenity") in {
                "grave_yard",
                "cemetery",
            }:
                cemetery_name = name
                if not cemetery_name and tags.get("religion") == "christian":
                    cemetery_name = "Християнське кладовище"
                add_place(cemetery_name or "Кладовище", "cemetery", 1, poly)
            elif tags.get("natural") == "water" and "лиман" in name.lower():
                add_place(name, "water", 0, poly)
            else:
                kind = landmark_kind(tags, poly)
                if kind and name:
                    add_place(name, kind, 1 if kind in MAJOR_LANDMARKS else 3, poly)
            continue

        if etype == "relation":
            poly = _relation_poly(el)
            if poly is None:
                continue
            if tags.get("leisure") == "park" and name:
                add_place(name, "park", 2, poly)
            elif tags.get("landuse") == "cemetery" or tags.get("amenity") in {
                "grave_yard",
                "cemetery",
            }:
                cemetery_name = name
                if not cemetery_name and tags.get("religion") == "jewish":
                    cemetery_name = "Єврейське кладовище"
                if not cemetery_name and tags.get("religion") == "christian":
                    cemetery_name = "Християнське кладовище"
                add_place(cemetery_name or "Кладовище", "cemetery", 1, poly)
            elif tags.get("amenity") in {"school", "music_school"} and name:
                add_place(name, "school", 2, poly)
            elif tags.get("natural") == "water" and "лиман" in name.lower():
                # Keep the liman label on the water north of the fortress.
                x, y = _utm_point(30.3478, 46.2062)
                add_place("Дністровський лиман", "water", 0, Point(x, y))
            elif "порт" in name.lower():
                add_place(name, "port", 1, poly)
            elif tags.get("historic") == "archaeological_site" and name:
                add_place(name, "tyra", 1, poly)
            elif name:
                kind = landmark_kind(tags, poly)
                if kind:
                    add_place(name, kind, 1 if kind in MAJOR_LANDMARKS else 3, poly)

    street_labels = []
    for name, item in streets.items():
        iso_a = _iso_xy(item["x"], item["y"], iso_meta)
        iso_b = _iso_xy(item["ax"], item["ay"], iso_meta)
        top_a = _top_xy(item["x"], item["y"], top_meta)
        top_b = _top_xy(item["ax"], item["ay"], top_meta)
        street_labels.append(
            {
                "n": _short_street(name),
                "k": item["hw"],
                "p": _street_priority(item["hw"]),
                "i": iso_a,
                "t": top_a,
                "ia": _angle(iso_a, iso_b),
                "ta": _angle(top_a, top_b),
            }
        )

    payload = {
        "iso": {"width": iso_meta["width"], "height": iso_meta["height"]},
        "top": {"width": top_meta["width"], "height": top_meta["height"]},
        "places": places,
        "streets": street_labels,
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(
        f"Wrote {OUT_PATH} places={len(places)} streets={len(street_labels)}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
