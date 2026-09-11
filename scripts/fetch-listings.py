#!/usr/bin/env python3
"""The Sydney Adventure — discovery adapters (review queue only).

Fetches event/venue candidates from listing sources and appends them ONLY
to data/candidates.json, the HUMAN REVIEW QUEUE. NOTHING here ever writes
to data/activities.json: promotion is by human hand, one record at a time.

Sources:
  ticketmaster   Ticketmaster Discovery API via the `ticketmaster` CLI
                 (/opt/hatch/bin/ticketmaster, no user setup needed).
                 Country-wide AU searches (city= is unreliable), keep
                 client-side stateCode == NSW. Gambling-adjacent
                 racedays/casinos and adult-only false positives excluded.
  eventbrite     POST https://www.eventbriteapi.com/v3/destination/search/
                 via the eventbrite skill's `eb-call` CLI. NSW place IDs
                 (verified 2026-09-12): Sydney 101932003, Newcastle
                 101931395, Wollongong 101932379. Supports BOTH response
                 shapes: older payload.events.results and current
                 top-level events.results (pagination at the same level's
                 .pagination.continuation). The endpoint publishes NO
                 dependable venue coordinates or pricing — candidates
                 carry honest nulls; the curator fills them on promotion.
  urbanlist      Urban List Sydney — robots.txt explicitly allows crawling
                 and it publishes per-city sitemaps. Guide/listing pages
                 become VENUE LEADS (name + URL + address/coords where the
                 page publishes them); a human verifies each one.
  cityofsydney   City of Sydney What's On public event sitemap
                 (https://whatson.cityofsydney.nsw.gov.au/api/sitemap.xml).
                 Event name + URL + dates where published; a human
                 verifies each one.

Deliberately excluded (see data/DATA_SOURCES.md):
  Time Out, Concrete Playground, Ticketek, LADbible, Eventfinda,
  WeekendNotes (no usable sitemap), NSW NPWS datasets (estate boundaries
  only, no visitor listings), ATDW ATLAS (distributor key required — not
  yet obtained; see README).

Candidate records carry status "proposed", live=false, and are
deduplicated against BOTH data/activities.json and data/candidates.json
(by normalized name + URL), so re-runs only append genuinely new items.
Every live-bound field the source does not publish stays null with an
honest price_note ("see official site").

Usage:
    python3 scripts/fetch-listings.py --source eventbrite --since-days 21
    python3 scripts/fetch-listings.py --source ticketmaster --since-days 21
    python3 scripts/fetch-listings.py --source urbanlist
    python3 scripts/fetch-listings.py --source cityofsydney
    python3 scripts/fetch-listings.py --source all --since-days 21

    python3 scripts/fetch-listings.py --source eventbrite --limit 3   # smoke test
    python3 scripts/fetch-listings.py --source all --dry-run          # fetch, don't write

Stdlib only. Australian English throughout.
"""
from __future__ import annotations

import argparse
import importlib.util as _ilu
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from html import unescape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
QUEUE = DATA / "candidates.json"
ACTIVITIES = DATA / "activities.json"

TODAY = date.today()
UA = {"User-Agent": "TheSydneyAdventure-review-queue/1.0 (+weekly, no auto-publish)"}
PAUSE = 1.2  # polite crawl delay between page fetches (seconds)

CATEGORIES = ("food-drink", "live", "arts-culture", "outdoors", "water",
              "markets", "experiences")


def _load(name, path):
    spec = _ilu.spec_from_file_location(name, path)
    mod = _ilu.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_bd = _load("tsa_build_data", ROOT / "scripts" / "build-data.py")
zone_for = _bd.zone_for

# ---------------------------------------------------------------------------
# Small HTTP helpers
# ---------------------------------------------------------------------------

def fetch_text(url, timeout=45):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        charset = r.headers.get_content_charset() or "utf-8"
        return r.status, r.read().decode(charset, "replace")


