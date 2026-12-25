#!/usr/bin/env python3
"""Trace the Akkerman horse-tram loop onto modern OSM streets."""

from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OSM_PATH = ROOT / "output" / "osm.json"
OUT_PATH = ROOT / "data" / "horse_tram.geojson"

# Start at the former stables, Izmailska 85.
START = (30.3288528, 46.1866489)

# Street sequence of the 1905-1930 loop, using current names.
ROUTE_STREETS = [
    "Ізмаїльська вулиця",
    "вулиця Віталія Гуляєва",
    "Грецька вулиця",
    "Музейна вулиця",
    "вулиця Незалежності",
    "Михайлівська вулиця",
    "Ізмаїльська вулиця",
]
FORTRESS_PATH = ROOT / "data" / "fortress.geojson"
# South and east sides of Huliaieva skirt the fortress; the west loop does not.
FORTRESS_SKIRT_MIN_LON = 30.3476


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _street_lines(data: dict, name: str) -> list[list[tuple[float, float]]]:
    lines = []
    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        if el.get("type") != "way" or tags.get("name") != name:
            continue
        geom = el.get("geometry") or []
        if len(geom) < 2:
            continue
        lines.append([(p["lon"], p["lat"]) for p in geom])
    return lines


def _merge_lines(lines: list[list[tuple[float, float]]]) -> list[tuple[float, float]]:
    if not lines:
        return []
    unused = [list(line) for line in lines]
    chain = unused.pop(0)
    changed = True
    while unused and changed:
        changed = False
        for i, line in enumerate(unused):
            if _dist(chain[-1], line[0]) < 0.00025:
                chain.extend(line[1:])
            elif _dist(chain[-1], line[-1]) < 0.00025:
                chain.extend(reversed(line[:-1]))
            elif _dist(chain[0], line[-1]) < 0.00025:
                chain = line[:-1] + chain
            elif _dist(chain[0], line[0]) < 0.00025:
                chain = list(reversed(line[1:])) + chain
            else:
                continue
            unused.pop(i)
            changed = True
            break
    return chain


def _orient_from(chain: list[tuple[float, float]], start: tuple[float, float]) -> list[tuple[float, float]]:
    if not chain:
        return []
    if _dist(chain[-1], start) < _dist(chain[0], start):
        chain = list(reversed(chain))
    # Drop the prefix before the closest point to start.
    idx = min(range(len(chain)), key=lambda i: _dist(chain[i], start))
    return chain[idx:]


def _append_street(
    route: list[tuple[float, float]], chain: list[tuple[float, float]]
) -> list[tuple[float, float]]:
    if not chain:
        return route
    if not route:
        return list(chain)
    if _dist(route[-1], chain[-1]) < _dist(route[-1], chain[0]):
        chain = list(reversed(chain))
    # Skip a duplicated join point.
    if _dist(route[-1], chain[0]) < 0.0002:
        return route + chain[1:]
    return route + chain


def _nearest_index(chain: list[tuple[float, float]], pt: tuple[float, float]) -> int:
    return min(range(len(chain)), key=lambda i: _dist(chain[i], pt))


def _slice_toward(
    chain: list[tuple[float, float]],
    start: tuple[float, float],
    end: tuple[float, float],
) -> list[tuple[float, float]]:
    if len(chain) < 2:
        return chain
    i0 = _nearest_index(chain, start)
    i1 = _nearest_index(chain, end)
    if i0 <= i1:
        return chain[i0 : i1 + 1]
    return list(reversed(chain[i1 : i0 + 1]))


def _fortress_skirt(data: dict) -> list[tuple[float, float]]:
    """Keep the Huliaieva ways that pass south and east of the walls."""
    kept = []
    for line in _street_lines(data, "вулиця Віталія Гуляєва"):
        if min(p[0] for p in line) >= FORTRESS_SKIRT_MIN_LON:
            kept.append(line)
    return _merge_lines(kept)


def _assert_clear_of_fortress(route: list[tuple[float, float]]) -> None:
    if not FORTRESS_PATH.exists():
        return
    from shapely.geometry import LineString, shape
    from shapely.ops import unary_union

    fc = json.loads(FORTRESS_PATH.read_text(encoding="utf-8"))
    blocked = []
    for feat in fc.get("features") or []:
        kind = (feat.get("properties") or {}).get("kind")
        if kind in {"wall", "citadel", "tower"} or str(kind).startswith("courtyard"):
            blocked.append(shape(feat["geometry"]))
    if not blocked:
        return
    line = LineString(route)
    if line.intersects(unary_union(blocked)):
        raise SystemExit("Horse-tram route crosses the fortress")


def build(data: dict) -> dict:
    izmail = _merge_lines(_street_lines(data, "Ізмаїльська вулиця"))
    skirt = _fortress_skirt(data)
    hretska = _merge_lines(_street_lines(data, "Грецька вулиця"))
    muzeina = _merge_lines(_street_lines(data, "Музейна вулиця"))
    nezal = _merge_lines(_street_lines(data, "вулиця Незалежності"))
    mykh = _merge_lines(_street_lines(data, "Михайлівська вулиця"))
    if not all((izmail, skirt, hretska, muzeina, nezal, mykh)):
        raise SystemExit("Missing a street of the horse-tram loop")

    fortress_end = max(izmail, key=lambda p: p[1])
    hretska_fortress = max(hretska, key=lambda p: p[1])
    hretska_muzeina = min(hretska, key=lambda p: _dist(p, muzeina[_nearest_index(muzeina, p)]))
    muzeina_nezal = nezal[_nearest_index(nezal, muzeina[_nearest_index(muzeina, (30.3510, 46.1939))])]
    nezal_mykh = mykh[_nearest_index(mykh, nezal[_nearest_index(nezal, (30.3509, 46.1946))])]
    mykh_izmail = izmail[_nearest_index(izmail, mykh[_nearest_index(mykh, (30.3441, 46.1959))])]

    route: list[tuple[float, float]] = []
    route = _append_street(route, _slice_toward(izmail, START, fortress_end))
    # Around the fortress on Huliaieva, then onto Hretska.
    route = _append_street(route, _slice_toward(skirt, fortress_end, hretska_fortress))
    route = _append_street(route, _slice_toward(hretska, hretska_fortress, hretska_muzeina))
    route = _append_street(route, _slice_toward(muzeina, hretska_muzeina, muzeina_nezal))
    route = _append_street(route, _slice_toward(nezal, muzeina_nezal, nezal_mykh))
    route = _append_street(route, _slice_toward(mykh, nezal_mykh, mykh_izmail))
    route = _append_street(route, _slice_toward(izmail, mykh_izmail, START))
    if len(route) < 4:
        raise SystemExit("Could not assemble horse-tram route from OSM streets")
    _assert_clear_of_fortress(route)
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {
                    "name": "Аккерманська конка",
                    "years": "1905-1930",
                    "source": "route plans in docs/ and Akkermanika street list",
                },
                "geometry": {"type": "LineString", "coordinates": [[lon, lat] for lon, lat in route]},
            },
            {
                "type": "Feature",
                "properties": {"name": "Початок маршруту", "kind": "stop"},
                "geometry": {"type": "Point", "coordinates": [START[0], START[1]]},
            },
        ],
    }


def main() -> int:
    data = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    fc = build(data)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(fc, ensure_ascii=False), encoding="utf-8")
    n = len(fc["features"][0]["geometry"]["coordinates"])
    print(f"Wrote {OUT_PATH} ({n} points)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
