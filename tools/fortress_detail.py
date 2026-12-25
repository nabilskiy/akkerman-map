"""Cartoon isometric detail for the fortress and the streets around it."""

from __future__ import annotations

import math
from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from config import (
    FORT_EAST,
    FORT_NORTH,
    FORT_SOUTH,
    FORT_WEST,
    UTM_EPSG,
)
from extrude import extrude_polygon
from fortress_geom import FORTRESS_PALETTE, FortressPart
from park_district import draw_building, iter_polys

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

PATH_FILL = ("#d8c7a2", "#c4b08c", "#b09a78")
MERLON = ("#c4b8aa", "#a39688", "#877c70")
TOWER_CAP = ("#8d8378", "#746c62", "#5f5850")
CITADEL_ROOF = ("#6f675e", "#5b554d", "#4a453f")


def fortress_streets_frame_utm() -> Polygon:
    x0, y0 = _to_utm.transform(FORT_WEST, FORT_SOUTH)
    x1, y1 = _to_utm.transform(FORT_EAST, FORT_NORTH)
    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def in_fortress_streets(poly: Polygon, frame: Polygon | None = None) -> bool:
    frame = frame or fortress_streets_frame_utm()
    return frame.contains(poly.centroid)


def fortress_mass(parts: list[FortressPart]):
    geoms = [p.geometry for p in parts if p.kind in ("wall", "tower", "citadel", "minaret")]
    return unary_union(geoms) if geoms else None


def fortress_moat(parts: list[FortressPart]):
    geoms = [p.geometry for p in parts if p.kind == "moat"]
    return unary_union(geoms) if geoms else None


def fortress_courtyards(parts: list[FortressPart]):
    geoms = [p.geometry for p in parts if p.kind.startswith("courtyard")]
    return unary_union(geoms) if geoms else None


def overlaps_fortress(poly: Polygon, mass, thresh: float = 0.25) -> bool:
    if mass is None or poly.is_empty:
        return False
    return poly.intersection(mass).area > thresh * poly.area


def fortress_paths(data: dict[str, Any], courts, frame: Polygon) -> list[LineString]:
    paths: list[LineString] = []
    clip = courts.buffer(10) if courts is not None else frame
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("highway") not in (
            "footway",
            "path",
            "steps",
            "pedestrian",
        ):
            continue
        geom = el.get("geometry") or []
        coords = [_to_utm.transform(pt["lon"], pt["lat"]) for pt in geom]
        if len(coords) < 2:
            continue
        line = LineString(coords)
        if not line.intersects(clip):
            continue
        clipped = line.intersection(clip)
        if clipped.is_empty:
            continue
        if clipped.geom_type == "LineString" and clipped.length > 2:
            paths.append(clipped)
        elif clipped.geom_type == "MultiLineString":
            paths.extend(part for part in clipped.geoms if part.length > 2)
    return paths


def fortress_tree_points(
    data: dict[str, Any],
    parts: list[FortressPart],
    buildings: list[Polygon],
    paths: list[LineString],
    frame: Polygon,
) -> list[tuple[float, float]]:
    blocked = unary_union(buildings) if buildings else None
    path_block = unary_union([p.buffer(1.6) for p in paths]) if paths else None
    mass = fortress_mass(parts)
    moat = fortress_moat(parts)
    courts = {p.kind: p.geometry for p in parts if p.kind.startswith("courtyard")}
    points: list[tuple[float, float]] = []

    def free(x: float, y: float, gap: float) -> bool:
        pt = Point(x, y)
        if not frame.contains(pt):
            return False
        if mass is not None and mass.buffer(1.8).contains(pt):
            return False
        if moat is not None and moat.buffer(1.2).contains(pt):
            return False
        if blocked is not None and blocked.buffer(2.2).contains(pt):
            return False
        if path_block is not None and path_block.contains(pt):
            return False
        return all(math.hypot(x - px, y - py) > gap for px, py in points)

    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("natural") != "tree":
            continue
        candidates: list[tuple[float, float]] = []
        if el.get("type") == "node" and "lat" in el:
            candidates.append(_to_utm.transform(el["lon"], el["lat"]))
        elif el.get("geometry"):
            for pt in el["geometry"]:
                candidates.append(_to_utm.transform(pt["lon"], pt["lat"]))
        for x, y in candidates:
            if free(x, y, 4.2):
                points.append((x, y))

    fills = (
        ("courtyard_civil", 17.0, 13.5),
        ("courtyard_military", 22.0, 18.0),
    )
    for kind, step, gap in fills:
        court = courts.get(kind)
        if court is None:
            continue
        minx, miny, maxx, maxy = court.bounds
        x = minx + 5
        row = 0
        while x < maxx - 4:
            y = miny + 5
            col = 0
            while y < maxy - 4:
                jx = x + (1.4 if (row + col) % 2 else -1.2)
                jy = y + (1.1 if col % 2 else -1.3)
                if court.contains(Point(jx, jy)) and free(jx, jy, gap):
                    points.append((jx, jy))
                y += step
                col += 1
            x += step
            row += 1
    return points


