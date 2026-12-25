"""Assemble the Dniester liman polygon from OSM relation members."""

from __future__ import annotations

from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Polygon
from shapely.ops import linemerge, polygonize, unary_union
from shapely.validation import make_valid

from config import UTM_EPSG

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

LIMAN_RELATION_ID = 7252087
SHORE_WIDTH_M = 10.0


def _member_lines(relation: dict[str, Any], role: str) -> list[LineString]:
    lines: list[LineString] = []
    for member in relation.get("members") or []:
        if member.get("role") != role:
            continue
        geom = member.get("geometry") or []
        coords = [_to_utm.transform(pt["lon"], pt["lat"]) for pt in geom]
        if len(coords) >= 2:
            lines.append(LineString(coords))
    return lines


def _polygonize_lines(lines: list[LineString]):
    if not lines:
        return None
    merged = linemerge(lines)
    polys = list(polygonize(unary_union(lines) if merged.is_empty else merged))
    if not polys:
        polys = list(polygonize(unary_union(lines)))
    if not polys:
        return None
    geom = unary_union(polys)
    if not geom.is_valid:
        geom = make_valid(geom)
    return geom if not geom.is_empty else None


def liman_polygon(data: dict[str, Any]):
    relation = None
    for el in data.get("elements") or []:
        if el.get("type") != "relation":
            continue
        tags = el.get("tags") or {}
        if el.get("id") == LIMAN_RELATION_ID or (
            tags.get("natural") == "water" and "лиман" in (tags.get("name") or "").lower()
        ):
            relation = el
            break
    if relation is None:
        return None

    water = _polygonize_lines(_member_lines(relation, "outer"))
    if water is None:
        return None
    holes = _polygonize_lines(_member_lines(relation, "inner"))
    if holes is not None:
        water = water.difference(holes)
    if not water.is_valid:
        water = make_valid(water)
    return None if water.is_empty else water


def clip_geom(geom, frame):
    if geom is None or geom.is_empty:
        return None
    clipped = geom.intersection(frame)
    if clipped.is_empty:
        return None
    if not clipped.is_valid:
        clipped = make_valid(clipped)
    return None if clipped.is_empty else clipped


def shore_band(water, width_m: float = SHORE_WIDTH_M):
    if water is None or water.is_empty:
        return None
    band = water.buffer(width_m, join_style=2).difference(water)
    if not band.is_valid:
        band = make_valid(band)
    return None if band.is_empty else band


def iter_polygons(geom):
    if geom is None or geom.is_empty:
        return
    if geom.geom_type == "Polygon":
        yield geom
    elif geom.geom_type == "MultiPolygon":
        yield from geom.geoms
    elif geom.geom_type == "GeometryCollection":
        for part in geom.geoms:
            yield from iter_polygons(part)
