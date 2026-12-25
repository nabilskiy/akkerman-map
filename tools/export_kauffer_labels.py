#!/usr/bin/env python3
"""Project Kauffer sheet labels into top-down and isometric viewer pixels."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from iso_math import iso_project
from kauffer_geom import label_crop, label_meters, load_sheet_labels
from kauffer_scan import load_meta

ROOT = Path(__file__).resolve().parent.parent
ISO_META = ROOT / "output" / "akkerman-ottoman.json"
TOP_META = ROOT / "output" / "akkerman-ottoman-topdown.json"
OUT_PATH = ROOT / "output" / "labels-ottoman.json"


def _iso_xy(x: float, y: float, meta: dict) -> list[float]:
    sx, sy = iso_project(x, y, 0.0, meta["ox"], meta["oy"])
    return [round(sx - meta["min_sx"] + meta["margin"], 1), round(sy - meta["min_sy"] + meta["margin"], 1)]


def main() -> int:
    if not ISO_META.exists() or not TOP_META.exists():
        print("Missing Kauffer map meta", file=sys.stderr)
        return 1
    iso_meta = json.loads(ISO_META.read_text(encoding="utf-8"))
    top_meta = json.loads(TOP_META.read_text(encoding="utf-8"))
    scan_meta = load_meta()
    places = []
    for label in load_sheet_labels():
        x, y = label_meters(label, scan_meta)
        tx, ty = label_crop(label, scan_meta)
        places.append(
            {
                "n": label["n"],
                "k": label.get("k") or "civic",
                "p": int(label.get("p", 1)),
                "i": _iso_xy(x, y, iso_meta),
                "t": [round(tx, 1), round(ty, 1)],
            }
        )
    payload = {
        "iso": {"width": iso_meta["width"], "height": iso_meta["height"]},
        "top": {"width": top_meta["width"], "height": top_meta["height"]},
        "places": places,
        "streets": [],
    }
    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Wrote {OUT_PATH} places={len(places)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
