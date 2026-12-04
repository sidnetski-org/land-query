# REPORT: jobs and industry by area, and new dwellings consented, on the area ladder (T-139, T-132) (worker session, 5 Dec 2026)

Branch `worker/20261205-0759`. The goal: T-139's "jobs and industry by area", plus new dwellings consented by area, on
the area ladder. Show them where area figures already show, with source, period and credit once per source.

No network was used. Nothing was fetched, published, deployed or installed. The two Stats NZ files were read from
`/home/worker/data/` only.

## What the files are (read from the metadata and the data)
**Business demography** (`geographic-units-by-industry-and-statistical-area-2000-2026-...-february-2026.csv`, 7.3M rows):
- **Vintage.** The metadata's area list has exactly the **2,395 SA2 2023 codes**. That includes 363700, which the 2026
  boundaries split into 363701 and 363702. So the A codes are SA2 2023, the ladder's own. The names match too, apart
  from macrons.
- **Area codes.** A = SA2, T = district (`T076` Auckland, `T999` outside), R = region, `RTotal` = NZ, and C = Auckland
  local boards (not used: the ladder has no local boards).
- **Reference month.** February of each year, 2000 to 2026. Employees are "a head-count of all salary and wage earners
  for the February reference month".
- **Rounding.** The metadata says only "randomly rounded". The figures show: business units in multiples of 3;
  employees in multiples of 3 below 20, then 5, then 10 or more. The latest year is provisional.
- **Suppression.** None in this file: every cell is a whole number. If a later release has a symbol, the code reads it
  as suppressed (see below).
- **Coverage.** 2,296 SA2s are listed for 2026. The other 99 have no 2026 row: 49 are never listed, and 50 only in
  earlier years. They are inlets, inland water, oceanic areas, islands and forest parks. They get no figure, never an
  assumed 0.
- **Cross-check.** The SA2 totals sum to 2,445,691 employees, against Stats NZ's own NZ total of 2,446,100.

**New dwellings consented by 2023 SA2** (`New dwellings consented by 2023 statistical area 2 (Monthly).csv`):
- April 1990 to October 2026, with every one of the 2,395 SA2s in every month.
- Not rounded: the total equals the sum of its four kinds in every one of the 1,051,405 rows.
- The 2026-boundary file is not used. Its code 363701 is not in the ladder, so passing it by mistake stops the build.

## What was built
### `pipeline/area_stats.py` (new; tests in `pipeline/test_area_stats.py`)
**`fetch SOURCE OUT_DIR`:**
- SOURCE is the release's zip URL, passed by hand each release. Only https addresses on stats.govt.nz are accepted,
  and there is no scraping of the listing page. SOURCE can also be a local .zip or .csv.
- It writes the file and `<file>.json`: the source, sha256, size, fetch time and the zip's members.
- If a file of the same name already exists with other contents, it stops: a release is fetched once.

**`build MB_DIR BUSINESS DWELLINGS OUT_DIR`:**
- MB_DIR is the ladder's `meshblocks.parquet`, used for the SA2 list and SA2 to SA3, district and region. It needs
  **no parcel index**, so it is rebuilt once per Stats NZ release, not per index.
- BUSINESS and DWELLINGS can be the zips as fetched. From the dwellings zip, the 2023-boundary CSV is picked, and
  members are extracted by base name only.
- It writes `area_stats.parquet` into the ladder's out folder, beside `area_figures.parquet`, with the same
  `level, code, name` keys (a test checks every row joins). It also writes `area_stats.json`: sources, sha256 of the
  inputs and the parquet, periods, counts, the cross-check above, and the credits.

**Per area (sa2, sa3, district, region, nz):**
- **Jobs.** Employees and business units in February 2026, and the same for February 2021. The text gives a change in
  percent only from 100 employees up; below that, random rounding swamps it. Then the top three ANZSIC06 divisions by
  employees, in plain words, each with its share of all employees. "Share in the top division" is `top1_share_pct`.
- **New dwellings.** Dwellings consented November 2025 to October 2026, and November 2024 to October 2025. Each period
  is split into houses, townhouses/flats/other units, apartments and retirement village units. The period labels come
  from the file's last month, not from today's date.
- **Per 1,000 dwellings: not given.** The ladder has no dwelling count; it counts parcels, building outlines and
  addresses. This is said in the dwellings credit, and `per_1000_dwellings` is null.

**How rounded and suppressed figures are treated:**
- **SA2, district, region, NZ: Stats NZ's own rounded rows** (A, T, R, `RTotal`). They are never sums of SA2s.
- **SA3: the sum of its SA2s' rounded figures.** Stats NZ publishes no SA3 figures. The sum is marked
  `jobs_basis = "sum of SA2s"`, and the text says "Summed by land-query from N SA2 figures, each rounded by Stats NZ".
  The credit says it too.
