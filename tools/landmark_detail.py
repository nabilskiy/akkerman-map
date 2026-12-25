"""Distinctive isometric drawing for civic, cultural and historic landmarks."""

from __future__ import annotations

import math
from typing import Any

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon

from config import LEVEL_HEIGHT_M, UTM_EPSG
from extrude import extrude_polygon
from iso_math import depth_key, iso_project
from park_district import (
    DOOR,
    DOOR_FRAME,
    SHOP_FRAME,
    SHOP_GLASS,
    WINDOW,
    WINDOW_FRAME,
    _facade_edges,
    _levels_from_tags,
    _opening_faces,
    _pitched_roof_faces,
    _roof_faces,
)

WGS84 = "EPSG:4326"
UTM = f"EPSG:{UTM_EPSG}"
_to_utm = Transformer.from_crs(WGS84, UTM, always_xy=True)

FERRY_LAT, FERRY_LON = 46.202824, 30.352843
GYM_LAT, GYM_LON = 46.193226, 30.354736
PORT_SOUTH, PORT_WEST, PORT_NORTH, PORT_EAST = 46.1754, 30.3682, 46.1862, 30.3788

LANDMARK_STYLES: dict[str, dict[str, Any]] = {
    "townhall": {
        "wall": ("#e4d2b0", "#cbb892", "#b09a78"),
        "roof": ("#5c6168", "#4c5158", "#3e4348"),
        "pitched": False,
    },
    "cinema": {
        "wall": ("#e6e1d6", "#cdc7ba", "#b3ada0"),
        "roof": ("#6d7c86", "#5a6770", "#49545c"),
        "pitched": False,
    },
    "culture": {
        "wall": ("#ead9b4", "#d0be96", "#b4a27c"),
        "roof": ("#8a5a3c", "#71482e", "#5a3a24"),
        "pitched": False,
    },
    "hospital": {
        "wall": ("#f0eee6", "#d8d4c8", "#bcb8ac"),
        "roof": ("#8a9aa4", "#73828c", "#5e6b74"),
        "pitched": False,
    },
    "museum": {
        "wall": ("#f2eee4", "#d8d2c4", "#bcb6a8"),
        "roof": ("#6a7076", "#565c62", "#444a50"),
        "pitched": False,
    },
    "hotel": {
        "wall": ("#d8c4a0", "#beaa86", "#a28e6c"),
        "roof": ("#6e6258", "#5a5048", "#484038"),
        "pitched": False,
    },
    "hotel_rus": {
        "wall": ("#d2c2a4", "#b8a888", "#9c8c70"),
        "roof": ("#6a625c", "#564f4a", "#443e3a"),
        "pitched": False,
    },
    "court": {
        "wall": ("#d8d0c0", "#beb6a6", "#a29a8c"),
        "roof": ("#5e656c", "#4c5258", "#3c4248"),
        "pitched": False,
    },
    "police": {
        "wall": ("#c8d0d4", "#aeb6ba", "#949ca0"),
        "roof": ("#4e5a64", "#3e4850", "#323a40"),
        "pitched": False,
    },
    "fire": {
        "wall": ("#e0b090", "#c49474", "#a87a5c"),
        "roof": ("#8a8680", "#706c68", "#585450"),
        "pitched": False,
    },
    "prosecutor": {
        "wall": ("#d4cbb8", "#bab19e", "#9e9684"),
        "roof": ("#5a6168", "#484e54", "#3a4046"),
        "pitched": False,
    },
    "government": {
        "wall": ("#ddd4c2", "#c2b8a6", "#a69c8c"),
        "roof": ("#616870", "#50565e", "#40464c"),
        "pitched": False,
    },
    "library": {
        "wall": ("#e0a8b4", "#c68e9a", "#aa7682"),
        "roof": ("#7a5a48", "#644838", "#50382c"),
        "pitched": True,
    },
    "library_brick": {
        "wall": ("#c4844a", "#a86c3a", "#8c562e"),
        "roof": ("#8a4a32", "#723c28", "#5c3020"),
        "pitched": True,
    },
    "kindergarten": {
        "wall": ("#f0d8a8", "#d6be8e", "#bca474"),
        "roof": ("#d46a4a", "#b45438", "#94442c"),
        "pitched": True,
    },
    "college": {
        "wall": ("#e0c898", "#c6ae7e", "#aa9468"),
        "roof": ("#8a5a3a", "#71482e", "#5a3a24"),
        "pitched": False,
    },
    "gymnasium": {
        "wall": ("#c47848", "#a8623a", "#8c4e2e"),
        "roof": ("#b84a32", "#983c28", "#7a3020"),
        "pitched": False,
    },
    "bank": {
        "wall": ("#e4e0d4", "#cac6ba", "#aeaaa0"),
        "roof": ("#4f6f62", "#3f5a50", "#324840"),
        "pitched": False,
    },
    "post": {
        "wall": ("#e8dcc0", "#cec2a6", "#b2a68c"),
        "roof": ("#3f6f9a", "#345c80", "#2a4b68"),
        "pitched": False,
    },
    "supermarket": {
        "wall": ("#d8d4cc", "#beb8b0", "#a29c94"),
        "roof": ("#8a9094", "#72787c", "#5c6266"),
        "pitched": False,
    },
    "mall": {
        "wall": ("#e2d8c8", "#c8beae", "#aca494"),
        "roof": ("#6a7278", "#565e64", "#444c52"),
        "pitched": False,
    },
    "customs": {
        "wall": ("#c8d0d2", "#aeb6b8", "#949c9e"),
        "roof": ("#4a5c68", "#3c4c56", "#303e46"),
        "pitched": False,
    },
    "port": {
        "wall": ("#8e969c", "#767e84", "#60686e"),
        "roof": ("#5a646c", "#485258", "#3a444a"),
        "pitched": False,
    },
    "ferry": {
        "wall": ("#d8c8a8", "#beae8e", "#a29274"),
        "roof": ("#3f6f86", "#345c70", "#2a4b5c"),
        "pitched": False,
    },
    "mansion_yar": {
        "wall": ("#f0ebe0", "#d6d0c4", "#bab4a8"),
        "roof": ("#7a8086", "#646a70", "#50565c"),
        "pitched": True,
    },
    "mansion_dmit": {
        "wall": ("#e0b898", "#c69e7e", "#aa8466"),
        "roof": ("#8a8680", "#706c68", "#585450"),
        "pitched": True,
    },
    "mansion": {
        "wall": ("#e6d4b4", "#ccba9a", "#b09e80"),
        "roof": ("#8a5a3a", "#71482e", "#5a3a24"),
        "pitched": True,
    },
    "arts": {
        "wall": ("#d8d0bc", "#beb6a2", "#a29a88"),
        "roof": ("#6a7068", "#565c54", "#444a44"),
        "pitched": False,
    },
    "sports": {
        "wall": ("#d0c8b4", "#b6ae9a", "#9a927e"),
        "roof": ("#3f6f7a", "#345c66", "#2a4b54"),
        "pitched": False,
    },
}

