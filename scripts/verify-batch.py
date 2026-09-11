#!/usr/bin/env python3
"""The Sydney Adventure — Google Places batch verifier (read-only).

For each Google Place ID given on the CLI (or in a JSON file), fetches
place details via the google-places skill's `gplaces` CLI and checks:

  1. businessStatus == OPERATIONAL
  2. coordinates fall inside NSW bounds (lat -37.6..-28.1, lng 140.9..153.7)

Prints a pass/fail table to stdout. NEVER writes any data file — it only
reports; the human curator decides what to promote.

Usage:
    python3 scripts/verify-batch.py ChIJxxxx ChIJyyyy
    python3 scripts/verify-batch.py --file /tmp/stage/regional.json --key place_id

With --file, each JSON record must carry the place id under --key (default
"place_id"), and the table also shows the record's "name" and "key" fields
when present.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time

GPLACES = "/home/hatch/workspace/skills/google-places/bin/gplaces"

NSW = {"lat_min": -37.6, "lat_max": -28.1,
       "lng_min": 140.9, "lng_max": 153.7}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    if r.returncode != 0:
        return {"_error": r.stderr.strip()[:300] or f"exit {r.returncode}"}
    try:
        return json.loads(r.stdout)
    except Exception as e:
        return {"_error": f"json parse: {e}; out={r.stdout[:200]}"}


def in_nsw(lat, lng):
    try:
        lat, lng = float(lat), float(lng)
    except (TypeError, ValueError):
        return False
    return (NSW["lat_min"] <= lat <= NSW["lat_max"]
            and NSW["lng_min"] <= lng <= NSW["lng_max"])


def verify(place_id):
    """Return a result dict with pass/fail checks for one place id."""
    res = {"place_id": place_id, "checks": {}, "pass": False}
    det = run([GPLACES, "details", place_id])
    if det.get("_error"):
        res["error"] = det["_error"]
        return res
    dname = det.get("displayName") or {}
    res["name"] = dname.get("text") if isinstance(dname, dict) else dname
    res["address"] = det.get("formattedAddress")
    res["businessStatus"] = det.get("businessStatus")
    loc = det.get("location") or {}
    res["lat"] = loc.get("latitude")
    res["lng"] = loc.get("longitude")
    res["website"] = det.get("websiteUri")
    res["maps_url"] = det.get("googleMapsUri")

    operational = res["businessStatus"] == "OPERATIONAL"
    geo_ok = in_nsw(res["lat"], res["lng"])
    res["checks"] = {"operational": operational, "nsw_coords": geo_ok}
    res["pass"] = operational and geo_ok
    return res


def main():
    ap = argparse.ArgumentParser(description="Verify Google Place IDs: OPERATIONAL + inside NSW")
    ap.add_argument("place_ids", nargs="*", help="Google Place IDs to verify")
    ap.add_argument("--file", help="JSON file of records carrying place ids")
    ap.add_argument("--key", default="place_id",
                    help="record field holding the place id (default: place_id)")
    args = ap.parse_args()

    targets = []  # (label, place_id)
    if args.file:
        data = json.loads(open(args.file, encoding="utf-8").read())
        recs = data if isinstance(data, list) else data.get("candidates", data.get("records", []))
        for r in recs:
            pid = r.get(args.key)
            if pid:
                label = r.get("name") or r.get("key") or pid
                targets.append((label, pid))
    for pid in args.place_ids:
        targets.append((pid, pid))
    if not targets:
        print("no place ids given", file=sys.stderr)
        sys.exit(2)

    rows = []
    for label, pid in targets:
        print(f"-- {label} ({pid})", file=sys.stderr)
        res = verify(pid)
        res["label"] = label
        rows.append(res)
        time.sleep(1)  # polite pacing between API calls

    # Pass/fail table (stdout).
    w = max(len(r["label"]) for r in rows)
    print(f"{'CANDIDATE'.ljust(w)}  {'OPERATIONAL':<11}  {'NSW COORDS':<10}  RESULT")
    print("-" * (w + 42))
    npass = 0
    for r in rows:
        if r.get("error"):
            verdict = f"ERROR: {r['error'][:60]}"
            op = geo = "?"
        else:
            op = "yes" if r["checks"]["operational"] else "NO"
            geo = "yes" if r["checks"]["nsw_coords"] else "NO"
            verdict = "PASS" if r["pass"] else "FAIL"
            npass += r["pass"]
        print(f"{r['label'].ljust(w)}  {op:<11}  {geo:<10}  {verdict}")
    print(f"\n{npass}/{len(rows)} passed", file=sys.stderr)


if __name__ == "__main__":
    main()
