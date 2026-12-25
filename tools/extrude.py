"""Extrude 2D footprints to isometric prism faces."""

from __future__ import annotations

from shapely.geometry import LineString, Polygon
from shapely.ops import triangulate
from shapely.validation import make_valid

from iso_math import depth_key, iso_project


def extrude_polygon(
    poly: Polygon,
    height: float,
    ox: float,
    oy: float,
    colors: tuple[str, str, str],
    base_z: float = 0.0,
) -> list[tuple[float, str, tuple]]:
    """Return paint layers (sort_key, color, triangle_or_quad_points)."""
    if poly.is_empty or height <= 0:
        return []
    if not poly.is_valid:
        poly = make_valid(poly)
    if poly.geom_type == "MultiPolygon":
        faces: list[tuple[float, str, tuple]] = []
        for g in poly.geoms:
            faces.extend(extrude_polygon(g, height, ox, oy, colors, base_z))
        return faces
    if poly.geom_type != "Polygon":
        return []
    if len(poly.exterior.coords) > 500:
        simplified = poly.simplify(1.3, preserve_topology=True)
        if simplified.geom_type == "Polygon" and not simplified.is_empty:
            poly = simplified
    top_c, right_c, left_c = colors
    faces: list[tuple[float, str, tuple]] = []

    rings = [poly.exterior, *poly.interiors]
    for ring_geom in rings:
        ring = list(ring_geom.coords)
        if ring[0] == ring[-1]:
            ring = ring[:-1]
        n = len(ring)
        if n < 3:
            continue
        for i in range(n):
            x0, y0 = ring[i]
            x1, y1 = ring[(i + 1) % n]
            b0 = iso_project(x0, y0, base_z, ox, oy)
            b1 = iso_project(x1, y1, base_z, ox, oy)
            t0 = iso_project(x0, y0, base_z + height, ox, oy)
            t1 = iso_project(x1, y1, base_z + height, ox, oy)
            mx = (x0 + x1) / 2
            my = (y0 + y1) / 2
            mz = base_z + height / 2
            dx, dy = x1 - x0, y1 - y0
            side = left_c if dx + dy >= 0 else right_c
            faces.append((depth_key(mx, my, mz), side, (b0, b1, t1, t0)))

    tops = triangulate(poly) if poly.interiors else [poly]
    for tri in tops:
        if tri.geom_type != "Polygon" or tri.is_empty:
            continue
        if poly.interiors and not poly.covers(tri.representative_point()):
            continue
        ring = list(tri.exterior.coords)
        if ring[0] == ring[-1]:
            ring = ring[:-1]
        if len(ring) < 3:
            continue
        top_pts = tuple(iso_project(x, y, base_z + height, ox, oy) for x, y in ring)
        mx = sum(p[0] for p in ring) / len(ring)
        my = sum(p[1] for p in ring) / len(ring)
        faces.append((depth_key(mx, my, base_z + height), top_c, top_pts))

    return faces


def extrude_line(
    line: LineString,
    width_m: float,
    height: float,
    ox: float,
    oy: float,
    colors: tuple[str, str, str],
) -> list[tuple[float, str, tuple]]:
    buf = line.buffer(width_m / 2, cap_style=2, join_style=2)
    if buf.is_empty:
        return []
    if buf.geom_type == "Polygon":
        return extrude_polygon(buf, height, ox, oy, colors)
    parts: list[tuple[float, str, tuple]] = []
    for geom in buf.geoms:
        parts.extend(extrude_polygon(geom, height, ox, oy, colors))
    return parts