KINDERGARTEN_ROOFS = (
    ("#d46a4a", "#b45438", "#94442c"),
    ("#d4a03a", "#b4862e", "#946c24"),
    ("#4f8f6a", "#3f7456", "#325c44"),
    ("#4f7eaa", "#3f668c", "#325270"),
)

MOSAIC = ("#d45a3a", "#e0b43a", "#3f8f6a", "#3f6f9a", "#c45a8a", "#e8dcc0")


def _name(tags: dict[str, str]) -> str:
    return (tags.get("name") or tags.get("name:uk") or tags.get("name:ru") or "").lower()


def _utm(lat: float, lon: float) -> tuple[float, float]:
    return _to_utm.transform(lon, lat)


def _port_box() -> Polygon:
    x0, y0 = _utm(PORT_SOUTH, PORT_WEST)
    x1, y1 = _utm(PORT_NORTH, PORT_EAST)
    from shapely.geometry import box

    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


_PORT = None
_FERRY = None
_GYM = None


def _port_poly() -> Polygon:
    global _PORT
    if _PORT is None:
        _PORT = _port_box()
    return _PORT


def _ferry_pt() -> Point:
    global _FERRY
    if _FERRY is None:
        x, y = _utm(FERRY_LAT, FERRY_LON)
        _FERRY = Point(x, y)
    return _FERRY