def _merlon(cx: float, cy: float, ux: float, uy: float, nx: float, ny: float) -> Polygon:
    hw, hd = 1.15, 0.7
    return Polygon(
        [
            (cx - ux * hw - nx * hd, cy - uy * hw - ny * hd),
            (cx + ux * hw - nx * hd, cy + uy * hw - ny * hd),
            (cx + ux * hw + nx * hd, cy + uy * hw + ny * hd),
            (cx - ux * hw + nx * hd, cy - uy * hw + ny * hd),
        ]
    )


def draw_battlements(
    poly: Polygon,
    height: float,
    ox: float,
    oy: float,
    ground_z,
) -> list[tuple[float, str, tuple]]:
    faces: list[tuple[float, str, tuple]] = []
    # Outer parapet only: courtyard rings made a second row of tiny teeth.
    line = LineString(poly.exterior.coords)
    if line.length < 8:
        return faces
    dist = 1.6
    while dist < line.length - 1.2:
        pt = line.interpolate(dist)
        nxt = line.interpolate(min(line.length, dist + 0.8))
        dx, dy = nxt.x - pt.x, nxt.y - pt.y
        length = math.hypot(dx, dy) or 1.0
        ux, uy = dx / length, dy / length
        nx, ny = -uy, ux
        merlon = _merlon(pt.x, pt.y, ux, uy, nx, ny)
        if merlon.intersection(poly).area > merlon.area * 0.28:
            base_z = ground_z(pt.x, pt.y)
            faces.extend(
                extrude_polygon(merlon, 1.8, ox, oy, MERLON, base_z + height)
            )
        dist += 4.0
    return faces


def draw_tower(
    part: FortressPart,
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    colors = FORTRESS_PALETTE["tower"]
    faces = extrude_polygon(part.geometry, part.height, ox, oy, colors, base_z)
    cap = part.geometry.buffer(0.45, join_style=2)
    for piece in iter_polys(cap):
        faces.extend(
            extrude_polygon(piece, 1.15, ox, oy, TOWER_CAP, base_z + part.height)
        )
    ring = LineString(part.geometry.exterior.coords)
    if ring.length >= 10:
        step = 3.4 if part.shape == "round" else 3.8
        dist = 0.8
        while dist < ring.length - 0.6:
            pt = ring.interpolate(dist)
            nxt = ring.interpolate(min(ring.length, dist + 0.7))
            dx, dy = nxt.x - pt.x, nxt.y - pt.y
            length = math.hypot(dx, dy) or 1.0
            ux, uy = dx / length, dy / length
            nx, ny = -uy, ux
            merlon = _merlon(pt.x, pt.y, ux, uy, nx, ny)
            faces.extend(
                extrude_polygon(merlon, 1.7, ox, oy, MERLON, base_z + part.height + 0.9)
            )
            dist += step
    name = (part.name or "").lower()
    if "дівоч" in name or "овід" in name:
        roof = part.geometry.buffer(-0.4)
        if roof.is_empty:
            roof = part.geometry
        for piece in iter_polys(roof):
            faces.extend(
                extrude_polygon(
                    piece,
                    2.4,
                    ox,
                    oy,
                    ("#8a4a38", "#733c2e", "#5e3126"),
                    base_z + part.height + 1.0,
                )
            )
    return faces


def draw_minaret(
    part: FortressPart,
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    colors = FORTRESS_PALETTE["minaret"]
    shaft = part.geometry.centroid.buffer(2.15, resolution=12)
    faces = extrude_polygon(shaft, part.height, ox, oy, colors, base_z)
    balcony = part.geometry.centroid.buffer(2.7, resolution=12)
    faces.extend(
        extrude_polygon(balcony, 0.45, ox, oy, TOWER_CAP, base_z + part.height * 0.72)
    )
    cap = part.geometry.centroid.buffer(1.5, resolution=10)
    faces.extend(
        extrude_polygon(cap, 2.2, ox, oy, ("#8a4a38", "#733c2e", "#5e3126"), base_z + part.height)
    )
    return faces


def draw_moat(
    part: FortressPart,
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    floor_z = base_z - 1.15
    faces: list[tuple[float, str, tuple]] = []
    scarp = part.geometry.buffer(1.05, join_style=2).difference(part.geometry.buffer(-0.15))
    for piece in iter_polys(scarp):
        if piece.area < 1.2:
            continue
        faces.extend(
            extrude_polygon(piece, 1.25, ox, oy, FORTRESS_PALETTE["moat_scarp"], floor_z)
        )
    return faces


def draw_citadel(
    part: FortressPart,
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    colors = FORTRESS_PALETTE["citadel"]
    faces = extrude_polygon(part.geometry, part.height, ox, oy, colors, base_z)
    faces.extend(
        extrude_polygon(part.geometry, 0.7, ox, oy, CITADEL_ROOF, base_z + part.height)
    )
    return faces


def draw_courtyard_building(
    poly: Polygon,
    tags: dict[str, str],
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    local = dict(tags)
    if "building:levels" not in local and "height" not in local:
        local["building:levels"] = "1"
    return draw_building(poly, local, base_z, ox, oy)
