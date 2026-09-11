# The Sydney Adventure — scripts

Pipeline tooling for the NSW going-out guide. All scripts are stdlib-only
Python 3.

## build-data.py

Single source of truth for the 11 NSW zone rectangles (`zone_for()`),
the NSW postcode centroid dataset, and public-holiday data. Fetch
scripts must import `zone_for()` from it — never copy the zone table.

## fetch-listings.py — discovery adapters (review queue only)

Fetches event/venue candidates from four listing sources and appends
**only** deduplicated `status:"proposed"` records to
`data/candidates.json`. It **never** writes to `data/activities.json` —
promotion is by human hand, one record at a time.

```
python3 scripts/fetch-listings.py --source ticketmaster|eventbrite|urbanlist|cityofsydney|all --since-days 21
python3 scripts/fetch-listings.py --source eventbrite --limit 3     # smoke test
python3 scripts/fetch-listings.py --source all --dry-run            # fetch, don't write
```

Sources:

- **ticketmaster** — Ticketmaster Discovery API via the `ticketmaster` CLI
  (`/opt/hatch/bin/ticketmaster`; no user setup required). Country-wide AU
  searches, client-side `stateCode == NSW` filter (the API's `city=` filter
  is unreliable). Gambling-adjacent racedays/casinos and adult-only false
  positives are excluded. Pricing from `priceRanges` is carried when the
  API publishes it, otherwise honest `null`.
- **eventbrite** — `POST https://www.eventbriteapi.com/v3/destination/search/`
  via the eventbrite skill's `eb-call` CLI (stored `custom.eventbrite`
  credential; auth handled inside the CLI, raw keys never seen). NSW place
  IDs, verified 2026-09-12: Sydney `101932003`, Newcastle `101931395`,
  Wollongong `101932379`. Handles **both** response shapes — older
  `payload.events.results` and current top-level `events.results`
  (pagination at `.pagination.continuation` in both). The endpoint
  publishes no dependable venue coordinates or pricing: candidates carry
  honest nulls; the curator fills them on promotion.
- **urbanlist** — Urban List Sydney (venue leads via sitemap crawl).
  **Status 2026-09-12: DEGRADED.** The research finding that robots.txt
  allows crawling is stale: as of 2026-09-12, `robots.txt` and every
  tried sitemap URL (`/sitemap.xml`, `/sitemap_index.xml`,
  `/sydney/sitemap.xml`, `/wp-sitemap.xml`) return 404, and the old
  `/sydney/` city paths 404 too — the site has been restructured and no
  public sitemap remains. The adapter code is kept (it targets a sitemap
  index and fails gracefully, logging the error without touching the
  queue), but until a public sitemap reappears this source yields
  nothing; Urban List leads stay manual-curation. Re-check the sitemap
  URLs before the weekly cron leans on this source.
- **cityofsydney** — City of Sydney What's On public event sitemap
  (`https://whatson.cityofsydney.nsw.gov.au/api/sitemap.xml`); event
  name/URL/dates where the page publishes them; a human verifies each.

Deliberately excluded (full write-up in `data/DATA_SOURCES.md`): Time
Out, Concrete Playground, Ticketek, LADbible, Eventfinda (per Marcus),
WeekendNotes (no usable sitemap), NSW NPWS datasets (estate boundaries
only, no visitor listings), ATDW ATLAS (distributor API key required —
**not yet obtained; commercial terms unverified — needs Marcus**).

Deduplication: every record is checked against **both**
`data/activities.json` and `data/candidates.json` by normalized name +
normalized URL (UTM params stripped). Re-runs append only genuinely new
items. A machine-readable JSON summary is printed to stdout with
per-source counts.

Weekly cron suggestion (Monday ~09:15 Asia/Singapore, repo root):

```
cd ~/workspace/the-sydney-adventure && python3 scripts/fetch-listings.py --source all --since-days 21
```

## verify-batch.py — Google Places batch verifier (read-only)

Checks candidate venues and prints a pass/fail table. It **never writes
any data file** — it only reports; the human curator decides what to
promote.

```
python3 scripts/verify-batch.py ChIJxxxx ChIJyyyy
python3 scripts/verify-batch.py --file /tmp/stage/regional.json --key place_id
```

For each place ID it verifies via the google-places skill's `gplaces`
CLI (stored `custom.google-places` credential):

1. `businessStatus == OPERATIONAL`
2. coordinates inside NSW bounds (lat −37.6…−28.1, lng 140.9…153.7)

With `--file`, records are read from a JSON array (or
`{"candidates": [...]}`); the record's `name`/`key` fields are shown in
the table when present.

## gh-push-fulltree.py — full-tree GitHub REST push

Pushes local HEAD to `marcustayye93/The-Sydney-Adventure` on GitHub via
the git-database REST API (blobs → tree → commit → ref). SSH/HTTPS git
transport is blocked from this machine, so this is the only push path.
Auth is the `custom.github` surrogate via authd (`allowed_hosts:
api.github.com`); **raw credentials are never printed or persisted**.

```
python3 scripts/gh-push-fulltree.py --dry-run              # read-only reconcile check
python3 scripts/gh-push-fulltree.py --message "Batch N"    # real push
```

Behaviour:

- Reconciles the **full** local tree against the remote `main` tree —
  never assumes which commit was pushed last.
- `--dry-run` prints exactly which paths would be added/modified/deleted
  and exits without writing anything.
- Refuses (exit non-zero, nothing written) if:
  - any local path is under `.github/workflows/` (the credential lacks
    Workflows scope, so those files must be added via the web UI);
  - any remote path changed since the local base commit (missing locally
    or differing blob SHA) — protects Marcus's own web-UI edits from
    being clobbered;
  - the local tree contains a submodule.
- Handles a fresh empty repo (ref `404`/`409` → creates `refs/heads/main`
  with a parent-less commit).
- Non-empty pushes fast-forward `refs/heads/main` (no force).

### Standing rule

**Never run the non-dry-run form until Marcus has reviewed and
explicitly approved the exact batch being pushed.** `--dry-run` is safe
to run any time — it is read-only.

## Credentials required

| Credential | Used by | How supplied |
|---|---|---|
| none | `ticketmaster` CLI | No user setup needed |
| `custom.eventbrite` | `fetch-listings.py --source eventbrite` | Stored connector; `eb-call` CLI applies the surrogate |
| `custom.google-places` | `verify-batch.py` | Stored connector; `gplaces` CLI applies the surrogate |
| `custom.github` | `gh-push-fulltree.py` | Stored connector; surrogate applied in-process |
| ATDW ATLAS distributor key | (not implemented yet) | **Needs Marcus** — registration + commercial terms unverified |

No script accepts a raw key on the command line, in an env var, or in a
file. If any connector returns 401/403, follow that skill's SKILL.md
before asking the user for anything.
