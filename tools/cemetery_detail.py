"""Cemetery grounds, walls, paths and grave markers."""

from __future__ import annotations

from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely.prepared import prep

from config import UTM_EPSG
from extrude import extrude_polygon
from park_district import _assemble_outers, _way_poly, tessellate

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

CEMETERY_FILL = ("#6d7764", "#5b6554", "#4c5547")
CEMETERY_PATH = ("#cfc3a8", "#b7ab90", "#9e937a")
CEMETERY_WALL = ("#9a9184", "#80786d", "#6a635a")
GRAVE = ("#d8d2c6", "#bdb6aa", "#9f998e")
GRAVE_DARK = ("#8d877c", "#767168", "#615c55")
TREE_CROWN = ("#3d5a3a", "#314a2f", "#273c26")


def _cemetery_name(tags: dict[str, Any]) -> str:
    name = tags.get("name:uk") or tags.get("name")
    if name:
        return name
    if tags.get("religion") == "jewish":
        return "Єврейське кладовище"
    if tags.get("religion") == "christian":
        return "Християнське кладовище"
    return "Кладовище"


def cemetery_features(data: dict[str, Any]) -> list[tuple[str, Polygon]]:
    found: list[tuple[str, Polygon]] = []
    ways = {
        el["id"]: el
        for el in data.get("elements") or []
        if el.get("type") == "way" and el.get("geometry")
    }
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if tags.get("landuse") != "cemetery" and tags.get("amenity") not in {
            "grave_yard",
            "cemetery",
        }:
            continue
        polys: list[Polygon] = []
        if el.get("type") == "way":
            poly = _way_poly(el.get("geometry") or [])
            if poly is not None:
                polys.append(poly)
        elif el.get("type") == "relation":
            polys.extend(_assemble_outers(el.get("members") or [], ways))
        name = _cemetery_name(tags)
        for poly in polys:
            if poly.area < 80:
                continue
            found.append((name, poly))
    return found


def cemetery_paths(data: dict[str, Any], cemetery: Polygon) -> list[LineString]:
    paths: list[LineString] = []
    clip = cemetery.buffer(2.0)
    for el in data.get("elements") or []:
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("highway") not in {
            "footway",
            "path",
            "service",
        }:
            continue
        geom = el.get("geometry") or []
        if len(geom) < 2:
            continue
        line = LineString([_to_utm.transform(pt["lon"], pt["lat"]) for pt in geom])
        if not line.intersects(clip):
            continue
        clipped = line.intersection(cemetery)
        if clipped.is_empty:
            continue
        if clipped.geom_type == "LineString" and clipped.length > 3:
            paths.append(clipped)
        elif clipped.geom_type == "MultiLineString":
            paths.extend(part for part in clipped.geoms if part.length > 3)
    return paths


def _blocked(cemetery: Polygon, buildings: list[Polygon], paths: list[LineString]):
    parts = [cemetery.buffer(-2.4)]
    if buildings:
        parts.append(unary_union(buildings).buffer(2.2))
    if paths:
        parts.append(unary_union([path.buffer(1.8) for path in paths]))
    inner = cemetery.buffer(-3.0)
    block = unary_union([p for p in parts[1:] if p is not None and not p.is_empty])
    area = inner if not inner.is_empty else cemetery
    if block is not None and not block.is_empty:
        area = area.difference(block)
    return area


def grave_points(
    cemetery: Polygon,
    buildings: list[Polygon],
    paths: list[LineString],
) -> list[tuple[float, float, bool]]:
    area = _blocked(cemetery, buildings, paths)
    if area.is_empty:
        return []
    ready = prep(area)
    minx, miny, maxx, maxy = cemetery.bounds
    points: list[tuple[float, float, bool]] = []
    step_x, step_y = 3.6, 4.4
    row = 0
    y = miny + 4.0
    while y < maxy - 3.5:
        x = minx + 4.0 + (1.6 if row % 2 else 0.0)
        col = 0
        while x < maxx - 3.5:
            if ready.contains(Point(x, y)):
                points.append((x, y, (row + col) % 7 == 0))
            x += step_x
            col += 1
        y += step_y
        row += 1
    return points


def cemetery_tree_points(
    cemetery: Polygon,
    buildings: list[Polygon],
    paths: list[LineString],
) -> list[tuple[float, float]]:
    area = cemetery.buffer(-4.0)
    if area.is_empty:
        area = cemetery
    blocked = unary_union(buildings).buffer(3.0) if buildings else None
    path_block = unary_union([path.buffer(2.2) for path in paths]) if paths else None
    points: list[tuple[float, float]] = []
    minx, miny, maxx, maxy = cemetery.bounds
    x = minx + 8.0
    row = 0
    while x < maxx - 6.0:
        y = miny + 8.0
        while y < maxy - 6.0:
            jx = x + (1.4 if row % 2 else -1.1)
            jy = y + (1.2 if row % 2 else -0.8)
            pt = Point(jx, jy)
            if (
                area.contains(pt)
                and (blocked is None or not blocked.contains(pt))
                and (path_block is None or not path_block.contains(pt))
            ):
                points.append((jx, jy))
            y += 16.0
        x += 18.0
        row += 1
    return points


