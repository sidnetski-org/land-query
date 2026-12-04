# A free query service on Sid's Cloudflare (T-26, instead of T-126's paid host)

Status: design, measured 2026-12-03 (Sid, written on Opus). Not public: the project's review rule applies before outside users.

## Measured (national index national-2026-11-22, prepare_national.py)
- 2,469,407 parcels, 58 columns; units.parquet 241 MB; as JSON about 1.5 KB a parcel (the largest 40 km tile is 362 MB).
- 2 km cells: 44,826 non-empty, median 6 parcels, 99th percentile 1,449, max 6,428 (about 9.6 MB of JSON).
- 1 km cells: 120,928 non-empty, max 1,839.

## Free-plan limits that decide it (Cloudflare, no card)
- Workers: 10 ms CPU a request; 100,000 requests a day. Static assets: 20,000 files a version, 25 MiB each.
- D1: 500 MB a database, 10 databases, 5 M rows read and 100,000 rows written a day. Loading 2.47 M rows would take
  about 25 days of the write allowance, every month: ruled out.

## What fits for free
Static assets plus a small Worker, no database:
- Cells in a quadtree split until each holds at most ~300 parcels (about 10,000-13,000 files, each well under 1 MB),
  stored as compact JSON; an id index (parcel id and appellation -> cell) in ~1,000 small files.
- `parcel` (by id or appellation): two small file reads, a few ms CPU. Fits.
- `search` with a bounding box: allowed only up to a few cells (~1,500 parcels) per request, filters applied in the
  Worker. Fits within 10 ms only for small areas; larger areas are refused with a clear message and paging by cell.
- Country-wide attribute search ("every parcel with X"): does not fit. The answer points to the downloadable index.
- One build kept, swapped weekly by the laptop publish job (like landquery-data).

## What does not fit, and the paid alternative
Country-wide search and large areas need Workers Paid (US$5 a month, D1 or 30 s CPU) or T-126's host (~US$12).
Both need a card: owner's call (hosting policy: no post-billed services).

## Next
1. Script: units.parquet -> cell files + id index (laptop, part of publish_full.sh), file count and size checks.
2. Worker: MCP over HTTP (`about`, `columns`, `parcel`, `search` with the limits above), same answers as
   service/landquery.py on a test set (compare both on 200 random parcels and 50 boxes).
3. Fresh-eyes review, then public.

## Built 2026-12-03 (service/free/, not deployed)
- build_cells.py: 9,979 cells of at most 700 parcels (largest 0.58 MiB), 12,259 files in all, 4 minutes on the laptop.
- worker/src/index.js: MCP over HTTP; a search reads at most 8 cells. In central Auckland that is a box of about
  600 m across (161 parcels over 500 m2 in it); a 1.2 km box there is refused with a message to use a smaller one.
- test_free.py: the Worker's answers equal landquery.py's on 200 random parcels, appellations and 90 boxes with filters
  (0 differences, two seeds), plus the refusal of a search without a box.
- Local timings: 30-50 ms a request including the file reads. CPU time on Cloudflare (10 ms on the free plan) can only be
  measured once deployed (wrangler tail): first thing to check after the review; if over, lower the cell size or the
  8-cell limit.
- deploy.sh refuses unless LQ_FREE_DEPLOY=yes (set by hand after the review).
Left: the fresh-eyes review; then deploy, measure CPU, add to the weekly publish (site/publish_full.sh).

## Reviewed and changed 5 Dec ([review](../reviews/2026-12-05-free-service-review.md))
- Cells of 170 parcels along a Hilbert curve (about 14,500), found through 40 km index squares (1,730 files); a request reads cells holding at most 1,400 parcels (`max_read`; 1,500 measured 8 ms CPU on Cloudflare), found through 40 km index squares (idx/), not one index of every cell (14 ms to parse). 14,929 files.
- A search never returns the decile, and neither the decile nor the meshblock code can be a condition; `parcel` shows the decile.
- 5 Dec, later: the files are packed (3 cells, 4 x 4 idx squares, 32 prov packs a file) to stay far under the plan's 20,000 a deploy: about 5,850 files on 5 Dec's data, at most 8,000 (`MAX_FILES`); same answers, more bytes fetched a request ([report](../../service/free/REPORT.md)).
- Left: CPU measured on Cloudflare; the rate-limited custom route before it is announced.