def _gym_pt() -> Point:
    global _GYM
    if _GYM is None:
        x, y = _utm(GYM_LAT, GYM_LON)
        _GYM = Point(x, y)
    return _GYM


def landmark_kind(tags: dict[str, str], poly: Polygon | None = None) -> str | None:
    name = _name(tags)
    building = tags.get("building", "")
    amenity = tags.get("amenity", "")
    tourism = tags.get("tourism", "")
    historic = tags.get("historic", "")
    office = tags.get("office", "")
    leisure = tags.get("leisure", "")
    shop = tags.get("shop", "")

    if building == "school" or amenity in ("school", "music_school", "place_of_worship"):
        return None
    if building in ("church", "cathedral", "chapel", "synagogue") or tags.get("amenity") == "place_of_worship":
        return None
    if amenity == "townhall" or "міська рада" in name or "мэрия" in name:
        return "townhall"
    if amenity == "cinema" or "атмосфера" in name or "комсомол" in name or name.startswith("кіно"):
        return "cinema"
    if amenity in ("community_centre", "arts_centre") or "культур" in name or "творчост" in name:
        return "arts" if "творчост" in name or amenity == "arts_centre" else "culture"
    if (
        building == "hospital"
        or amenity in ("hospital", "clinic", "doctors", "dentist")
        or "лікарн" in name
        or "поліклін" in name
        or "пологов" in name
        or "санатор" in name
    ):
        return "hospital"
    if tourism == "museum" or "музей" in name:
        return "museum"
    if building == "hotel" or tourism == "hotel" or name in {"русь", "фієста", "ласточка", "оболонь"}:
        return "hotel_rus" if name == "русь" else "hotel"
    if amenity == "courthouse" or "суд" in name:
        return "court"
    if amenity == "police" or "поліц" in name:
        return "police"
    if building == "fire_station" or amenity == "fire_station":
        return "fire"
    if "прокурат" in name:
        return "prosecutor"
    if office == "government":
        return "government"
    if amenity == "library" or "бібліот" in name or "библиот" in name:
        return "library_brick" if "лесі" in name or "леси" in name else "library"
    if building == "kindergarten" or amenity == "kindergarten":
        return "kindergarten"
    if building in ("college", "university") or amenity == "college":
        if poly is not None and poly.centroid.distance(_gym_pt()) < 80:
            return "gymnasium"
        return "college"
    if amenity == "bank" or "банк" in name or "bank" in name:
        return "bank"
    if amenity == "post_office" or "пошт" in name:
        return "post"
    if building == "supermarket" or shop == "supermarket" or "таврія" in name:
        return "supermarket"
    if shop == "mall" or "молдов" in name or "акварел" in name:
        return "mall"
    if building == "retail" and poly is not None and poly.area > 280:
        return "mall"
    if amenity == "customs" or "митниц" in name:
        return "customs"
    if "ярошевич" in name:
        return "mansion_yar"
    if "дмитрієв" in name or "дмитриев" in name:
        return "mansion_dmit"
    if "особняк" in name or historic == "manor" or tourism == "attraction" and "особняк" in name:
        return "mansion"
    if leisure in ("sports_centre", "fitness_centre", "sports_hall") or "спорт" in name or "бокс" in name:
        return "sports"
    if poly is not None:
        levels = _levels_from_tags(tags) or 0
        if (
            _port_poly().contains(poly.centroid)
            and poly.area >= 220
            and building in ("yes", "industrial", "warehouse", "commercial")
            and levels < 3
        ):
            return "port"
        if poly.centroid.distance(_ferry_pt()) < 110 and poly.area >= 20:
            return "ferry"
    return None


