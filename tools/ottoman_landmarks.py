"""Draw 1770-1793 Akkerman mosques, churches, baths and civic buildings."""

from __future__ import annotations

from shapely.geometry import Point, Polygon

from extrude import extrude_polygon
from park_district import _pitched_roof_faces

MOSQUE_WALL = ("#efe4cc", "#d7c9ad", "#c0b193")
MOSQUE_DOME = ("#d4b15a", "#b89648", "#9a7c3a")
MINARET = ("#cfc3ae", "#b7ab96", "#9c917e")
MINARET_CAP = ("#8a4a38", "#733c2e", "#5e3126")
CHURCH_WALL = ("#e6dcc8", "#cfc3ad", "#b7ab96")
CHURCH_ROOF = ("#8d4a38", "#743c2e", "#5e3126")
HAMMAM_WALL = ("#e4d3b4", "#cdb892", "#b59f7c")
HAMMAM_DOME = ("#c4b08a", "#a89470", "#8d7b5c")
CIVIC_WALL = ("#e8dcc4", "#d0c2a8", "#b8aa90")
CIVIC_ROOF = ("#9a5a3c", "#7e4930", "#653b27")
MARKET_WALL = ("#efe2c4", "#d8c8a4", "#c0b08c")
MARKET_ROOF = ("#b85a38", "#97482c", "#7a3a24")
RUIN_WALL = ("#c4b49a", "#a89880", "#8d7e6a")
PIER = ("#8a7358", "#736049", "#5c4d3b")
WELL = ("#b7aa96", "#9c907e", "#827868")
GLACIS = "#b7a57a"
YARD = "#c4ae86"
PLAN_YARD = "#c2a36e"


def _hall(poly: Polygon, scale: float = 0.72) -> Polygon:
    hall = poly.buffer(-max(poly.area ** 0.5 * (1 - scale) * 0.35, 0.4), join_style=2)
    if hall.is_empty or hall.geom_type != "Polygon":
        return poly
    return hall


def draw_mosque(poly_or_pt, ox: float, oy: float, name: str = "") -> list[tuple[float, str, tuple]]:
    pt = poly_or_pt if isinstance(poly_or_pt, Point) else poly_or_pt.centroid
    hall = pt.buffer(5.8, resolution=8)
    faces = extrude_polygon(hall, 5.4, ox, oy, MOSQUE_WALL, 0.18)
    faces.extend(extrude_polygon(pt.buffer(2.9, resolution=12), 2.6, ox, oy, MOSQUE_DOME, 5.5))
    if "Султан" not in name:
        shaft = Point(pt.x + 4.6, pt.y - 0.4).buffer(1.15, resolution=10)
        faces.extend(extrude_polygon(shaft, 11.2, ox, oy, MINARET, 0.18))
        faces.extend(extrude_polygon(Point(pt.x + 4.6, pt.y - 0.4).buffer(0.7, resolution=8), 1.6, ox, oy, MINARET_CAP, 11.3))
    return faces


def draw_mosque_plan(img, pt: Point, clip, tx, draw_geom, name: str = "") -> None:
    hall = pt.buffer(5.6, resolution=8).intersection(clip)
    draw_geom(img, hall, MOSQUE_WALL[0], tx)
    draw_geom(img, pt.buffer(2.6, resolution=12).intersection(clip), MOSQUE_DOME[0], tx)
    if "Султан" not in name:
        draw_geom(img, Point(pt.x + 4.4, pt.y).buffer(1.25, resolution=8).intersection(clip), MINARET[0], tx)


