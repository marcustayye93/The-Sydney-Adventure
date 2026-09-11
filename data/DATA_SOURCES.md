# DATA_SOURCES.md — The Sydney Adventure

Source ledger: every source used for live/sample data, with access, licence,
verification date, and fragility. Honesty rules: null prices + explanatory
`price_note`; free-entry claims only with official-site confirmation; samples
never pose as live.

## Zone system (NSW, 11 zones)

Lat/lng rectangles, first-match-wins, coarse on purpose. Single source of
truth: `scripts/build-data.py` (`zone_for()`); fetch scripts must import it,
not copy it. Verified 2026-09-12: every zone anchor lands in its own zone.

| Zone | lat range | lng range | Anchor |
|------|-----------|-----------|--------|
| Eastern Suburbs | −33.955 – −33.83 | 151.24 – 151.35 | Bondi 2026 |
| Inner West | −33.95 – −33.83 | 151.05 – 151.20 | Newtown 2042 |
| North Shore & Northern Beaches | −33.845 – −33.55 | 151.05 – 151.35 | Chatswood 2067 |
| Sydney City & South | −34.10 – −33.80 | 151.05 – 151.35 | Sydney 2000 |
| Parramatta & the Hills | −33.95 – −33.55 | 150.65 – 151.05 | Parramatta 2150 |
| Blue Mountains | −33.85 – −33.40 | 150.15 – 150.65 | Katoomba 2780 |
| Central Coast | −33.65 – −33.15 | 151.15 – 151.55 | Gosford 2250 |
| Hunter & Newcastle | −33.15 – −31.80 | 150.60 – 152.20 | Newcastle 2300 |
| Illawarra & South Coast | −35.90 – −34.20 | 149.90 – 150.90 | Wollongong 2500 |
| North Coast & Byron | −31.80 – −28.10 | 152.60 – 153.70 | Byron Bay 2481 |
| Snowy, High Country & Outback | −37.60 – −28.10 | 140.90 – 153.70 | Jindabyne 2627 (+ Broken Hill 2880) |

NSW validation bounds: lat −37.6 – −28.1, lng 140.9 – 153.7. Unmatched
coordinates inside NSW fall to the catch-all; outside NSW → "New South Wales"
is never assigned — records with coords outside bounds fail verification.

## Verification layer

- Google Places (`custom.google-places` credential; `~/workspace/skills/google-places/bin/gplaces`):
  every seeded venue must be `businessStatus: OPERATIONAL` with valid NSW
  coordinates before it goes live. `CLOSED_TEMPORARILY` or missing = excluded.

## Candidate sources (→ `data/candidates.json`, `status: "proposed"` only)

- Ticketmaster Discovery API (`/opt/hatch/bin/ticketmaster`): NSW gigs/theatre/comedy.
  Search country-wide, filter `stateCode == NSW` client-side (city= is unreliable).
  Exclude 18+ and gambling-adjacent (racedays, casinos).
- Eventbrite: undocumented `POST https://www.eventbriteapi.com/v3/destination/search/`
  (the endpoint eventbrite.com's own frontend uses; the documented
  `GET /v3/events/search/` has been dead since Feb 2020). Publishes no
  venue/coords/price — candidates carry honest nulls. Query terms: music,
  food, comedy, workshop, market. Auth: `custom.eventbrite` via `eb-call`.
- The Urban List Sydney: sitemap-based venue leads (robots permit — verify per run).
- WeekendNotes Sydney: article discovery; dates can be imperfect — human
  verification required before promotion.
- City of Sydney What's On: feed status to be confirmed.
- NSW National Parks and Wildlife Service: datasets on data.nsw.gov.au (outdoors category).
- ATDW ATLAS API: key registration status open (ABN/terms unconfirmed).

## Deliberately excluded

Time Out / Concrete Playground (no public API; terms restrict automated reuse),
Ticketek (no public discovery API; partnership-only), LADbible (news publisher,
not a listings source), Eventfinda (owner-excluded).

## Postcodes

**Resolved 2026-09-12** (this overturns the QLD finding): a free,
community-collated AU postcode dataset exists —
`matthewproctor/australianpostcodes` (GitHub, actively maintained, push Sep
2026; columns `postcode, locality, state, long, lat`, 18,560 rows). Build-time
script `scripts/build-data.py --postcodes` extracts the 923 NSW postcodes to
a compact 63 KB `data/postcodes.json`: centroid = median of locality
coordinates, label = nearest locality, with geocoder-verified overrides for
anchor postcodes (the community data has Broken Hill 2880 ~180 km off and
skewed rural centroids). Lookup is client-side from the bundled file; user
input never leaves the device.
**Licence caveat:** that repo carries no LICENSE file (GitHub API: null); a
downstream repackaging labels the data CC0, and AusPost's own free offering
forbids extraction. Treat as community public-domain — low risk for a static
lookup table, but flagged for Marcus given the ad-revenue model.
