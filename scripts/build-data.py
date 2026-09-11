#!/usr/bin/env python3
"""Build derived data files for The Sydney Adventure (stdlib only, keyless).

Single source of truth for the ~11 NSW zone rectangles (first-match-wins,
coarse on purpose — document, don't precision-tune). Fetch scripts must
import zone_for() from here, never copy the table.

Usage:
    python3 scripts/build-data.py --postcodes   # rebuild data/postcodes.json from the CSV snapshot
    python3 scripts/build-data.py --zones        # print the zone table (sanity check)
"""
import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Zone system: 11 NSW zones as lat/lng rectangles, first-match-wins.
# Order matters: small metro zones before the big regional catch-alls.
# Each entry: (zone_name, lat_min, lat_max, lng_min, lng_max).
# Coarse on purpose — distance sorting does the fine work.
# ---------------------------------------------------------------------------
ZONES = [
    ("Eastern Suburbs",              -33.955, -33.83, 151.24, 151.35),
    ("Inner West",                   -33.95, -33.83, 151.05, 151.20),
    ("North Shore & Northern Beaches", -33.845, -33.55, 151.05, 151.35),
    ("Sydney City & South",          -34.10, -33.80, 151.05, 151.35),
    ("Parramatta & the Hills",       -33.95, -33.55, 150.65, 151.05),
    ("Blue Mountains",               -33.85, -33.40, 150.15, 150.65),
    ("Central Coast",                -33.65, -33.15, 151.15, 151.55),
    ("Hunter & Newcastle",           -33.15, -31.80, 150.60, 152.20),
    ("Illawarra & South Coast",      -35.90, -34.20, 149.90, 151.15),
    ("North Coast & Byron",          -31.80, -28.10, 152.60, 153.70),
    # Catch-all: anywhere else inside NSW bounds.
    ("Snowy, High Country & Outback", -37.60, -28.10, 140.90, 153.70),
]

NSW_BOUNDS = {"lat_min": -37.6, "lat_max": -28.1,
              "lng_min": 140.9, "lng_max": 153.7}


def zone_for(lat, lng):
    """Return the zone name for a coordinate pair, or 'New South Wales'."""
    for name, la0, la1, ln0, ln1 in ZONES:
        if la0 <= lat <= la1 and ln0 <= lng <= ln1:
            return name
    return "New South Wales"


def in_nsw(lat, lng):
    b = NSW_BOUNDS
    return b["lat_min"] <= lat <= b["lat_max"] and b["lng_min"] <= lng <= b["lng_max"]


# ---------------------------------------------------------------------------
# Postcodes: NSW centroids from the matthewproctor/australianpostcodes CSV.
# Centroid = median of locality coordinates; label = nearest locality.
# Manual overrides for anchor postcodes (geocoder-verified 2026-09-12) where
# the community data is skewed or mislabelled (e.g. Broken Hill 2880).
# ---------------------------------------------------------------------------
POSTCODE_OVERRIDES = {
    # postcode: (suburb label, lat, lng)
    "2000": ("Sydney", -33.87073, 151.20788),
    "2026": ("Bondi", -33.89381, 151.26299),
    "2042": ("Newtown", -33.89856, 151.17630),
    "2067": ("Chatswood", -33.79610, 151.18372),
    "2150": ("Parramatta", -33.81613, 151.00800),
    "2780": ("Katoomba", -33.71177, 150.31054),
    "2250": ("Gosford", -33.42319, 151.34261),
    "2300": ("Newcastle", -32.92806, 151.77261),
    "2500": ("Wollongong", -34.42486, 150.89299),
    "2481": ("Byron Bay", -28.64647, 153.61272),
    "2627": ("Jindabyne", -36.43273, 148.60861),
    "2880": ("Broken Hill", -31.95959, 141.46081),  # community data has 2880 ~180km off
}


def hav_km(a_lat, a_lng, b_lat, b_lng):
    R = 6371.0
    p1, p2 = math.radians(a_lat), math.radians(b_lat)
    dp = math.radians(b_lat - a_lat)
    dl = math.radians(b_lng - a_lng)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def build_postcodes(csv_path):
    rows = defaultdict(list)
    with open(csv_path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["state"] != "NSW":
                continue
            try:
                lat, lng = float(r["lat"]), float(r["long"])
            except ValueError:
                continue
            rows[r["postcode"]].append((r["locality"].title(), lat, lng))
    out = {}
    for pc, pts in rows.items():
        if pc in POSTCODE_OVERRIDES:
            suburb, lat, lng = POSTCODE_OVERRIDES[pc]
            out[pc] = {"suburb": suburb, "lat": lat, "lng": lng}
            continue
        mlat = median(p[1] for p in pts)
        mlng = median(p[2] for p in pts)
        best = min(pts, key=lambda p: (round(hav_km(mlat, mlng, p[1], p[2]), 3), len(p[0])))
        out[pc] = {"suburb": best[0], "lat": round(mlat, 5), "lng": round(mlng, 5)}
    payload = {
        "note": ("NSW postcode centroids: median of locality coordinates from "
                 "matthewproctor/australianpostcodes (community-collated; no LICENSE "
                 "file on that repo — see DATA_SOURCES.md). Anchor postcodes use "
                 "geocoder-verified overrides. Client-side lookup only; user input "
                 "never leaves the device. Centroids are approximate; drive times "
                 "are shown as estimates."),
        "generated": "2026-09-12",
        "postcodes": out,
    }
    dest = ROOT / "data" / "postcodes.json"
    dest.write_text(json.dumps(payload) + "\n")
    print(f"wrote {dest} ({len(out)} NSW postcodes)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--postcodes", action="store_true")
    ap.add_argument("--csv", default="/tmp/aus_postcodes.csv")
    ap.add_argument("--zones", action="store_true")
    args = ap.parse_args()
    if args.zones:
        for z in ZONES:
            print(f"{z[0]:32s} lat {z[1]:.2f}..{z[2]:.2f}  lng {z[3]:.2f}..{z[4]:.2f}")
        # sanity: every anchor lands in its own zone
        anchors = {
            "Sydney City & South": (-33.87073, 151.20788),
            "Eastern Suburbs": (-33.89381, 151.26299),
            "Inner West": (-33.89856, 151.17630),
            "North Shore & Northern Beaches": (-33.79610, 151.18372),
            "Parramatta & the Hills": (-33.81613, 151.00800),
            "Blue Mountains": (-33.71177, 150.31054),
            "Central Coast": (-33.42319, 151.34261),
            "Hunter & Newcastle": (-32.92806, 151.77261),
            "Illawarra & South Coast": (-34.42486, 150.89299),
            "North Coast & Byron": (-28.64647, 153.61272),
            "Snowy, High Country & Outback": (-36.43273, 148.60861),
        }
        bad = [(k, zone_for(la, ln)) for k, (la, ln) in anchors.items()
               if zone_for(la, ln) != k]
        print("anchor check:", "OK" if not bad else f"MISMATCH {bad}")
    if args.postcodes:
        build_postcodes(args.csv)


if __name__ == "__main__":
    main()
