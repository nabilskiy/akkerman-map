#!/usr/bin/env python3
"""Build a clean fortress GeoJSON from OSM wall, tower and ditch geometry.

OSM supplies the georeferenced curtain lines, tower footprints and the
landward ditch. Courtyards are derived from the wall ring and checked
against the aerial photos in docs/.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import linemerge, polygonize, unary_union
from shapely.validation import make_valid

from config import (
    FORTRESS_BUILDING_HEIGHT_M,
    TOWER_HEIGHT_M,
    UTM_EPSG,
    WALL_HEIGHT_M,
)
from fortress_geom import (
    _is_fortress_relation,
    _member_geometry,
    _relation_kind,
)
from liman_geom import liman_polygon

ROOT = Path(__file__).resolve().parents[1]
OSM_PATH = ROOT / "output" / "osm.json"
OUT_PATH = ROOT / "data" / "fortress.geojson"

DITCH_RELATION_ID = 5417230
TREASURY_NODE_ID = 7921023045
MINARET_WAY_ID = 161678000
CITADEL_RELATION_ID = 7547747

_to_wgs = Transformer.from_crs(f"EPSG:{UTM_EPSG}", "EPSG:4326", always_xy=True)
_to_utm = Transformer.from_crs("EPSG:4326", f"EPSG:{UTM_EPSG}", always_xy=True)


def _poly_wgs(poly: Polygon) -> dict:
    def ring(coords):
        return [list(_to_wgs.transform(x, y)) for x, y in coords]

    return {
        "type": "Polygon",
        "coordinates": [ring(poly.exterior.coords)]
        + [ring(r.coords) for r in poly.interiors],
    }


def _feature(
    poly: Polygon,
    kind: str,
    name: str = "",
    height: float | None = None,
    shape: str = "",
) -> dict | None:
    poly = make_valid(poly)
    if poly.is_empty:
        return None
    if poly.geom_type == "MultiPolygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    min_area = 6 if kind in {"tower", "minaret"} else 8
    if poly.geom_type != "Polygon" or poly.area < min_area:
        return None
    props = {"kind": kind, "source": "osm+aerial"}
    if name:
        props["name"] = name
    if height is not None:
        props["height"] = round(float(height), 1)
    if shape:
        props["shape"] = shape
    return {"type": "Feature", "properties": props, "geometry": _poly_wgs(poly)}


def _relation_polys(rel: dict, width: float) -> list[Polygon]:
    polys: list[Polygon] = []
    for mem in rel.get("members") or []:
        if mem.get("type") != "way":
            continue
        geom = _member_geometry(mem)
        if geom is None:
            continue
        if isinstance(geom, LineString):
            if geom.length < 0.8:
                continue
            buf = geom.buffer(width / 2, cap_style=2, join_style=2)
            if buf.geom_type == "Polygon":
                polys.append(buf)
            elif buf.geom_type == "MultiPolygon":
                polys.extend(buf.geoms)
        elif isinstance(geom, Polygon):
            polys.append(geom)
    return polys


def _relation_lines(rel: dict) -> list[LineString]:
    lines: list[LineString] = []
    for mem in rel.get("members") or []:
        if mem.get("type") != "way":
            continue
        geom = _member_geometry(mem)
        if isinstance(geom, LineString) and geom.length >= 0.8:
            lines.append(geom)
        elif isinstance(geom, Polygon):
            lines.append(LineString(geom.exterior.coords))
    return lines


def _parse_height(tags: dict, default: float) -> float:
    raw = tags.get("height")
    if raw:
        try:
            return float(str(raw).replace(",", ".").split()[0])
        except ValueError:
            pass
    return default


def _compact(poly: Polygon) -> bool:
    minx, miny, maxx, maxy = poly.bounds
    width, height = maxx - minx, maxy - miny
    if width < 1 or height < 1:
        return False
    ratio = min(width, height) / max(width, height)
    return ratio >= 0.55 and poly.area <= 420


def _circularity(poly: Polygon) -> float:
    if poly.length <= 0:
        return 0.0
    return 4.0 * math.pi * poly.area / (poly.length * poly.length)


def _shape_name(poly: Polygon) -> str:
    if _circularity(poly) >= 0.82:
        return "round"
    minx, miny, maxx, maxy = poly.bounds
    if min(maxx - minx, maxy - miny) / max(maxx - minx, maxy - miny) >= 0.72:
        return "square"
    return "block"


def _tower_footprint(rel: dict) -> Polygon | None:
    lines = _relation_lines(rel)
    merged = None
    if lines:
        rings = list(polygonize(unary_union(lines)))
        if rings:
            merged = unary_union(rings)
            if merged.geom_type == "MultiPolygon":
                merged = max(merged.geoms, key=lambda g: g.area)
            if merged.area < 40:
                merged = merged.buffer(2.4, join_style=2)
            else:
                merged = merged.buffer(0.7, join_style=2)
    if merged is None or merged.is_empty:
        polys = _relation_polys(rel, 6.4)
        if not polys:
            return None
        merged = unary_union(polys)
    if merged.geom_type == "MultiPolygon":
        merged = max(merged.geoms, key=lambda g: g.area)
    if merged.geom_type != "Polygon" or merged.area < 12:
        return None
    if _circularity(merged) >= 0.82:
        radius = max(6.2, math.sqrt(merged.area / math.pi) + 0.6)
        return merged.centroid.buffer(radius, resolution=14)
    return merged.buffer(0.25, join_style=2)


def _is_tower_relation(tags: dict, foot: Polygon | None) -> bool:
    name = (tags.get("name") or tags.get("name:uk") or "").lower()
    if tags.get("man_made") == "tower" or tags.get("tower:type") == "defensive":
        return True
    if tags.get("historic") == "city_gate" or "ворота" in name:
        return True
    if "вежа" in name or "башт" in name or "tower" in name:
        return True
    if foot is None:
        return False
    if tags.get("building") in {"castle", "yes"} and _compact(foot):
        return True
    return False


def _ditch_polygon(data: dict) -> Polygon | None:
    relation = next(
        (
            el
            for el in data.get("elements", [])
            if el.get("type") == "relation" and el.get("id") == DITCH_RELATION_ID
        ),
        None,
    )
    if relation is None:
        return None
    lines: list[LineString] = []
    for mem in relation.get("members") or []:
        geom = mem.get("geometry") or []
        if len(geom) < 2:
            continue
        coords = [_to_utm.transform(p["lon"], p["lat"]) for p in geom]
        lines.append(LineString(coords))
    if not lines:
        return None
    merged = linemerge(lines)
    polys = list(polygonize(unary_union(lines) if merged.is_empty else merged))
    if not polys:
        polys = list(polygonize(unary_union(lines)))
    if not polys:
        return None
    ditch = unary_union(polys)
    if ditch.geom_type == "MultiPolygon":
        ditch = max(ditch.geoms, key=lambda g: g.area)
    if ditch.geom_type != "Polygon":
        return None
    return ditch


def _fill_curtain_holes(wall_mass):
    """Keep only courtyard-scale holes; ditch and wall-walk gaps must stay solid."""
    geoms = list(wall_mass.geoms) if wall_mass.geom_type == "MultiPolygon" else [wall_mass]
    filled = []
    for geom in geoms:
        if geom.geom_type != "Polygon" or geom.is_empty:
            continue
        keep = [ring for ring in geom.interiors if Polygon(ring).area >= 4000]
        filled.append(Polygon(geom.exterior, keep))
    if not filled:
        return wall_mass
    return unary_union(filled)


def _fallback_moat(shell: Polygon, liman) -> Polygon | None:
    outer = shell.buffer(16.5, join_style=2)
    inner = shell.buffer(2.4, join_style=2)
    moat = outer.difference(inner)
    if liman is not None:
        moat = moat.difference(liman.buffer(10.0))
    if moat.is_empty:
        return None
    if moat.geom_type == "MultiPolygon":
        moat = max(moat.geoms, key=lambda g: g.area)
    return moat if moat.geom_type == "Polygon" else None


def build(data: dict) -> dict:
    walls: list[Polygon] = []
    towers: list[tuple[str, Polygon, float, str]] = []
    citadel_bits: list[Polygon] = []
    tower_ids: set[int] = set()

    for el in data.get("elements", []):
        if el.get("type") != "relation":
            continue
        tags = el.get("tags") or {}
        if tags.get("type") == "site":
            continue
        if tags.get("barrier") == "ditch":
            continue
        if not _is_fortress_relation(tags) and tags.get("building") != "castle":
            continue
        kind = _relation_kind(tags)
        name = tags.get("name") or ""
        foot = _tower_footprint(el)
        if kind == "citadel" or "цитадель" in name.lower() or el.get("id") == CITADEL_RELATION_ID:
            citadel_bits.extend(_relation_polys(el, 5.0))
            continue
        if _is_tower_relation(tags, foot):
            if foot is None:
                continue
            height = _parse_height(tags, TOWER_HEIGHT_M)
            if "середн" in name.lower():
                height = _parse_height(tags, 8.0)
            towers.append((name, foot, height, _shape_name(foot)))
            tower_ids.add(el["id"])
            continue
        if tags.get("building") == "castle":
            citadel_bits.extend(_relation_polys(el, 5.0))
            continue
        walls.extend(_relation_polys(el, 6.0))

    if not walls:
        raise SystemExit("No OSM wall segments for fortress GeoJSON")

    # Tower footprints close gaps in the curtain so the yards stay separate.
    connectors = [foot for _name, foot, _height, _shape in towers]
    wall_mass = unary_union(walls + connectors).buffer(1.2, join_style=2).buffer(-0.6, join_style=2)
    wall_mass = make_valid(wall_mass)
    wall_mass = _fill_curtain_holes(wall_mass)

    closed = wall_mass.buffer(7.0, join_style=2)
    if closed.geom_type == "MultiPolygon":
        closed = max(closed.geoms, key=lambda g: g.area)
    shell = Polygon(closed.exterior)
    interior = shell.buffer(-5.0).difference(wall_mass.buffer(0.6))
    interior = make_valid(interior)

    divider = None
    for el in data.get("elements", []):
        if el.get("type") == "relation" and el.get("id") == 7547737:
            bits = _relation_polys(el, 5.0)
            if bits:
                divider = unary_union(bits)
            break

    features: list[dict] = []
    wall_geoms = wall_mass.geoms if wall_mass.geom_type == "MultiPolygon" else [wall_mass]
    for g in wall_geoms:
        feat = _feature(g, "wall", height=WALL_HEIGHT_M)
        if feat:
            features.append(feat)

    if citadel_bits:
        cit = unary_union(citadel_bits)
        if cit.geom_type == "MultiPolygon":
            cit = max(cit.geoms, key=lambda g: g.area)
        feat = _feature(cit, "citadel", "Цитадель", FORTRESS_BUILDING_HEIGHT_M)
        if feat:
            features.append(feat)

    # Northwest citadel tower is mapped as a node; the 1888 collapse left a round base.
    for el in data.get("elements", []):
        if el.get("type") == "node" and el.get("id") == TREASURY_NODE_ID:
            x, y = _to_utm.transform(el["lon"], el["lat"])
            foot = Point(x, y).buffer(8.1, resolution=14)
            towers.append(("Башта Скарбниця", foot, 12.0, "round"))
            break

    seen_centroids: list[Point] = []
    for name, foot, height, shape in towers:
        if any(foot.centroid.distance(prev) < 7.0 for prev in seen_centroids):
            continue
        seen_centroids.append(foot.centroid)
        feat = _feature(foot, "tower", name, height, shape)
        if feat:
            features.append(feat)

    for el in data.get("elements", []):
        if el.get("type") == "way" and el.get("id") == MINARET_WAY_ID:
            geom = el.get("geometry") or []
            if len(geom) >= 4:
                coords = [_to_utm.transform(p["lon"], p["lat"]) for p in geom]
                poly = Polygon(coords)
                if poly.is_valid and poly.area >= 6:
                    feat = _feature(poly.buffer(0.4), "minaret", "Мінарет", 16.0, "round")
                    if feat:
                        features.append(feat)
            break

    if not interior.is_empty:
        citadel_poly = unary_union(citadel_bits) if citadel_bits else None
        citadel_court = None
        if citadel_poly is not None:
            citadel_court = interior.intersection(citadel_poly.buffer(8.0))
            if citadel_court.geom_type == "MultiPolygon":
                citadel_court = max(citadel_court.geoms, key=lambda g: g.area)
        rest = interior
        if citadel_court is not None and not citadel_court.is_empty:
            rest = interior.difference(citadel_poly.buffer(2.0))
        civil = None
        military = None
        if divider is not None and not rest.is_empty:
            cut_y = divider.centroid.y
            minx, miny, maxx, maxy = rest.bounds
            from shapely.geometry import box as _box

            south = rest.intersection(_box(minx - 5, miny - 5, maxx + 5, cut_y))
            north = rest.intersection(_box(minx - 5, cut_y, maxx + 5, maxy + 5))
            if south.geom_type == "MultiPolygon":
                south = max(south.geoms, key=lambda g: g.area)
            if north.geom_type == "MultiPolygon":
                north = max(north.geoms, key=lambda g: g.area)
            if south.geom_type == "Polygon" and south.area > 400:
                civil = south
            if north.geom_type == "Polygon" and north.area > 400:
                military = north
        elif not rest.is_empty:
            civil = rest if rest.geom_type == "Polygon" else max(rest.geoms, key=lambda g: g.area)
        labeled = []
        if citadel_court is not None and getattr(citadel_court, "area", 0) > 200:
            labeled.append(("courtyard_citadel", citadel_court))
        if military is not None:
            labeled.append(("courtyard_military", military))
        if civil is not None:
            labeled.append(("courtyard_civil", civil))
        for kind, geom in labeled:
            feat = _feature(geom, kind)
            if feat:
                features.append(feat)

    liman = liman_polygon(data)
    ditch = _ditch_polygon(data)
    if ditch is None:
        ditch = _fallback_moat(shell, liman)
    elif liman is not None:
        ditch = ditch.difference(liman.buffer(6.0))
        if ditch.geom_type == "MultiPolygon":
            ditch = max(ditch.geoms, key=lambda g: g.area)
    if ditch is not None and not ditch.is_empty:
        # The OSM ditch polygon already follows the outer scarp. Walls paint over
        # any overlap, so the full landward ditch stays visible.
        ditch_geoms = ditch.geoms if ditch.geom_type == "MultiPolygon" else [ditch]
        for g in ditch_geoms:
            feat = _feature(g, "moat", "Рів", 0.4)
            if feat:
                features.append(feat)

    return {
        "type": "FeatureCollection",
        "properties": {
            "source": "OSM walls, towers and ditch, checked against aerial photos",
            "tower_relations": sorted(tower_ids),
        },
        "features": features,
    }


def main() -> int:
    if not OSM_PATH.exists():
        print("Missing output/osm.json", file=sys.stderr)
        return 1
    data = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    fc = build(data)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")
    kinds = {}
    towers = []
    for f in fc["features"]:
        k = f["properties"]["kind"]
        kinds[k] = kinds.get(k, 0) + 1
        if k == "tower":
            towers.append(f["properties"].get("name") or "unnamed")
    print(f"Wrote {OUT_PATH} {kinds}")
    print("towers:", ", ".join(towers))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