def sitemap_locs(xml_text):
    """Extract <loc> URLs from a sitemap/sitemap-index document."""
    return [unescape(m.strip()) for m in re.findall(r"<loc>\s*(.*?)\s*</loc>", xml_text,
                                                    re.S | re.I)]


def og_text(html_text, prop):
    m = re.search(r'<meta[^>]+(?:property|name)=["\']' + re.escape(prop) +
                  r'["\'][^>]+content=["\'](.*?)["\']', html_text, re.I | re.S)
    if not m:
        m = re.search(r'<meta[^>]+content=["\'](.*?)["\'][^>]+(?:property|name)=["\']'
                      + re.escape(prop) + r'["\']', html_text, re.I | re.S)
    return unescape(m.group(1)).strip() if m else ""


def json_ld_blocks(html_text):
    blocks = []
    for m in re.finditer(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)'
                         r'</script>', html_text, re.I | re.S):
        try:
            data = json.loads(m.group(1))
        except Exception:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict):
                blocks.append(item)
                graph = item.get("@graph")
                if isinstance(graph, list):
                    blocks.extend(x for x in graph if isinstance(x, dict))
    return blocks


# ---------------------------------------------------------------------------
# Queue helpers
# ---------------------------------------------------------------------------

def load_json(path):
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def norm_name(s):
    s = unescape(re.sub(r"\s+", " ", (s or "").strip())).lower()
    s = re.sub(r"[^a-z0-9 ]", "", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_url(u):
    if not u:
        return ""
    try:
        p = urllib.parse.urlsplit(u.strip())
        q = urllib.parse.parse_qsl(p.query, keep_blank_values=True)
        q = sorted((k, v) for k, v in q
                   if not k.lower().startswith(("utm_", "fbclid", "gclid", "mc_")))
        return urllib.parse.urlunsplit(
            (p.scheme.lower(), p.netloc.lower().rstrip("/"),
             p.path.rstrip("/") or "/", urllib.parse.urlencode(q), "")).rstrip("/")
    except Exception:
        return u.strip()


class Queue:
    """Deduplicated append-only writer for data/candidates.json."""

    def __init__(self, dry_run=False):
        self.dry_run = dry_run
        self.seen = set()  # (norm_name, norm_url)
        self.records = []
        self.new_count = 0
        existing = load_json(QUEUE)
        if existing:
            recs = existing if isinstance(existing, list) else existing.get("candidates", [])
            self.records = recs if isinstance(recs, list) else []
            for r in self.records:
                self.seen.add((norm_name(r.get("name")), norm_url(r.get("source", {}).get("url"))))
        live = load_json(ACTIVITIES)
        if live:
            for r in (live.get("activities", []) if isinstance(live, dict) else live):
                self.seen.add((norm_name(r.get("name")), norm_url(r.get("source", {}).get("url"))))

    def add(self, rec):
        key = (norm_name(rec.get("name")), norm_url(rec.get("source", {}).get("url")))
        if not key[0] or key in self.seen:
            return False
        self.seen.add(key)
        self.records.append(rec)
        self.new_count += 1
        return True

    def save(self):
        if self.dry_run:
            print(f"[queue] dry-run: would hold {self.new_count} new proposed records "
                  f"({len(self.records)} total), not writing", file=sys.stderr)
            return
        QUEUE.write_text(json.dumps({"candidates": self.records}, indent=2,
                                    ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[queue] wrote {QUEUE} ({len(self.records)} total, "
              f"{self.new_count} new this run)", file=sys.stderr)


_seq = [0]


def base_candidate(source_label, name, url, *, category="experiences",
                   suburb=None, region="New South Wales", lat=None, lng=None,
                   description="", interests=(), date_start=None, date_end=None,
                   time_note="", external_id=""):
    """Build a status:'proposed' candidate with honest nulls everywhere."""
    _seq[0] += 1
    zone = None
    if lat is not None and lng is not None:
        try:
            zone = zone_for(float(lat), float(lng))
        except Exception:
            zone = None
    slug = re.sub(r"[^a-z0-9]+", "-", norm_name(name)).strip("-")[:60] or "untitled"
    rec = {
        "id": f"prop-{slug}-{_seq[0]}",
        "name": name.strip(),
        "description": description.strip() if description else "",
        "suburb": suburb or "",
        "region": region,
        "zone": zone or "",
        "category": category if category in CATEGORIES else "experiences",
        "indoor": None,
        "price_aud": None,
        "price_note": "see official site",
        "duration": None,
        "booking_url": None,
        "booking_required": None,
        "lat": lat,
        "lng": lng,
        "source": {"label": source_label, "url": url},
        "live": False,
        "sample": False,
        "image": None,
        "holiday_only": False,
        "interests": list(interests),
        "status": "proposed",
        "date_start": date_start,
        "date_end": date_end,
        "time_note": time_note,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "external_id": external_id,
    }
    return rec


# ===========================================================================
# Source 1 — Ticketmaster Discovery API (official, via CLI)
# ===========================================================================

TM_CLI = "/opt/hatch/bin/ticketmaster"
TM_KEYWORDS = ["music", "comedy", "theatre", "gig", "festival", "market",
               "exhibition", "wine", "dance"]
# The Discovery API's city= filter is unreliable, so we search country-wide
# AU and keep stateCode == NSW client-side.
TM_GAMBLING_RE = re.compile(r"\brace(day|ing|s)?\b|casino|poker|\btab\b|punters?|"
                            r"greyhound|harness|thoroughbred|bookmaker", re.I)
# Adult-shop/expo misclassifications and explicit erotica are out of scope;
# age-gated 18+ nightlife stays human-curated, not auto-queued.
TM_ADULT_RE = re.compile(r"adult expo|erotic|swingers|strip|brothel|escort|"
                         r"xxx\b|porn|fetish dungeon", re.I)

TM_CATEGORY_MAP = {
    "music": "live", "arts & theatre": "live", "theatre": "live",
    "film": "live", "sports": "experiences", "miscellaneous": "experiences",
    "family": "experiences",
}


def tm_run(args):
    r = subprocess.run([TM_CLI] + args, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"ticketmaster CLI failed: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout)


def fetch_ticketmaster(since_days, limit, log):
    """Country-wide AU search, client-side NSW filter, honest nulls."""
    stats = {"fetched": 0, "nsw_kept": 0, "new": 0, "skipped_dup": 0, "errors": 0}
    start = TODAY.isoformat()
    end = (TODAY + timedelta(days=since_days)).isoformat()
    for kw in TM_KEYWORDS:
        if limit and stats["new"] >= limit:
            break
        try:
            data = tm_run(["search-events", "--keyword", kw, "--country-code", "AU",
                           "--start-date", start, "--end-date", end,
                           "--sort", "date,asc", "--size", "30"])
        except Exception as e:
            stats["errors"] += 1
            log(f"ticketmaster keyword {kw!r}: {e}")
            continue
        for ev in (data.get("_embedded", {}) or {}).get("events", []):
            stats["fetched"] += 1
            venue = ((ev.get("_embedded", {}) or {}).get("venues") or [{}])[0]
            if (venue.get("state") or {}).get("stateCode") != "NSW":
                continue
            stats["nsw_kept"] += 1
            name = ev.get("name", "")
            url = ev.get("url", "")
            if TM_GAMBLING_RE.search(name) or TM_ADULT_RE.search(name):
                continue
            seg = (((ev.get("classifications") or [{}])[0].get("segment") or {})
                   .get("name", "").lower())
            genre = (((ev.get("classifications") or [{}])[0].get("genre") or {})
                     .get("name", "").lower())
            if "food" in genre or "food" in seg:
                category = "food-drink"
            elif "market" in name.lower():
                category = "markets"
            else:
                category = TM_CATEGORY_MAP.get(seg, "experiences")
            ds = (ev.get("dates", {}) or {}).get("start", {})
            city = (venue.get("city") or {}).get("name", "")
            loc = venue.get("location") or {}
            lat = float(loc["latitude"]) if loc.get("latitude") else None
            lng = float(loc["longitude"]) if loc.get("longitude") else None
            pr = (ev.get("priceRanges") or [{}])[0]
            price = pr.get("min")
            rec = base_candidate(
                "Ticketmaster", name, url, category=category,
                suburb=city, region="New South Wales", lat=lat, lng=lng,
                description=(venue.get("name") or "") + (" — " + city if city else ""),
                date_start=ds.get("localDate"), time_note=ds.get("localTime") or "",
                external_id=f"tm-{ev.get('id', '')}")
            if price is not None:
                rec["price_aud"] = round(float(price), 2)
                rec["price_note"] = "from Ticketmaster (check listing)"
            if venue.get("name"):
                rec["venue_hint"] = venue["name"]
            if QUEUE_CTX.add(rec):
                stats["new"] += 1
            else:
                stats["skipped_dup"] += 1
        time.sleep(0.5)
    return stats


# ===========================================================================
# Source 2 — Eventbrite destination/search (via eb-call CLI)
# ===========================================================================

EB_CLI = str(Path.home() / "workspace" / "skills" / "eventbrite" / "bin" / "eb-call")
EB_SEARCH_URL = "https://www.eventbriteapi.com/v3/destination/search/"
# Verified live 2026-09-12 (scraped from Eventbrite SSR pages).
# NOTE: the endpoint rejects numeric place ids (ARGUMENTS_ERROR); pass
# them as STRINGS.
EB_PLACE_IDS = {
    "Sydney": "101932003",
    "Newcastle": "101931395",
    "Wollongong": "101932379",
}
EB_QUERIES = ["music", "comedy", "food", "wine", "art", "markets"]
EB_TAG_CATEGORY = (
    (re.compile(r"music|concert|gig|dj|band|live", re.I), "live"),
    (re.compile(r"food|wine|beer|dining|restaurant|brewery|distillery", re.I), "food-drink"),
    (re.compile(r"art|gallery|museum|exhibit|theatre|theater", re.I), "arts-culture"),
    (re.compile(r"market|flea|stall", re.I), "markets"),
    (re.compile(r"swim|surf|kayak|beach|water", re.I), "water"),
    (re.compile(r"hike|walk|trail|outdoor|nature", re.I), "outdoors"),
)


def eb_call(body):
    r = subprocess.run([EB_CLI, "POST", EB_SEARCH_URL, json.dumps(body)],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"eb-call failed: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout)


def eb_unwrap(payload):
    """Support BOTH response shapes: older payload.events.* and current
    top-level events.* (verified live 2026-09-12)."""
    if not isinstance(payload, dict):
        return [], None
    events = payload.get("events")
    if events is None and isinstance(payload.get("payload"), dict):
        events = payload["payload"].get("events")
    if not isinstance(events, dict):
        return [], None
    return events.get("results", []) or [], \
        (events.get("pagination") or {}).get("continuation")


def fetch_eventbrite(since_days, limit, log):
    stats = {"fetched": 0, "new": 0, "skipped_dup": 0, "errors": 0,
             "skipped_cancelled_online": 0, "skipped_old": 0}
    cutoff = TODAY
    end = TODAY + timedelta(days=since_days)
    for place_name, place_id in EB_PLACE_IDS.items():
        if limit and stats["new"] >= limit:
            break
        for q in EB_QUERIES:
            if limit and stats["new"] >= limit:
                break
            continuation = None
            pages = 0
            while pages < 4:
                if limit and stats["new"] >= limit:
                    break
                pages += 1
                body = {"event_search": {"places": [place_id], "page_size": 50,
                                        "dates": ["future"], "q": q}}
                if continuation:
                    body["event_search"]["continuation"] = continuation
                try:
                    results, continuation = eb_unwrap(eb_call(body))
                except Exception as e:
                    stats["errors"] += 1
                    log(f"eventbrite {place_name} q={q!r}: {e}")
                    break
                for ev in results:
                    stats["fetched"] += 1
                    if ev.get("is_cancelled") or ev.get("is_online_event"):
                        stats["skipped_cancelled_online"] += 1
                        continue
                    # Client-side date window: no server-side range support.
                    ds = (ev.get("start_date") or "")[:10]
                    try:
                        d = datetime.strptime(ds, "%Y-%m-%d").date()
                    except ValueError:
                        continue
                    if d < cutoff or d > end:
                        stats["skipped_old"] += 1
                        continue
                    name = ev.get("name", "")
                    tags = " ".join(t.get("display_name", "") for t in
                                    (ev.get("tags") or []) if isinstance(t, dict))
                    category = "experiences"
                    for rx, cat in EB_TAG_CATEGORY:
                        if rx.search(tags) or rx.search(name):
                            category = cat
                            break
                    locs = ev.get("locations") or []
                    suburb = ""
                    for loc in locs:
                        if isinstance(loc, dict) and loc.get("type") == "neighborhood":
                            suburb = loc.get("name", "")
                            break
                    if not suburb and locs:
                        suburb = locs[-1].get("name", "")
                    rec = base_candidate(
                        "Eventbrite", name, ev.get("url") or ev.get("tickets_url") or "",
                        category=category, suburb=suburb, region="New South Wales",
                        lat=None, lng=None,  # endpoint publishes no dependable coords
                        description=(ev.get("summary") or "")[:400],
                        interests=[t.get("display_name", "") for t in
                                   (ev.get("tags") or [])[:2]
                                   if isinstance(t, dict) and t.get("display_name")],
                        date_start=ds, time_note=ev.get("start_time") or "",
                        external_id=f"eb-{place_id}-{ev.get('eventbrite_event_id', '')}")
                    if QUEUE_CTX.add(rec):
                        stats["new"] += 1
                    else:
                        stats["skipped_dup"] += 1
                if not continuation:
                    break
                time.sleep(0.5)
            time.sleep(0.5)
    return stats


# ===========================================================================
# Source 3 — Urban List Sydney (sitemap crawl, venue leads)
# ===========================================================================

URBANLIST_INDEX = "https://www.urbanlist.com/sitemap.xml"
UL_LISTING_PATH_RE = re.compile(
    r"^/(sydney|new-south-wales)/[^/]+/(eat-drink|drink|food|bars|pubs|cafes|"
    r"restaurants|things-to-do|attractions|markets|music|nightlife|arts|"
    r"culture|outdoors|beaches|adventure)/", re.I)
UL_MAX_PAGES_PER_RUN = 12


def ul_extract(html_text, url):
    """Pull name/address/coords from JSON-LD (LocalBusiness/Event) or OG tags."""
    name, addr, lat, lng = "", "", None, None
    for b in json_ld_blocks(html_text):
        t = str(b.get("@type", ""))
        if not any(k in t for k in ("LocalBusiness", "FoodEstablishment", "Event",
                                    "TouristAttraction", "Place", "Store")):
            continue
        name = name or (b.get("name") or "")
        a = b.get("address")
        if isinstance(a, dict):
            addr = addr or ", ".join(x for x in
                                     (a.get("streetAddress"), a.get("addressLocality"),
                                      a.get("addressRegion"), a.get("postalCode"))
                                     if x)
        elif isinstance(a, str):
            addr = addr or a
        g = b.get("geo")
        if isinstance(g, dict) and g.get("latitude"):
            try:
                lat, lng = float(g["latitude"]), float(g["longitude"])
            except (TypeError, ValueError):
                pass
        if name and (addr or (lat and lng)):
            break
    if not name:
        name = og_text(html_text, "og:title")
    suburb = ""
    if addr:
        parts = [p.strip() for p in addr.split(",")]
        for p in parts:
            if re.search(r"\bNSW\b", p, re.I):
                idx = parts.index(p)
                if idx > 0:
                    suburb = re.sub(r"\s*\d{4}\s*$", "", parts[idx - 1])
                break
    return name, addr, lat, lng, suburb


def fetch_urbanlist(since_days, limit, log):
    stats = {"fetched": 0, "new": 0, "skipped_dup": 0, "errors": 0, "leads": 0}
    try:
        _, index_xml = fetch_text(URBANLIST_INDEX)
    except Exception as e:
        stats["errors"] += 1
        log(f"urbanlist sitemap index: {e}")
        return stats
    submaps = [u for u in sitemap_locs(index_xml)
               if "sydney" in u.lower() or "new-south-wales" in u.lower()]
    if not submaps:
        submaps = sitemap_locs(index_xml)[:6]
    cutoff = (datetime.now(timezone.utc) - timedelta(days=since_days)).date()
    leads = []
    for sm in submaps[:6]:
        try:
            _, xml = fetch_text(sm)
        except Exception as e:
            stats["errors"] += 1
            log(f"urbanlist submap: {e}")
            continue
        for m in re.finditer(r"<url>(.*?)</url>", xml, re.S | re.I):
            block = m.group(1)
            loc_m = re.search(r"<loc>\s*(.*?)\s*</loc>", block, re.S | re.I)
            lm_m = re.search(r"<lastmod>\s*([\d-]+)", block, re.I)
            if not loc_m:
                continue
            url = unescape(loc_m.group(1).strip())
            path = urllib.parse.urlsplit(url).path
            if not UL_LISTING_PATH_RE.search(path):
                continue
            if lm_m:
                try:
                    if datetime.strptime(lm_m.group(1)[:10], "%Y-%m-%d").date() < cutoff:
                        continue
                except ValueError:
                    pass
            leads.append(url)
            if len(leads) >= UL_MAX_PAGES_PER_RUN * 3:
                break
    for url in leads[:UL_MAX_PAGES_PER_RUN]:
        if limit and stats["new"] >= limit:
            break
        try:
            _, html = fetch_text(url)
        except Exception as e:
            stats["errors"] += 1
            log(f"urbanlist page {url[:70]}: {e}")
            continue
        stats["fetched"] += 1
        name, addr, lat, lng, suburb = ul_extract(html, url)
        if not name:
            continue
        stats["leads"] += 1
        desc = f"Venue lead from Urban List Sydney — human to verify. {addr}".strip()
        rec = base_candidate("Urban List Sydney", name, url, category="experiences",
                             suburb=suburb, region="New South Wales", lat=lat, lng=lng,
                             description=desc[:400], external_id=f"ul-{norm_url(url)}")
        if QUEUE_CTX.add(rec):
            stats["new"] += 1
        else:
            stats["skipped_dup"] += 1
        time.sleep(PAUSE)
    return stats


# ===========================================================================
# Source 4 — City of Sydney What's On (public event sitemap)
# ===========================================================================

COS_SITEMAP = "https://whatson.cityofsydney.nsw.gov.au/api/sitemap.xml"
COS_MAX_PAGES_PER_RUN = 15


def cos_extract(html_text, url):
    name, ds, de, tn, suburb = "", None, None, "", ""
    for b in json_ld_blocks(html_text):
        t = str(b.get("@type", ""))
        if "Event" not in t:
            continue
        name = name or (b.get("name") or "")
        ds = (b.get("startDate") or "")[:10] or ds
        de = (b.get("endDate") or "")[:10] or de
        loc = b.get("location")
        if isinstance(loc, dict):
            a = loc.get("address")
            if isinstance(a, dict):
                suburb = suburb or (a.get("addressLocality") or "")
        if name:
            break
    if not name:
        name = og_text(html_text, "og:title")
    return name, ds if ds and re.match(r"\d{4}-\d{2}-\d{2}$", ds) else None, \
        de if de and re.match(r"\d{4}-\d{2}-\d{2}$", de) else None, tn, suburb


def fetch_cityofsydney(since_days, limit, log):
    stats = {"fetched": 0, "new": 0, "skipped_dup": 0, "errors": 0,
             "skipped_out_of_window": 0}
    try:
        _, xml = fetch_text(COS_SITEMAP)
    except Exception as e:
        stats["errors"] += 1
        log(f"cityofsydney sitemap: {e}")
        return stats
    urls = [u for u in sitemap_locs(xml) if "/events" in u or "/whats-on" in u]
    if not urls:
        urls = sitemap_locs(xml)
    end = TODAY + timedelta(days=since_days)
    for url in urls[:COS_MAX_PAGES_PER_RUN]:
        if limit and stats["new"] >= limit:
            break
        try:
            _, html = fetch_text(url)
        except Exception as e:
            stats["errors"] += 1
            log(f"cityofsydney page {url[:70]}: {e}")
            continue
        stats["fetched"] += 1
        name, ds, de, tn, suburb = cos_extract(html, url)
        if not name:
            continue
        if ds:
            try:
                d = datetime.strptime(ds, "%Y-%m-%d").date()
                if d < TODAY or d > end:
                    stats["skipped_out_of_window"] += 1
                    continue
            except ValueError:
                ds = None
        rec = base_candidate("City of Sydney What's On", name, url,
                             category="experiences", suburb=suburb or "Sydney",
                             region="New South Wales", lat=None, lng=None,
                             description="Event lead from City of Sydney What's On — "
                                         "human to verify.",
                             date_start=ds, date_end=de, time_note=tn,
                             external_id=f"cos-{norm_url(url)}")
        if QUEUE_CTX.add(rec):
            stats["new"] += 1
        else:
            stats["skipped_dup"] += 1
        time.sleep(PAUSE)
    return stats


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

QUEUE_CTX = None

SOURCES = {
    "ticketmaster": ("Ticketmaster (country-wide AU, NSW filter)", fetch_ticketmaster),
    "eventbrite": ("Eventbrite (Sydney/Newcastle/Wollongong place IDs)", fetch_eventbrite),
    "urbanlist": ("Urban List Sydney (sitemap venue leads)", fetch_urbanlist),
    "cityofsydney": ("City of Sydney What's On (event sitemap)", fetch_cityofsydney),
}


def main():
    global QUEUE_CTX
    ap = argparse.ArgumentParser(description="Discovery adapters -> data/candidates.json "
                                             "(review queue only; never activities.json)")
    ap.add_argument("--source", required=True,
                    choices=list(SOURCES) + ["all"])
    ap.add_argument("--since-days", type=int, default=21,
                    help="event date window in days (default 21)")
    ap.add_argument("--limit", type=int, default=0,
                    help="cap NEW records per run (0 = no cap; use 3 for smoke tests)")
    ap.add_argument("--dry-run", action="store_true",
                    help="fetch but do not write data/candidates.json")
    args = ap.parse_args()

    def log(msg):
        print(f"[fetch] {msg}", file=sys.stderr)

    QUEUE_CTX = Queue(dry_run=args.dry_run)
    wanted = list(SOURCES) if args.source == "all" else [args.source]
    summary = {"sources": {}, "total_new": 0,
               "queue_total": len(QUEUE_CTX.records), "dry_run": args.dry_run}
    for key in wanted:
        label, fn = SOURCES[key]
        log(f"--- {label} ---")
        try:
            stats = fn(args.since_days, args.limit, log)
            stats["status"] = "ok"
        except Exception as e:  # never let one source kill the run
            stats = {"status": "error", "error": str(e)[:300]}
        summary["sources"][key] = stats
        log(f"{key}: {json.dumps(stats)}")
    QUEUE_CTX.save()
    summary["total_new"] = QUEUE_CTX.new_count
    summary["queue_total"] = len(QUEUE_CTX.records)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
