"""Build fortress geometry from OSM multipolygon relations (walls as segments)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Polygon, box, shape
from shapely.ops import unary_union
from shapely.validation import make_valid

ROOT = Path(__file__).resolve().parents[1]
FORTRESS_GEOJSON = ROOT / "data" / "fortress.geojson"

from config import (
    COURTYARD_HEIGHT_M,
    FORTRESS_BBOX_EAST,
    FORTRESS_BBOX_NORTH,
    FORTRESS_BBOX_SOUTH,
    FORTRESS_BBOX_WEST,
    FORTRESS_BUILDING_HEIGHT_M,
    LEVEL_HEIGHT_M,
    TOWER_HEIGHT_M,
    UTM_EPSG,
    WALL_GAP_CLOSE_M,
    WALL_HEIGHT_M,
    WALL_WIDTH_DEFAULT_M,
)

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

_fx0, _fy0 = _to_utm.transform(FORTRESS_BBOX_WEST, FORTRESS_BBOX_SOUTH)
_fx1, _fy1 = _to_utm.transform(FORTRESS_BBOX_EAST, FORTRESS_BBOX_NORTH)
FORTRESS_UTM_BOX = box(min(_fx0, _fx1), min(_fy0, _fy1), max(_fx0, _fx1), max(_fy0, _fy1))

FORTRESS_PALETTE = {
    "courtyard": ("#cbb892", "#b09b78", "#967f62"),
    "courtyard_citadel": ("#e4d2a4", "#c9b488", "#ad9870"),
    "courtyard_military": ("#8ea36a", "#748a56", "#617448"),
    "courtyard_civil": ("#c4a882", "#a88c68", "#8f7454"),
    "wall": ("#9a9085", "#7d746a", "#666058"),
    "tower": ("#a89a8c", "#8c8074", "#736860"),
    "citadel": ("#8f8578", "#766d62", "#625a51"),
    "moat": ("#5c4a36", "#4a3b2b", "#3b2f23"),
    "moat_scarp": ("#8d8376", "#746b60", "#5f574e"),
    "minaret": ("#cfc3ae", "#b3a690", "#978a76"),
    "shore": ("#4a8fc7", "#3a7ab0", "#2f6898"),
}


@dataclass
class FortressPart:
    geometry: Polygon
    height: float
    kind: str
    width_m: float | None = None
    name: str = ""
    shape: str = ""


def _parse_height(tags: dict[str, str], default: float) -> float:
    if "height" in tags:
        raw = tags["height"].replace(",", ".")
        m = re.match(r"^([\d.]+)", raw)
        if m:
            return float(m.group(1))
    if "building:levels" in tags:
        try:
            levels = float(str(tags["building:levels"]).split(";")[0])
            return levels * LEVEL_HEIGHT_M
        except ValueError:
            pass
    return default


def _clean_poly(poly: Polygon) -> Polygon | None:
    if poly.is_empty:
        return None
    if not poly.is_valid:
        poly = make_valid(poly)
    if poly.geom_type == "MultiPolygon":
        poly = max(poly.geoms, key=lambda g: g.area)
    if poly.geom_type != "Polygon" or poly.area < 2:
        return None
    minx, miny, maxx, maxy = poly.bounds
    short = min(maxx - minx, maxy - miny)
    long = max(maxx - minx, maxy - miny)
    if short < 0.6 and long > 4:
        return None
    return poly


def in_fortress_zone(poly: Polygon) -> bool:
    return FORTRESS_UTM_BOX.contains(poly.centroid)


def _member_geometry(mem: dict[str, Any]) -> LineString | Polygon | None:
    geom = mem.get("geometry")
    if not geom or len(geom) < 2:
        return None
    pts = [_to_utm.transform(p["lon"], p["lat"]) for p in geom]
    if len(pts) == 2:
        return LineString(pts)
    closed = pts[0] == pts[-1] or (
        abs(pts[0][0] - pts[-1][0]) < 0.01 and abs(pts[0][1] - pts[-1][1]) < 0.01
    )
    if len(pts) >= 4 and closed:
        if pts[0] != pts[-1]:
            pts.append(pts[0])
        return _clean_poly(Polygon(pts))
    if len(pts) >= 2:
        return LineString(pts)
    return None


def _is_fortress_relation(tags: dict[str, str]) -> bool:
    if tags.get("barrier") == "city_wall":
        return True
    if tags.get("historic") in ("citywalls", "castle", "city_gate"):
        return True
    if tags.get("building") in ("castle", "fortress"):
        return True
    if tags.get("man_made") in ("tower", "fortification"):
        return True
    if tags.get("tower:type") == "defensive":
        return True
    if tags.get("area") == "yes" and tags.get("historic") == "citywalls":
        return True
    if tags.get("barrier") == "ditch":
        return True
    name = (tags.get("name") or tags.get("name:uk") or "").lower()
    if "вежа" in name or "башт" in name or "ворота" in name or "цитадель" in name:
        return True
    return False


def _relation_kind(tags: dict[str, str]) -> str:
    name = (tags.get("name") or tags.get("name:uk") or "").lower()
    if tags.get("historic") == "castle" or "цитадель" in name:
        return "citadel"
    if tags.get("man_made") == "tower" or tags.get("tower:type") == "defensive":
        return "tower"
    if tags.get("historic") == "tower" or "вежа" in name:
        return "tower"
    if tags.get("building") == "castle" and ("вежа" in name or "tower" in name):
        return "tower"
    if tags.get("historic") == "city_gate" or "ворота" in name:
        return "tower"
    return "wall"


def _line_to_footprint(
    line: LineString, height: float, width: float, kind: str
) -> FortressPart | None:
    if line.length < 0.8:
        return None
    if kind == "tower":
        width = max(width, 5.5)
    buf = line.buffer(width / 2, cap_style=2, join_style=2)
    if buf.is_empty:
        return None
    poly = (
        _clean_poly(buf)
        if buf.geom_type == "Polygon"
        else _clean_poly(max(buf.geoms, key=lambda g: g.area))
    )
    if not poly or not FORTRESS_UTM_BOX.intersects(poly):
        return None
    return FortressPart(poly, height, kind)


def _poly_to_part(poly: Polygon, height: float, kind: str) -> FortressPart | None:
    poly = _clean_poly(poly)
    if not poly or not FORTRESS_UTM_BOX.intersects(poly):
        return None
    if poly.area > 8000 and kind == "wall":
        return None
    return FortressPart(poly, height, kind)


def parts_from_relation(el: dict[str, Any]) -> list[FortressPart]:
    tags = el.get("tags") or {}
    if tags.get("barrier") == "ditch":
        return []
    if not _is_fortress_relation(tags):
        return []
    height = _parse_height(tags, WALL_HEIGHT_M)
    kind = _relation_kind(tags)
    if kind == "tower":
        height = _parse_height(tags, TOWER_HEIGHT_M)
    elif kind == "citadel":
        height = _parse_height(tags, FORTRESS_BUILDING_HEIGHT_M)

    width = WALL_WIDTH_DEFAULT_M
    wtag = tags.get("width")
    if wtag:
        m = re.match(r"^([\d.]+)", str(wtag).replace(",", "."))
        if m:
            width = float(m.group(1))

    parts: list[FortressPart] = []
    for mem in el.get("members") or []:
        if mem.get("type") != "way":
            continue
        g = _member_geometry(mem)
        if g is None:
            continue
        if isinstance(g, LineString):
            part = _line_to_footprint(g, height, width, kind)
            if part:
                parts.append(part)
        else:
            part = _poly_to_part(g, height, kind)
            if part:
                parts.append(part)
    return parts


def parts_from_citywall_way(el: dict[str, Any]) -> list[FortressPart]:
    tags = el.get("tags") or {}
    if tags.get("historic") != "citywalls" and tags.get("barrier") != "city_wall":
        return []
    geom = el.get("geometry")
    if not geom:
        return []
    pts = [_to_utm.transform(p["lon"], p["lat"]) for p in geom]
    height = _parse_height(tags, WALL_HEIGHT_M)
    width = _parse_width_way(tags)
    if len(pts) == 2:
        part = _line_to_footprint(LineString(pts), height, width, "wall")
        return [part] if part else []
    if len(pts) >= 4 and pts[0] == pts[-1]:
        p = _poly_to_part(Polygon(pts), height, "wall")
        return [p] if p else []
    if len(pts) >= 2:
        part = _line_to_footprint(LineString(pts), height, width, "wall")
        return [part] if part else []
    return []


def _parse_width_way(tags: dict[str, str]) -> float:
    return WALL_WIDTH_DEFAULT_M


def _snap_merge_wall_gaps(wall_parts: list[FortressPart]) -> list[FortressPart]:
    """Close only tiny gaps between wall buffers without filling courtyards."""
    if not wall_parts:
        return []
    height = max(p.height for p in wall_parts)
    merged = unary_union([p.geometry for p in wall_parts])
    gap = min(WALL_GAP_CLOSE_M, 1.0)
    merged = merged.buffer(gap, join_style=2).buffer(-gap * 0.95, join_style=2)
    if merged.is_empty:
        return wall_parts
    out: list[FortressPart] = []
    geoms = merged.geoms if merged.geom_type == "MultiPolygon" else [merged]
    for g in geoms:
        cp = _clean_poly(g)
        if cp and cp.area > 6:
            out.append(FortressPart(cp, height, "wall"))
    return out if out else wall_parts


def _dedupe_overlapping_walls(wall_parts: list[FortressPart]) -> list[FortressPart]:
    kept: list[FortressPart] = []
    for part in sorted(wall_parts, key=lambda p: -p.geometry.area):
        dominated = False
        for other in kept:
            inter = part.geometry.intersection(other.geometry).area
            if inter > 0.88 * part.geometry.area:
                dominated = True
                break
        if not dominated:
            kept.append(part)
    return kept


def _dedupe_towers(parts: list[FortressPart]) -> list[FortressPart]:
    kept: list[FortressPart] = []
    for part in sorted(parts, key=lambda p: -p.geometry.area):
        if any(
            part.geometry.intersection(k.geometry).area > 0.78 * part.geometry.area
            for k in kept
        ):
            continue
        kept.append(part)
    return kept


def _courtyards_from_walls(wall_parts: list[FortressPart]) -> list[FortressPart]:
    if not wall_parts:
        return []
    wall_mass = unary_union([p.geometry for p in wall_parts]).buffer(2.8, join_style=2)
    interior = FORTRESS_UTM_BOX.difference(wall_mass)
    if interior.is_empty:
        return []
    geoms = interior.geoms if interior.geom_type == "MultiPolygon" else [interior]
    courts: list[FortressPart] = []
    for g in sorted(geoms, key=lambda x: -x.area):
        cp = _clean_poly(g)
        if cp and cp.area > 120:
            courts.append(FortressPart(cp, COURTYARD_HEIGHT_M, "courtyard"))
    return courts[:5]


def _finalize_parts(raw: list[FortressPart]) -> list[FortressPart]:
    towers = _dedupe_towers([p for p in raw if p.kind in ("tower", "citadel")])
    walls = _dedupe_overlapping_walls([p for p in raw if p.kind == "wall"])
    courts = _courtyards_from_walls(walls)
    return courts + walls + towers


def _courtyards_from_wall_holes(walls: list[FortressPart]) -> list[FortressPart]:
    """Open courts are holes in the filled plan; label the three main wards."""
    holes: list[Polygon] = []
    for wall in walls:
        geom = wall.geometry
        polys = geom.geoms if geom.geom_type == "MultiPolygon" else [geom]
        for poly in polys:
            if poly.geom_type != "Polygon":
                continue
            for ring in poly.interiors:
                hole = make_valid(Polygon(ring))
                if hole.geom_type == "MultiPolygon":
                    hole = max(hole.geoms, key=lambda g: g.area)
                if hole.geom_type == "Polygon" and 500 < hole.area < 80000:
                    holes.append(hole)
    if len(holes) < 2:
        return []

    citadel = max(holes, key=lambda h: h.centroid.y)
    civil = max(holes, key=lambda h: h.area)
    if civil is citadel:
        civil = max((h for h in holes if h is not citadel), key=lambda h: h.area)
    # Southern lobes belong to the civil court, not a second ward.
    south_cut = (civil.centroid.y + citadel.centroid.y) / 2
    southern = [
        h
        for h in holes
        if h is not citadel and h.centroid.y < south_cut and h.area > 800
    ]
    mid = [
        h
        for h in holes
        if h is not citadel
        and h not in southern
        and h.area > 800
        and h.centroid.y < citadel.centroid.y - 12
    ]
    military = max(mid, key=lambda h: h.area) if mid else None

    named: list[tuple[str, Polygon]] = [("courtyard_citadel", citadel)]
    if southern:
        named.extend(("courtyard_civil", h) for h in southern)
    else:
        named.append(("courtyard_civil", civil))
    if military is not None:
        named.append(("courtyard_military", military))

    out: list[FortressPart] = []
    for kind, hole in named:
        shrunk = hole.buffer(-0.6)
        if shrunk.is_empty or shrunk.geom_type not in ("Polygon", "MultiPolygon"):
            shrunk = hole
        if shrunk.geom_type == "MultiPolygon":
            shrunk = max(shrunk.geoms, key=lambda g: g.area)
        cp = _clean_poly(shrunk)
        if cp:
            out.append(FortressPart(cp, COURTYARD_HEIGHT_M, kind))
    return out


def _parts_from_krasnozhon_geojson(data: dict) -> tuple[list[FortressPart], list[FortressPart]]:
    walls: list[FortressPart] = []
    courts: list[FortressPart] = []
    for feat in data.get("features") or []:
        props = feat.get("properties") or {}
        kind = props.get("kind", "")
        geom = make_valid(shape(feat["geometry"]))
        if geom.is_empty:
            continue
        polys = geom.geoms if geom.geom_type == "MultiPolygon" else [geom]
        for g in polys:
            if g.geom_type != "Polygon":
                continue
            cp = _clean_poly(g)
            if not cp:
                continue
            if kind == "wall":
                walls.append(FortressPart(cp, WALL_HEIGHT_M, "wall"))
            elif kind.startswith("courtyard") and cp.area < 20000:
                courts.append(FortressPart(cp, COURTYARD_HEIGHT_M, kind))
    walls = _dedupe_overlapping_walls(walls)
    from_holes = _courtyards_from_wall_holes(walls)
    if len(from_holes) >= 2:
        courts = from_holes
    else:
        courts = sorted(courts, key=lambda p: -p.geometry.area)[:5]
    return walls, courts


def _finalize_with_krasnozhon(raw: list[FortressPart], gj: dict) -> list[FortressPart]:
    k_walls, k_courts = _parts_from_krasnozhon_geojson(gj)
    towers = _dedupe_towers([p for p in raw if p.kind in ("tower", "citadel")])
    osm_walls = _dedupe_overlapping_walls([p for p in raw if p.kind == "wall"])
    walls = k_walls if k_walls else osm_walls
    if k_walls and osm_walls:
        k_mass = unary_union([p.geometry for p in k_walls]).buffer(2.0)
        for ow in osm_walls:
            if ow.geometry.area < 120:
                continue
            if ow.geometry.difference(k_mass).area > ow.geometry.area * 0.45:
                walls.append(ow)
    courts = k_courts if k_courts else _courtyards_from_walls(walls)
    return courts + walls + towers


def _load_fortress_geojson() -> dict | None:
    if not FORTRESS_GEOJSON.exists():
        return None
    import json

    with open(FORTRESS_GEOJSON, encoding="utf-8") as f:
        return json.load(f)


def _parts_from_fortress_geojson(data: dict) -> list[FortressPart]:
    heights = {
        "wall": WALL_HEIGHT_M,
        "tower": TOWER_HEIGHT_M,
        "citadel": FORTRESS_BUILDING_HEIGHT_M,
        "moat": 0.4,
        "minaret": 16.0,
        "shore": 0.15,
        "courtyard": COURTYARD_HEIGHT_M,
        "courtyard_citadel": COURTYARD_HEIGHT_M,
        "courtyard_military": COURTYARD_HEIGHT_M,
        "courtyard_civil": COURTYARD_HEIGHT_M,
    }
    parts: list[FortressPart] = []
    for feat in data.get("features") or []:
        props = feat.get("properties") or {}
        kind = props.get("kind") or "wall"
        geom = make_valid(shape(feat["geometry"]))
        if geom.is_empty:
            continue
        polys = geom.geoms if geom.geom_type == "MultiPolygon" else [geom]
        for g in polys:
            if g.geom_type != "Polygon":
                continue
            # GeoJSON is WGS84; project to UTM.
            ring = [_to_utm.transform(x, y) for x, y in g.exterior.coords]
            holes = [
                [_to_utm.transform(x, y) for x, y in interior.coords]
                for interior in g.interiors
            ]
            poly = _clean_poly(Polygon(ring, holes))
            if not poly:
                continue
            height = heights.get(kind, WALL_HEIGHT_M)
            raw_h = props.get("height")
            if raw_h is not None:
                try:
                    height = float(raw_h)
                except (TypeError, ValueError):
                    pass
            parts.append(
                FortressPart(
                    poly,
                    height,
                    kind,
                    name=str(props.get("name") or ""),
                    shape=str(props.get("shape") or ""),
                )
            )
    return parts


def build_fortress_parts_raw(data: dict[str, Any]) -> list[FortressPart]:
    parts: list[FortressPart] = []
    seen_relation: set[int] = set()

    for el in data.get("elements", []):
        if el["type"] == "relation":
            if el.get("tags", {}).get("type") == "site":
                for mem in el.get("members") or []:
                    if mem.get("type") != "relation":
                        continue
                    ref = mem.get("ref")
                    child = next(
                        (
                            r
                            for r in data["elements"]
                            if r["type"] == "relation" and r["id"] == ref
                        ),
                        None,
                    )
                    if child and child["id"] not in seen_relation:
                        seen_relation.add(child["id"])
                        parts.extend(parts_from_relation(child))
                continue
            rid = el["id"]
            if rid in seen_relation:
                continue
            if _is_fortress_relation(el.get("tags") or {}):
                seen_relation.add(rid)
                parts.extend(parts_from_relation(el))

    for el in data.get("elements", []):
        if el["type"] == "way":
            parts.extend(parts_from_citywall_way(el))

    return parts


def build_fortress_parts(data: dict[str, Any]) -> list[FortressPart]:
    gj = _load_fortress_geojson()
    if gj:
        parts = _parts_from_fortress_geojson(gj)
        if parts:
            return parts
    raw = build_fortress_parts_raw(data)
    if not raw:
        return []
    return _finalize_parts(raw)


def render_topdown_check(parts: list[FortressPart], path: str) -> None:
    from PIL import Image, ImageDraw
    from pathlib import Path as P

    if not parts:
        return
    minx = miny = float("inf")
    maxx = maxy = float("-inf")
    geoms: list[tuple] = []
    for p in parts:
        g = p.geometry
        geoms.append((g, p.kind))
        bx0, by0, bx1, by1 = g.bounds
        minx, miny = min(minx, bx0), min(miny, by0)
        maxx, maxy = max(maxx, bx1), max(maxy, by1)

    pad = 30
    scale = min(1200 / max(maxx - minx, 1), 1200 / max(maxy - miny, 1))
    w = int((maxx - minx) * scale + pad * 2)
    h = int((maxy - miny) * scale + pad * 2)
    img = Image.new("RGB", (w, h), "#2a3440")
    draw = ImageDraw.Draw(img)
    color_map = {
        "courtyard": "#cbb892",
        "courtyard_citadel": "#e4d2a4",
        "courtyard_military": "#8ea36a",
        "courtyard_civil": "#c4a882",
        "wall": "#c8b8a8",
        "tower": "#e0d0c0",
        "citadel": "#a89888",
        "moat": "#5c4a36",
        "minaret": "#cfc3ae",
        "shore": "#3a7ab0",
    }

    def tx(x: float, y: float) -> tuple[float, float]:
        return (x - minx) * scale + pad, h - ((y - miny) * scale + pad)

    def _layer(kind: str) -> int:
        if kind.startswith("courtyard"):
            return 6
        return {"moat": 0, "shore": 0, "wall": 2, "citadel": 4, "tower": 5, "minaret": 6}.get(kind, 9)

    for g, kind in sorted(geoms, key=lambda t: _layer(t[1])):
        col = color_map.get(kind, "#aaaaaa")
        polys = g.geoms if g.geom_type == "MultiPolygon" else [g]
        for poly in polys:
            if poly.geom_type != "Polygon":
                continue
            draw.polygon([tx(x, y) for x, y in poly.exterior.coords], outline="#3a342c", fill=col)
            for hole in poly.interiors:
                draw.polygon([tx(x, y) for x, y in hole.coords], fill="#2a3440")

    bx0, by0, bx1, by1 = FORTRESS_UTM_BOX.bounds
    p0, p1 = tx(bx0, by0), tx(bx1, by1)
    draw.rectangle(
        [(min(p0[0], p1[0]), min(p0[1], p1[1])), (max(p0[0], p1[0]), max(p0[1], p1[1]))],
        outline="#e8a020",
    )
    P(path).parent.mkdir(parents=True, exist_ok=True)
    img.save(path)