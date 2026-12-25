"""Stylized 1770-1793 Akkerman houses: lime walls and red clay-tile roofs."""

from __future__ import annotations

from PIL import ImageDraw
from shapely.geometry import Point, Polygon

from extrude import extrude_polygon
from park_district import _pitched_roof_faces, _ridge_axis, _window_faces

WALLS = (
    ("#f0e6d2", "#d9ccb4", "#c2b49a"),
    ("#e7d3a8", "#d0ba8c", "#b8a274"),
    ("#d7e2e4", "#bcc9cc", "#a3b1b4"),
    ("#ead9c4", "#d2c0a8", "#b9a78e"),
)
ROOFS = (
    ("#c4452d", "#a53624", "#862c1d"),
    ("#b83c28", "#9a3120", "#7c281a"),
    ("#cc5334", "#ad4328", "#8d3620"),
)
CHIMNEY = ("#8a7564", "#736152", "#5c4d42")
PLAN_RIDGE = "#8d3222"


def _hash(x: float, y: float, salt: int = 0) -> float:
    n = (int(x * 100) * 374761393 + int(y * 100) * 668265263 + salt * 1442695041) & 0xFFFFFFFF
    n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFFFFFF) / 4294967296.0


def house_style(poly: Polygon) -> dict:
    cx, cy = poly.centroid.x, poly.centroid.y
    wall = WALLS[int(_hash(cx, cy, 1) * len(WALLS)) % len(WALLS)]
    roof = ROOFS[int(_hash(cx, cy, 2) * len(ROOFS)) % len(ROOFS)]
    two_story = _hash(cx, cy, 3) < 0.16 or poly.area > 48
    wall_h = 5.5 if two_story else 3.35
    return {
        "wall": wall,
        "roof": roof,
        "wall_h": wall_h,
        "chimney": _hash(cx, cy, 4) < 0.38,
        "plan_wall": wall[0],
        "plan_roof": roof[0],
    }


def draw_ottoman_house(
    poly: Polygon,
    ox: float,
    oy: float,
    base_z: float = 0.18,
) -> list[tuple[float, str, tuple]]:
    if poly is None or poly.is_empty or poly.area < 4:
        return []
    style = house_style(poly)
    wall_h = style["wall_h"]
    faces = extrude_polygon(poly, wall_h, ox, oy, style["wall"], base_z)
    faces.extend(_window_faces(poly, wall_h, base_z, ox, oy, "house"))
    roof_poly = poly.buffer(0.42, join_style=2)
    if roof_poly.geom_type != "Polygon" or roof_poly.is_empty:
        roof_poly = poly
    faces.extend(_pitched_roof_faces(roof_poly, wall_h, base_z, ox, oy, style["roof"]))
    if style["chimney"]:
        ridge, _half_w = _ridge_axis(poly)
        mid = ridge.interpolate(0.5, normalized=True)
        chimney = Point(mid.x, mid.y).buffer(0.38, resolution=6)
        roof_top = base_z + wall_h + 1.55
        faces.extend(extrude_polygon(chimney, 1.15, ox, oy, CHIMNEY, roof_top))
        cap = Point(mid.x, mid.y).buffer(0.48, resolution=6)
        faces.extend(extrude_polygon(cap, 0.18, ox, oy, CHIMNEY, roof_top + 1.15))
    return faces


def draw_ottoman_house_plan(img, poly: Polygon, clip, tx, draw_geom) -> None:
    if poly is None or poly.is_empty:
        return
    style = house_style(poly)
    wall = poly.intersection(clip)
    roof = poly.buffer(0.28, join_style=2).intersection(clip)
    draw_geom(img, wall, style["plan_wall"], tx)
    draw_geom(img, roof, style["plan_roof"], tx)
    ridge, _half_w = _ridge_axis(poly)
    if ridge.is_empty or ridge.length < 1.2:
        return
    x0, y0 = tx(*ridge.coords[0])
    x1, y1 = tx(*ridge.coords[-1])
    ImageDraw.Draw(img).line([(x0, y0), (x1, y1)], fill=PLAN_RIDGE, width=2)