def landmark_height_m(kind: str, tags: dict[str, str], area_m2: float) -> float:
    levels = _levels_from_tags(tags)
    defaults = {
        "townhall": 3,
        "cinema": 2.3,
        "culture": 3,
        "hospital": 2,
        "museum": 1.4,
        "hotel": 3,
        "hotel_rus": 5,
        "court": 3,
        "police": 2,
        "fire": 2,
        "prosecutor": 2,
        "government": 2,
        "library": 1.3,
        "library_brick": 1.2,
        "kindergarten": 2,
        "college": 2,
        "gymnasium": 2.2,
        "bank": 2,
        "post": 5,
        "supermarket": 2.4,
        "mall": 3,
        "customs": 3,
        "port": 2.2,
        "ferry": 1.4,
        "mansion_yar": 1.6,
        "mansion_dmit": 1.3,
        "mansion": 1.4,
        "arts": 2,
        "sports": 2,
    }
    if kind == "hotel_rus":
        levels = 5
    elif kind == "post":
        levels = 5
    elif kind == "cinema":
        return 7.0
    elif levels is None:
        levels = defaults.get(kind, 2)
        if kind == "hospital" and area_m2 > 700:
            levels = 3
        if kind == "supermarket":
            return 8.4
    return max(3.6, float(levels) * LEVEL_HEIGHT_M)


def landmark_style(kind: str, tags: dict[str, str] | None = None) -> dict[str, Any]:
    style = dict(LANDMARK_STYLES[kind])
    if kind == "kindergarten" and tags is not None:
        raw = tags.get("osm_id") or tags.get("name") or "0"
        try:
            idx = int(str(raw)[-2:]) % len(KINDERGARTEN_ROOFS)
        except ValueError:
            idx = sum(ord(ch) for ch in str(raw)) % len(KINDERGARTEN_ROOFS)
        style["roof"] = KINDERGARTEN_ROOFS[idx]
    if kind in ("mansion_yar", "mansion_dmit", "mansion", "library", "library_brick", "kindergarten"):
        style["pitched"] = True
    return style


def _edges(poly: Polygon) -> list[tuple[float, float, float, float, float, float, float, float]]:
    # Keep a short wall when one landmark window still fits on it.
    return _facade_edges(poly, 1.7)


def _main_edge(poly: Polygon):
    edges = _edges(poly)
    if not edges:
        return None
    return max(edges, key=lambda item: item[8])