- **A suppressed cell** is anything not a whole number. It gives no figure, never a zero:
  - a suppressed SA2 total means that SA2 has no figure, and its SA3 gets no sum;
  - a suppressed division is left out of the ranking and counted in `industries_suppressed`.
- **A division with no row** for an area that has a total counts as 0.
- **An SA2 not listed at all** has no figure, and is left out of the sums above it. It is counted
  (`jobs_sa2s_missing`, `dw_sa2s_missing`), and the text says so for dwellings ("1 SA2 not in Stats NZ's table left
  out").
- **Dwellings.** An SA2 without all 12 months in a period, or with a suppressed cell, has no figure, and neither have
  the areas above it (`dw_sa2s_unknown`). Otherwise sums are exact.

**Vintage check: my call is to stop loudly.** Any A code or dwellings SA2 code that is not one of the ladder's SA2 2023
codes stops the build. The message names the codes and suggests a 2026-boundary file. Nothing is dropped or counted
silently.

**Credits.** One per source, built from the data's own periods:
- "Source: Stats NZ", the release name (for example "At February 2026", "Building consents issued: October 2026") and
  CC BY 4.0 with its link;
- the caveats: rounded, provisional, counted by where the business unit is, and that a consent is not a dwelling built;
- what land-query changed.

### Where they show
- **Area files:** `area_stats.parquet` and `area_stats.json` in the ladder's out folder (see above). `areas.py`'s
  docstring points to them.
- **Map side panel (Area group):**
  - `site/build_map.py` (`LQ_AREA_STATS`) writes `data/area_sa2.json`: each SA2's jobs line and dwellings line, keyed
    by SA2 name (the panel has `sa2_name`), and the two credits once. Two SA2s of one name, or stats files their json
    does not describe, stop the build.
  - `map.js` fetches the file on the first parcel opened. It shows "Jobs in this neighbourhood (Stats NZ, by SA2)" and
    "New dwellings consented in this neighbourhood (Stats NZ, by SA2)", then each source's credit once, only when its
    line shows. All wording comes from `area_stats.py`.
  - Real size: 898 KB, 85 KB gzipped, fetched once.
  - `site/map.html` Sources has a row for the two tables.
- **Map colour layers: none added.** The ladder draws no area measure since review finding 7 (the decile is
  panel-only), so there was nothing cheap to extend. Drawing SA2 figures per parcel would repeat finding 7's problem.
- **Query services** (parcel answers' `area`):
  - `prepare_national.py` checks the stats files before writing anything. Mismatched files stop it; without them it
    warns. It writes `OUT/area_stats.json` (2.9 MB for all SA2s) and `business` / `dwellings` provenance entries.
  - `landquery.py` and `area_text.area_summary` add `jobs` (period, figures, the five years before, top industries,
    basis, `rounded: true`, text), `new_dwellings` (both periods by kind, `per_1000_dwellings: null`, text), the
    sources, and `stats_credits`, which holds each shown source's credit once per answer.
  - The free Worker gives the identical answer. It reads `area_stats/<SA2 code % 32>.json` (about 90 KB each: the whole
    table is too slow to parse on the free plan), with the credits in meta.json and no wording of its own.
  - Both services' `parcel` tool description says so.
  - The host image copies `pipeline/area_stats.py`.
- **Publishing:**
  - `publish_full.sh` passes `LQ_AREA_STATS` (default: the ladder's out folder) to the build and to the live check.
  - `publish_if_changed.sh` gates on `test_area_stats.py` and fingerprints `area_stats.json`.
  - `publish_free_if_changed.sh` fingerprints the stats files and `pipeline/area_stats.py`.
  - `check_live.py` compares the live `area_sa2.json` with the build's, and the sample parcels' lines with
    `area_stats.parquet`.
- **SOURCES.md:** `business` and `dwellings` in the national register, and an "Area stats" section covering the files,
  rounding, vintage and every column's basis. TASKS.md: T-139 progress, with a pointer from T-132.

## How I checked it
- `pipeline/test_area_stats.py`: **13 passed**, on small stand-in CSVs. They cover:
  - suppressed cells (a ".." division, a "C" total, an "S" dwellings cell);
  - an SA2 missing from both tables;
  - the vintage check, both tables and every year of the business table: a 2026 code stops the build;
  - period labels;
  - credits ("Source: Stats NZ", licence link, release names, "not given");
  - SA3 sums against district, region and NZ rows;
  - the 5-year change and its threshold;
  - a missing month;
  - zips, including a member named `../`;
  - fetch: local zip, other hosts refused, a changed release refused;
  - the command line end to end;
  - stale parquet against its json.
- `pipeline/test_areas.py`: **9 passed**, including the new join test. Its district code is looked up padded.
- `site/test_site.py`: **55 passed**. New tests: the file and its credits, the name clash, stale files, the live check
  (pass, a live copy differing, a line differing from the parquet), the fingerprint and gate. `site/test_popup.py`
  (node): the panel lines, each credit once and only with its line, escaping, "constructor" / "__proto__" names, and
  the file not loaded.
- `service/test_service.py`: **67 passed**. New tests: the parcel `area` with jobs and dwellings, each credit once in
  the whole answer, provenance, `about`, no sa2 column gives no figures, re-preparing without stats removes the old
  file, a mismatch stops before writing, build_cells' 32 files equal the table, the free publish fingerprint, and the
  image copies the module. `service/free/test_area_worker.py`: **7 passed**, including Worker = landquery on jobs,
  dwellings, a missing SA2, and dwellings only.
- **Other pipeline tests:** consents 32, conservation 21, finish 3, liquefaction 38, measures 5, national 46, review 55, tsunami 22, walking 5 and zoning 5, all passed; so did free/test_density 4 and test_deploy 6 (all run again after the last change).
- **Real files**, with a stand-in ladder built from the dwellings file's SA2 list and district names (the real
  `meshblocks.parquet` is outside this folder): the build took **18.5 s, peak 0.66 GB**. 2,395 SA2s; 2,296 with jobs
  lines. Samples:
  - **Wellington City (T047):** 164,700 employees in 28,653 units (February 2026); February 2021: 160,000 in 28,794
    (up 3%). Most employees in public administration and safety (25%), professional services (14%), health care
    (10%). 791 dwellings consented November 2025 to October 2026 (houses 214, townhouses etc. 339, apartments 173,
    retirement units 65); 553 the year before.
  - **Kāpiti Coast:** 15,100 employees; 274 dwellings consented (320 the year before).
  - **NZ:** 2,446,100 employees; 40,730 dwellings consented (35,552 the year before).
- `node --check` is clean on `map.js` and the Worker.
- I did not run a full map build or `test_free.py`: both need network, the national index or wrangler.

## For the chief of staff: the first real build (laptop, after this branch is on main)
```sh
cd ~/work/projects/land-query
A=~/work/projects/land-query-areas            # the ladder: mb/ (meshblocks.parquet), nzdep/, out/
mkdir -p "$A/statsnz"
# 1. fetch each release once (or pass the local zips you already have instead of the URL)
.venv/bin/python pipeline/area_stats.py fetch https://www.stats.govt.nz/assets/Uploads/New-Zealand-business-demography-statistics/New-Zealand-business-demography-statistics-At-February-2026/Download-data/geographic-units-by-industry-and-statistical-area-2000-2026-descending-order.zip "$A/statsnz"
.venv/bin/python pipeline/area_stats.py fetch https://www.stats.govt.nz/assets/Uploads/Building-consents-issued/Building-consents-issued-October-2026/Download-data/new-dwellings-consented-by-statistical-area-2-october-2026.zip "$A/statsnz"
# 2. build into the ladder's out folder (~20 s, under 1 GB); prints the counts and the SA2-sum vs NZ cross-check
.venv/bin/python pipeline/area_stats.py build "$A/mb" \
  "$A/statsnz/geographic-units-by-industry-and-statistical-area-2000-2026-descending-order.zip" \
  "$A/statsnz/new-dwellings-consented-by-statistical-area-2-october-2026.zip" "$A/out"
# expect: 2,395 SA2s; 2,296 listed in the jobs table, 99 not; 0 suppressed cells; 2,445,691 vs 2,446,100 employees;
# dwellings November 2025 to October 2026. A "not in the area ladder's SA2 2023 list" error means the wrong file.
# 3. publish as usual: the map and the free service both notice area_stats.json
site/publish_if_changed.sh
```
- **The host** gets them when `LANDQ_AREAS_DIR` is that out folder (rebuild the image: it now copies
  `pipeline/area_stats.py`).
- **Next releases.** The URL and file names change per release: pass the new URL to `fetch`, then `build` with the new
  zips. The next business demography release (February 2027) may move to newer SA2 boundaries. If it does, the build
  stops on the vintage check, and the ladder needs those boundaries first.

## Needs lead
- **The first real build and publish** (the commands above). They need the laptop's `meshblocks.parquet`, the release
  zips (network, or the copies in `~/work/projects/land-query-areas/statsnz-raw`) and a publish. I did none of these.
- **AGENTS.md asks to read the ai-working-practices README at the start**, which is outside content (GitHub). I did not
  read it: no network.
- **Owner's view, before outside use:**
  - Employee counts for small SA2s are rounded and can be single digits; they are shown as Stats NZ gives them, with
    the rounding caveat in the credit.
  - Per 1,000 dwellings would need a dwelling count (Census 2023 dwellings by SA2, also Stats NZ CC BY). This is a
    small follow-up if wanted.
- **Not done:** an area tool in the query services (ask for an SA2, district or region's figures directly). Today the
  figures come with a parcel's answer. The data is ready for one (`area_stats.parquet` has every level), and it would
  suit the professional buyers better.
