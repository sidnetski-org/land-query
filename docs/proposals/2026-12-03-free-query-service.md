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