def _openings(
    poly: Polygon,
    wall_h: float,
    base_z: float,
    ox: float,
    oy: float,
    kind: str,
) -> list[tuple[float, str, tuple]]:
    faces: list[tuple[float, str, tuple]] = []
    floors = max(1, int(round(wall_h / LEVEL_HEIGHT_M)))
    historic = kind in {
        "museum",
        "mansion",
        "mansion_yar",
        "mansion_dmit",
        "library",
        "library_brick",
        "gymnasium",
        "arts",
    }
    shoppy = kind in {"bank", "post", "supermarket", "mall", "cinema"}
    spacing = 2.6 if kind in {"hotel", "hotel_rus", "post", "townhall"} else 3.4 if historic else 3.1
    win_hw = 0.72 if historic else 0.62 if kind in {"hotel", "hotel_rus"} else 0.58
    win_h = 2.05 if historic else 1.45
    main = _main_edge(poly)
    for x0, y0, x1, y1, ux, uy, nx, ny, length in _edges(poly):
        dx, dy = x1 - x0, y1 - y0
        anchor = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
        is_main = main is not None and abs(x0 - main[0]) < 0.05 and abs(y0 - main[1]) < 0.05
        if is_main and kind != "port":
            cx = x0 + dx * 0.5
            cy = y0 + dy * 0.5
            door_hw = 1.15 if kind in {"culture", "cinema", "townhall", "court"} else 0.78
            faces.extend(
                _opening_faces(
                    cx,
                    cy,
                    ux,
                    uy,
                    nx,
                    ny,
                    door_hw,
                    base_z + 0.1,
                    base_z + (2.7 if kind in {"culture", "cinema"} else 2.25),
                    ox,
                    oy,
                    DOOR_FRAME,
                    DOOR,
                    0.48,
                    anchor,
                )
            )
        if shoppy:
            if kind == "supermarket":
                panels = max(1, int(length // 7.5))
                glass_hw = min(length / (panels * 2.3), 3.4)
                for k in range(panels):
                    t = (k + 0.5) / panels
                    cx = x0 + dx * t
                    cy = y0 + dy * t
                    faces.extend(
                        _opening_faces(
                            cx,
                            cy,
                            ux,
                            uy,
                            nx,
                            ny,
                            glass_hw,
                            base_z + 0.55,
                            base_z + 3.4,
                            ox,
                            oy,
                            SHOP_FRAME,
                            "#6a5840",
                            0.44,
                            anchor,
                        )
                    )
            else:
                cx = x0 + dx * 0.5
                cy = y0 + dy * 0.5
                glass_hw = min(length * 0.34, 3.2)
                faces.extend(
                    _opening_faces(
                        cx,
                        cy,
                        ux,
                        uy,
                        nx,
                        ny,
                        glass_hw,
                        base_z + 0.45,
                        base_z + 2.45,
                        ox,
                        oy,
                        SHOP_FRAME,
                        SHOP_GLASS,
                        0.44,
                        anchor,
                    )
                )
        if kind == "fire" and is_main:
            for side in (-1.0, 0.0, 1.0):
                cx = x0 + dx * 0.5 + ux * side * min(length * 0.22, 3.4)
                cy = y0 + dy * 0.5 + uy * side * min(length * 0.22, 3.4)
                faces.extend(
                    _opening_faces(
                        cx,
                        cy,
                        ux,
                        uy,
                        nx,
                        ny,
                        1.15,
                        base_z + 0.12,
                        base_z + 3.3,
                        ox,
                        oy,
                        "#f0e6d2",
                        "#b4332a",
                        0.5,
                        anchor,
                    )
                )
            continue
        if kind == "port":
            cx = x0 + dx * 0.5
            cy = y0 + dy * 0.5
            faces.extend(
                _opening_faces(
                    cx,
                    cy,
                    ux,
                    uy,
                    nx,
                    ny,
                    min(length * 0.22, 2.6),
                    base_z + 0.15,
                    base_z + min(wall_h - 0.4, 3.6),
                    ox,
                    oy,
                    "#d8d0c0",
                    "#4a4038",
                    0.46,
                    anchor,
                )
            )
            continue
        count = max(1, int(length // spacing))
        for floor in range(floors):
            if shoppy and floor == 0:
                continue
            if kind == "cinema" and floor == 0:
                continue
            z0 = base_z + (1.15 if historic else 1.0) + floor * LEVEL_HEIGHT_M
            z1 = z0 + win_h
            if z1 > base_z + wall_h - 0.25:
                continue
            if kind == "cinema" and z0 < base_z + 6.3 and z1 > base_z + 3.5:
                continue
            if kind == "hotel_rus" and z0 < base_z + 8.2 and z1 > base_z + 4.0:
                continue
            if kind == "post" and z0 < base_z + 6.2 and z1 > base_z + 3.4:
                continue
            for k in range(count):
                t = (k + 0.5) / count
                if is_main and floor == 0 and abs(t - 0.5) < 0.18:
                    continue
                cx = x0 + dx * t
                cy = y0 + dy * t
                faces.extend(
                    _opening_faces(
                        cx,
                        cy,
                        ux,
                        uy,
                        nx,
                        ny,
                        win_hw,
                        z0,
                        z1,
                        ox,
                        oy,
                        WINDOW_FRAME,
                        WINDOW,
                        0.4,
                        anchor,
                    )
                )
    return faces


def _canopy(
    edge,
    base_z: float,
    ox: float,
    oy: float,
    color: tuple[str, str, str],
    depth: float = 1.6,
    width: float = 4.2,
    z: float = 2.7,
) -> list[tuple[float, str, tuple]]:
    if edge is None:
        return []
    x0, y0, x1, y1, ux, uy, nx, ny, length = edge
    cx = (x0 + x1) / 2
    cy = (y0 + y1) / 2
    hw = min(width / 2, length * 0.28)
    corners = [
        (cx - ux * hw, cy - uy * hw),
        (cx + ux * hw, cy + uy * hw),
        (cx + ux * hw + nx * depth, cy + uy * hw + ny * depth),
        (cx - ux * hw + nx * depth, cy - uy * hw + ny * depth),
    ]
    slab = Polygon(corners)
    if not slab.is_valid or slab.area < 0.4:
        return []
    return extrude_polygon(slab, 0.22, ox, oy, color, base_z + z)


def _band(
    edge,
    base_z: float,
    z0: float,
    z1: float,
    ox: float,
    oy: float,
    colors: tuple[str, ...],
    sort_z: float | None = None,
) -> list[tuple[float, str, tuple]]:
    if edge is None:
        return []
    x0, y0, x1, y1, ux, uy, nx, ny, length = edge
    faces = []
    n = max(4, int(length // 1.6))
    z_sort = sort_z if sort_z is not None else z1 + 2.4
    for i in range(n):
        t0 = i / n
        t1 = (i + 1) / n
        ax, ay = x0 + (x1 - x0) * t0, y0 + (y1 - y0) * t0
        bx, by = x0 + (x1 - x0) * t1, y0 + (y1 - y0) * t1
        color = colors[i % len(colors)]
        faces.append(
            (
                depth_key((ax + bx) / 2, (ay + by) / 2, base_z + z_sort) + 0.35,
                color,
                (
                    iso_project(ax + nx * 0.52, ay + ny * 0.52, base_z + z0, ox, oy),
                    iso_project(bx + nx * 0.52, by + ny * 0.52, base_z + z0, ox, oy),
                    iso_project(bx + nx * 0.52, by + ny * 0.52, base_z + z1, ox, oy),
                    iso_project(ax + nx * 0.52, ay + ny * 0.52, base_z + z1, ox, oy),
                ),
            )
        )
    return faces


def _cross(edge, base_z: float, wall_h: float, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    if edge is None:
        return []
    x0, y0, x1, y1, ux, uy, nx, ny, length = edge
    cx = (x0 + x1) / 2 + nx * 0.14
    cy = (y0 + y1) / 2 + ny * 0.14
    z = base_z + min(wall_h - 1.3, 4.4)
    arm_h = LineString([(cx - ux * 1.05, cy - uy * 1.05), (cx + ux * 1.05, cy + uy * 1.05)]).buffer(
        0.34, cap_style=2
    )
    faces = extrude_polygon(arm_h, 0.28, ox, oy, ("#c4332a", "#a32822", "#86201c"), z)
    shaft = Point(cx, cy).buffer(0.34, resolution=6)
    faces.extend(extrude_polygon(shaft, 2.1, ox, oy, ("#c4332a", "#a32822", "#86201c"), z - 0.85))
    return faces


def _columns(edge, base_z: float, ox: float, oy: float, count: int = 4) -> list[tuple[float, str, tuple]]:
    if edge is None:
        return []
    x0, y0, x1, y1, ux, uy, nx, ny, length = edge
    faces = []
    span = min(length * 0.55, 8.0)
    for i in range(count):
        t = (i + 0.5) / count
        cx = (x0 + x1) / 2 + ux * (t - 0.5) * span + nx * 2.15
        cy = (y0 + y1) / 2 + uy * (t - 0.5) * span + ny * 2.15
        col = Point(cx, cy).buffer(0.58, resolution=8)
        faces.extend(extrude_polygon(col, 4.6, ox, oy, ("#f4ecdc", "#ddd2ba", "#c2b69c"), base_z))
    return faces


def _flag(poly: Polygon, height: float, base_z: float, ox: float, oy: float) -> list[tuple[float, str, tuple]]:
    cx, cy = poly.centroid.x, poly.centroid.y
    pole = Point(cx, cy).buffer(0.22, resolution=6)
    faces = extrude_polygon(pole, 5.2, ox, oy, ("#d8d2c4", "#b8b2a4", "#989284"), base_z + height)
    flag = Polygon(
        [
            (cx + 0.22, cy),
            (cx + 3.1, cy),
            (cx + 3.1, cy - 0.28),
            (cx + 0.22, cy - 0.28),
        ]
    )
    faces.extend(extrude_polygon(flag, 0.85, ox, oy, ("#3f6fbf", "#345c9e", "#2a4b82"), base_z + height + 4.0))
    faces.extend(extrude_polygon(flag, 0.75, ox, oy, ("#e0c040", "#c4a434", "#a88828"), base_z + height + 3.25))
    return faces


def _tower(
    poly: Polygon,
    base_z: float,
    ox: float,
    oy: float,
    wall: tuple[str, str, str],
    roof: tuple[str, str, str],
    height: float,
    radius: float,
) -> list[tuple[float, str, tuple]]:
    cx, cy = poly.centroid.x, poly.centroid.y
    shaft = Point(cx, cy).buffer(radius, resolution=8)
    faces = extrude_polygon(shaft, height, ox, oy, wall, base_z)
    cap = Point(cx, cy).buffer(radius + 0.25, resolution=8)
    faces.extend(extrude_polygon(cap, 0.45, ox, oy, roof, base_z + height))
    tip = Point(cx, cy).buffer(radius * 0.35, resolution=6)
    faces.extend(extrude_polygon(tip, 1.3, ox, oy, roof, base_z + height + 0.45))
    return faces


def draw_landmark(
    poly: Polygon,
    tags: dict[str, str],
    base_z: float,
    ox: float,
    oy: float,
) -> list[tuple[float, str, tuple]]:
    kind = landmark_kind(tags, poly)
    if kind is None:
        return []
    height = landmark_height_m(kind, tags, poly.area)
    style = landmark_style(kind, tags)
    faces = extrude_polygon(poly, height, ox, oy, style["wall"], base_z)
    faces.extend(_openings(poly, height, base_z, ox, oy, kind))
    cornice = poly.buffer(0.28, join_style=2)
    if not cornice.is_empty and kind not in {"port", "supermarket"}:
        ring = cornice.difference(poly.buffer(-0.05, join_style=2))
        if not ring.is_empty:
            for part in getattr(ring, "geoms", [ring]):
                if part.geom_type == "Polygon" and part.area > 0.4:
                    faces.extend(extrude_polygon(part, 0.22, ox, oy, style["wall"], base_z + height - 0.05))
    if style["pitched"] and poly.area <= 720:
        faces.extend(_pitched_roof_faces(poly, height, base_z, ox, oy, style["roof"]))
    else:
        faces.extend(_roof_faces(poly, height, base_z, ox, oy, style["roof"], False))

    edge = _main_edge(poly)
    if kind == "townhall":
        faces.extend(_canopy(edge, base_z, ox, oy, ("#d8d0c0", "#beb6a6", "#a29a8c"), 1.8, 4.6, 2.85))
        faces.extend(_flag(poly, height, base_z, ox, oy))
        if edge is not None:
            x0, y0, x1, y1, ux, uy, nx, ny, length = edge
            plaque = Point((x0 + x1) / 2 + nx * 0.16, (y0 + y1) / 2 + ny * 0.16).buffer(0.42, resolution=6)
            faces.extend(extrude_polygon(plaque, 0.7, ox, oy, ("#b4332a", "#942820", "#781e18"), base_z + height - 1.5))
    elif kind == "cinema":
        faces.extend(_canopy(edge, base_z, ox, oy, ("#5c6770", "#4c565e", "#3e464c"), 2.4, 7.5, 3.3))
        for vis in _edges(poly):
            faces.extend(_band(vis, base_z, 3.4, 6.4, ox, oy, MOSAIC))
    elif kind == "culture":
        faces.extend(_columns(edge, base_z, ox, oy, 4))
        faces.extend(_canopy(edge, base_z, ox, oy, ("#f0e6d2", "#d8ccb4", "#bcb094"), 2.6, 9.2, 4.7))
    elif kind == "hospital":
        faces.extend(_cross(edge, base_z, height, ox, oy))
        faces.extend(_canopy(edge, base_z, ox, oy, ("#e8e4da", "#d0ccc2", "#b4b0a6"), 1.5, 3.8, 2.6))
    elif kind == "museum":
        faces.extend(_canopy(edge, base_z, ox, oy, ("#3a2a22", "#2c201a", "#221814"), 1.1, 2.4, 2.5))
    elif kind in {"hotel", "hotel_rus"}:
        faces.extend(_canopy(edge, base_z, ox, oy, style["roof"], 1.7, 4.0, 2.7))
        if kind == "hotel_rus":
            for vis in _edges(poly):
                faces.extend(_band(vis, base_z, 4.0, 8.2, ox, oy, MOSAIC))
    elif kind in {"court", "police", "prosecutor", "government", "customs"}:
        faces.extend(_canopy(edge, base_z, ox, oy, style["roof"], 1.5, 3.6, 2.7))
    elif kind == "fire":
        faces.extend(_tower(poly, base_z, ox, oy, ("#f0ece4", "#d6d0c4", "#bab4a8"), style["roof"], height + 9.5, 1.35))
    elif kind == "post":
        for vis in _edges(poly):
            faces.extend(_band(vis, base_z, 3.4, 6.2, ox, oy, MOSAIC))
        faces.extend(_canopy(edge, base_z, ox, oy, ("#e0c040", "#c4a434", "#a88828"), 1.4, 3.4, 2.6))
    elif kind == "supermarket":
        faces.extend(_band(edge, base_z, height - 1.3, height - 0.25, ox, oy, ("#2f8f4a", "#f0e6d2", "#2f8f4a")))
        faces.extend(_canopy(edge, base_z, ox, oy, ("#c8d4dc", "#a8b8c2", "#8a9aa4"), 2.2, 8.0, 3.4))
    elif kind == "bank":
        faces.extend(_canopy(edge, base_z, ox, oy, style["roof"], 1.2, 3.0, 2.55))
    elif kind == "mansion_yar":
        faces.extend(_tower(poly, base_z + height - 0.2, ox, oy, style["wall"], style["roof"], 4.6, 1.55))
        faces.extend(_canopy(edge, base_z, ox, oy, style["wall"], 1.8, 3.6, 2.8))
    elif kind == "mansion_dmit":
        faces.extend(_band(edge, base_z, height - 0.7, height - 0.15, ox, oy, ("#f0e6d2", "#e0b898")))
    elif kind == "arts":
        cx, cy = poly.centroid.x, poly.centroid.y
        drum = Point(cx - 2.2, cy + 1.4).buffer(1.7, resolution=10)
        faces.extend(extrude_polygon(drum, height + 1.6, ox, oy, style["wall"], base_z))
    elif kind == "gymnasium":
        faces.extend(_tower(poly, base_z, ox, oy, style["wall"], style["roof"], height + 2.4, 1.8))
    elif kind == "ferry":
        faces.extend(_canopy(edge, base_z, ox, oy, style["roof"], 1.8, 4.4, 2.5))
    elif kind == "sports":
        faces.extend(_band(edge, base_z, height - 0.9, height - 0.2, ox, oy, ("#3f6f7a", "#f0e6d2")))
    return faces
