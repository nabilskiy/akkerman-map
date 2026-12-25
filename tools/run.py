#!/usr/bin/env python3
"""Fetch OSM and render isometric map."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent


def main() -> int:
    steps = [
        [sys.executable, str(TOOLS / "fetch_osm.py")],
        [sys.executable, str(TOOLS / "fetch_park.py")],
        [sys.executable, str(TOOLS / "fetch_square.py")],
        [sys.executable, str(TOOLS / "fetch_city_detail.py")],
        [sys.executable, str(TOOLS / "fetch_schools.py")],
        [sys.executable, str(TOOLS / "fetch_sites.py")],
        [sys.executable, str(TOOLS / "fetch_fortress.py")],
        [sys.executable, str(TOOLS / "build_fortress_geojson.py")],
        [sys.executable, str(TOOLS / "build_tram_geojson.py")],
        [sys.executable, str(TOOLS / "render_iso.py")],
        [sys.executable, str(TOOLS / "export_tram_iso.py")],
        [sys.executable, str(TOOLS / "render_topdown.py")],
        [sys.executable, str(TOOLS / "georef_genplan.py")],
    ]
    for cmd in steps:
        print("→", " ".join(cmd))
        r = subprocess.run(cmd)
        if r.returncode != 0:
            return r.returncode
    out = TOOLS.parent / "app" / "index.html"
    print(f"\nServe app/ and open: http://localhost:8765/")
    print(f"Viewer file: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())