def draw_grave(x: float, y: float, base_z: float, ox: float, oy: float, cross: bool):
    faces = []
    stone = Polygon(
        [
            (x - 0.38, y - 0.22),
            (x + 0.38, y - 0.22),
            (x + 0.38, y + 0.22),
            (x - 0.38, y + 0.22),
        ]
    )
    faces.extend(extrude_polygon(stone, 0.85 if cross else 0.62, ox, oy, GRAVE, base_z))
    if cross:
        upright = Polygon(
            [
                (x - 0.08, y - 0.08),
                (x + 0.08, y - 0.08),
                (x + 0.08, y + 0.08),
                (x - 0.08, y + 0.08),
            ]
        )
        arm = Polygon(
            [
                (x - 0.28, y - 0.07),
                (x + 0.28, y - 0.07),
                (x + 0.28, y + 0.07),
                (x - 0.28, y + 0.07),
            ]
        )
        faces.extend(extrude_polygon(upright, 0.7, ox, oy, GRAVE_DARK, base_z + 0.85))
        faces.extend(extrude_polygon(arm, 0.12, ox, oy, GRAVE_DARK, base_z + 1.28))
    return faces


def draw_cemetery_wall(cemetery: Polygon, base_z: float, ox: float, oy: float):
    faces = []
    ring = cemetery.buffer(0.55, join_style=2).difference(cemetery.buffer(-0.35, join_style=2))
    for piece in tessellate(ring, 3.2):
        if piece.area < 0.4:
            continue
        faces.extend(extrude_polygon(piece, 1.15, ox, oy, CEMETERY_WALL, base_z))
    return faces


def draw_cemetery_tree(x: float, y: float, base_z: float, ox: float, oy: float):
    from season import is_winter

    if is_winter():
        from park_district import draw_tree

        return draw_tree(x, y, base_z, ox, oy)
    trunk = Point(x, y).buffer(0.28, resolution=6)
    crown = Point(x, y).buffer(2.1, resolution=8)
    faces = extrude_polygon(trunk, 2.2, ox, oy, ("#5a4634", "#4a392a", "#3c2e22"), base_z)
    faces.extend(extrude_polygon(crown, 2.6, ox, oy, TREE_CROWN, base_z + 1.8))
    return faces


def draw_cemetery(
    data: dict[str, Any],
    cemetery: Polygon,
    buildings: list[Polygon],
    ox: float,
    oy: float,
    ground_z,
) -> list[tuple[float, str, tuple]]:
    faces: list[tuple[float, str, tuple]] = []
    paths = cemetery_paths(data, cemetery)
    local_buildings = [poly for poly in buildings if cemetery.buffer(6).contains(poly.centroid)]
    for tile in tessellate(cemetery, 5.0):
        z = ground_z(tile.centroid.x, tile.centroid.y)
        faces.extend(extrude_polygon(tile, 0.16, ox, oy, CEMETERY_FILL, z))
    for path in paths:
        buf = path.buffer(1.15, cap_style=2, join_style=2)
        if buf.is_empty:
            continue
        for tile in tessellate(buf.intersection(cemetery), 4.0):
            z = ground_z(tile.centroid.x, tile.centroid.y)
            faces.extend(extrude_polygon(tile, 0.07, ox, oy, CEMETERY_PATH, z + 0.16))
    z0 = ground_z(cemetery.centroid.x, cemetery.centroid.y)
    faces.extend(draw_cemetery_wall(cemetery, z0, ox, oy))
    for x, y, cross in grave_points(cemetery, local_buildings, paths):
        faces.extend(draw_grave(x, y, ground_z(x, y) + 0.16, ox, oy, cross))
    for x, y in cemetery_tree_points(cemetery, local_buildings, paths):
        faces.extend(draw_cemetery_tree(x, y, ground_z(x, y), ox, oy))
    return faces


def draw_cemetery_plan(img, data, cemetery, buildings, clip, tx, draw_geom) -> None:
    paths = cemetery_paths(data, cemetery)
    local_buildings = [poly for poly in buildings if cemetery.buffer(6).contains(poly.centroid)]
    draw_geom(img, cemetery.intersection(clip), CEMETERY_FILL[0], tx)
    for path in paths:
        buf = path.buffer(1.15, cap_style=2, join_style=2)
        draw_geom(img, buf.intersection(cemetery).intersection(clip), CEMETERY_PATH[0], tx)
    wall = cemetery.buffer(0.55, join_style=2).difference(cemetery.buffer(-0.35, join_style=2))
    draw_geom(img, wall.intersection(clip), CEMETERY_WALL[0], tx)
    for x, y, cross in grave_points(cemetery, local_buildings, paths):
        draw_geom(img, Point(x, y).buffer(0.55, resolution=6).intersection(clip), GRAVE[0], tx)
        if cross:
            draw_geom(img, Point(x, y).buffer(0.28, resolution=6).intersection(clip), GRAVE_DARK[0], tx)
    for x, y in cemetery_tree_points(cemetery, local_buildings, paths):
        draw_geom(img, Point(x, y).buffer(2.0, resolution=8).intersection(clip), TREE_CROWN[0], tx)