def draw_church(poly: Polygon, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    faces = extrude_polygon(poly, 6.2, ox, oy, CHURCH_WALL, 0.18)
    roof = poly.buffer(0.35, join_style=2)
    if roof.geom_type != "Polygon" or roof.is_empty:
        roof = poly
    faces.extend(_pitched_roof_faces(roof, 6.2, 0.18, ox, oy, CHURCH_ROOF))
    apse = Point(poly.centroid.x + 5.4, poly.centroid.y).buffer(3.1, resolution=10)
    faces.extend(extrude_polygon(apse, 5.0, ox, oy, CHURCH_WALL, 0.18))
    faces.extend(extrude_polygon(poly.centroid.buffer(1.5, resolution=8), 1.8, ox, oy, CHURCH_ROOF, 7.4))
    return faces


def draw_church_plan(img, poly: Polygon, clip, tx, draw_geom) -> None:
    draw_geom(img, poly.intersection(clip), CHURCH_WALL[0], tx)
    draw_geom(img, poly.buffer(0.25, join_style=2).intersection(clip), CHURCH_ROOF[0], tx)
    apse = Point(poly.centroid.x + 5.2, poly.centroid.y).buffer(3.0, resolution=10)
    draw_geom(img, apse.intersection(clip), CHURCH_WALL[0], tx)


def draw_hammam(poly: Polygon, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    faces = extrude_polygon(poly, 3.4, ox, oy, HAMMAM_WALL, 0.16)
    cx, cy = poly.centroid.x, poly.centroid.y
    for dx, dy, radius in ((-2.2, 0.0, 2.1), (2.0, 0.4, 1.8), (0.2, -1.8, 1.5)):
        faces.extend(extrude_polygon(Point(cx + dx, cy + dy).buffer(radius, resolution=10), 1.5, ox, oy, HAMMAM_DOME, 3.5))
    return faces


def draw_hammam_plan(img, poly: Polygon, clip, tx, draw_geom) -> None:
    draw_geom(img, poly.intersection(clip), HAMMAM_WALL[0], tx)
    cx, cy = poly.centroid.x, poly.centroid.y
    for dx, dy, radius in ((-2.2, 0.0, 2.0), (2.0, 0.4, 1.7), (0.2, -1.8, 1.4)):
        draw_geom(img, Point(cx + dx, cy + dy).buffer(radius, resolution=10).intersection(clip), HAMMAM_DOME[0], tx)


def draw_civic(poly: Polygon, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    faces = extrude_polygon(poly, 6.4, ox, oy, CIVIC_WALL, 0.18)
    roof = poly.buffer(0.3, join_style=2)
    if roof.geom_type != "Polygon" or roof.is_empty:
        roof = poly
    faces.extend(_pitched_roof_faces(roof, 6.4, 0.18, ox, oy, CIVIC_ROOF))
    return faces


def draw_civic_plan(img, poly: Polygon, clip, tx, draw_geom) -> None:
    draw_geom(img, poly.intersection(clip), CIVIC_WALL[0], tx)
    draw_geom(img, poly.buffer(0.22, join_style=2).intersection(clip), CIVIC_ROOF[0], tx)


def draw_market(poly: Polygon, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    faces: list[tuple[float, str, tuple]] = []
    minx, miny, maxx, maxy = poly.bounds
    horizontal = (maxx - minx) >= (maxy - miny)
    step = 4.4
    if horizontal:
        x = minx + 1.6
        while x < maxx - 1.4:
            stall = Polygon([(x, miny + 0.6), (x + 3.4, miny + 0.6), (x + 3.4, maxy - 0.6), (x, maxy - 0.6)])
            stall = stall.intersection(poly)
            if stall.geom_type == "Polygon" and stall.area > 4:
                faces.extend(extrude_polygon(stall, 2.6, ox, oy, MARKET_WALL, 0.14))
                faces.extend(_pitched_roof_faces(stall, 2.6, 0.14, ox, oy, MARKET_ROOF))
            x += step
    else:
        y = miny + 1.6
        while y < maxy - 1.4:
            stall = Polygon([(minx + 0.6, y), (maxx - 0.6, y), (maxx - 0.6, y + 3.4), (minx + 0.6, y + 3.4)])
            stall = stall.intersection(poly)
            if stall.geom_type == "Polygon" and stall.area > 4:
                faces.extend(extrude_polygon(stall, 2.6, ox, oy, MARKET_WALL, 0.14))
                faces.extend(_pitched_roof_faces(stall, 2.6, 0.14, ox, oy, MARKET_ROOF))
            y += step
    if not faces:
        faces.extend(extrude_polygon(poly, 2.6, ox, oy, MARKET_WALL, 0.14))
    return faces


def draw_market_plan(img, poly: Polygon, clip, tx, draw_geom) -> None:
    draw_geom(img, poly.intersection(clip), MARKET_WALL[0], tx)
    draw_geom(img, _hall(poly, 0.82).intersection(clip), MARKET_ROOF[0], tx)


def draw_ruin(poly: Polygon, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    broken = poly.buffer(-0.6, join_style=2)
    if broken.is_empty or broken.geom_type != "Polygon":
        broken = poly
    return extrude_polygon(broken, 2.1, ox, oy, RUIN_WALL, 0.12)


def draw_ruin_plan(img, poly: Polygon, clip, tx, draw_geom) -> None:
    draw_geom(img, poly.intersection(clip), RUIN_WALL[0], tx)
    inner = poly.buffer(-1.4, join_style=2)
    if not inner.is_empty:
        draw_geom(img, inner.intersection(clip), "#d8c7a2", tx)


def draw_pier(poly: Polygon, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    return extrude_polygon(poly, 0.7, ox, oy, PIER, 0.05)


def draw_pier_plan(img, poly: Polygon, clip, tx, draw_geom) -> None:
    draw_geom(img, poly.intersection(clip), PIER[0], tx)


def draw_well(pt: Point, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    faces = extrude_polygon(pt.buffer(1.7, resolution=10), 1.1, ox, oy, WELL, 0.1)
    faces.extend(extrude_polygon(pt.buffer(1.05, resolution=10), 0.2, ox, oy, ("#4a8fc7", "#3a7ab0", "#2f6898"), 1.15))
    return faces


def draw_well_plan(img, pt: Point, clip, tx, draw_geom) -> None:
    draw_geom(img, pt.buffer(1.7, resolution=10).intersection(clip), WELL[0], tx)
    draw_geom(img, pt.buffer(0.9, resolution=10).intersection(clip), "#4a8fc7", tx)


def draw_glacis_plan(img, poly: Polygon, clip, tx, draw_geom) -> None:
    draw_geom(img, poly.intersection(clip), GLACIS, tx)


def draw_yard_plan(img, poly: Polygon, clip, tx, draw_geom) -> None:
    draw_geom(img, poly.intersection(clip), PLAN_YARD, tx)


def draw_water_gate(pt: Point, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    gate = _rect_poly(pt.x, pt.y, 7.5, 4.2)
    return extrude_polygon(gate, 5.2, ox, oy, ("#6a5e50", "#574c42", "#463d36"), 0.1)


def draw_water_gate_plan(img, pt: Point, clip, tx, draw_geom) -> None:
    draw_geom(img, _rect_poly(pt.x, pt.y, 7.5, 4.2).intersection(clip), "#6a5e50", tx)


def _rect_poly(cx: float, cy: float, width: float, height: float) -> Polygon:
    return Polygon(
        [
            (cx - width / 2, cy - height / 2),
            (cx + width / 2, cy - height / 2),
            (cx + width / 2, cy + height / 2),
            (cx - width / 2, cy + height / 2),
        ]
    )
