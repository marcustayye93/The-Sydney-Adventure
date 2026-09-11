# The Sydney Adventure

A going-out guide for New South Wales: gigs, bars, restaurants, galleries,
hikes, markets and more — for adults, every Friday and weekend. Static PWA,
no build step, hosted on GitHub Pages.

**Status: pre-launch.** Nothing here has been pushed yet; the repo itself is
being created by the owner. Do not publish any batch until it has been
reviewed and explicitly approved.

## Layout

- `index.html` — the whole app shell (Find / Saved / Plan tabs, dialogs)
- `css/styles.css` — adult editorial design system (Oswald + Inter, harbour-blue accent, sharp 2px corners)
- `js/app.js` — single IIFE, vanilla JS, no dependencies
- `data/activities.json` — the shipped table: verified live listings + labelled samples
- `data/candidates.json` — the human review queue (`status: "proposed"` only); discoveries never auto-publish
- `data/holidays.json` — NSW public holidays (powers the banner)
- `data/postcodes.json` — postcode centroids (pending a verifiable source; empty for now)
- `data/DATA_SOURCES.md` — source ledger: licences, verification dates, fragility
- `scripts/fetch-listings.py` — discovery adapters → candidates queue (never writes `activities.json`)
- `scripts/verify-batch.py` — Google Places verification for seed batches

## Data schema

Each activity record (19 fields):

`id, name, description, suburb, region, zone, category, indoor, price_aud,
price_note, duration, booking_url, booking_required, lat, lng,
source {label, url}, live, holiday_only, interests []`

Categories: `food-drink`, `live`, `arts-culture`, `outdoors`, `water`,
`markets`, `experiences`. No age fields anywhere in this project — there is
no family framing.

`price_aud` is `0` (confirmed free) or `null` (unknown — never invented);
`price_note` always explains it. Dated events additionally carry
`date_start`, `date_end` (`YYYY-MM-DD`) and `time_note` (display string).

## Rules for adding an activity

1. Every field filled; unique slug `id`; one of 7 categories; 1–2 interests.
2. `live: true` only after Google Places confirms `OPERATIONAL` with valid NSW coordinates.
3. Every live record has an outbound link (`booking_url` or `source.url`).
4. Free-entry claims only with official-site confirmation.
5. Samples ship `live: false` and are labelled "Sample listing" — never pose as live.
6. Never invent venues, prices, hours, or business details. If it isn't verified, it doesn't ship as live.

## Behaviour notes

- Postcode is **never stored**: entered per visit in the filter bar, held in
  memory for the session only, used purely for drive-time estimates.
- No preset interests: the user picks their own (Settings) or none; with none
  set, recommendations degrade to editorial order and the Recommended row hides.
- Recommended = interest overlap ∩ travel-bucket proximity gate, live only, capped at 12. Static title.
- Weekend planner builds Fri–Sun blocks; share links are `#plan=<base64url>`, clipboard-only.
- Times are Australia/Sydney; dates parsed at local noon (DST-safe).

## Pushing

Plain `git push` does not work from the build machine. Pushes go through the
GitHub REST API (git-database: blobs → tree → commit → ref) with the
`custom.github` credential — see the sibling project's `scripts/gh-push.py`
pattern. Reconcile the FULL local tree against the remote tree before pushing
(never assume `HEAD~1` was the last pushed state). Never push anything under
`.github/workflows/*` (the credential lacks Workflows scope).
