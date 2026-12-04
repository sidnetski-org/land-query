# REPORT: condition search by district or region, and CSV export (T-136 step 2) (worker session, 5 Dec 2026)

Branch `worker/20261205-0946`. The goal (proposal `docs/proposals/2026-12-04-first-paying-customer.md`, "Smallest
sellable version", step 2): search parcels in a district or region by conditions, and download the list with sources,
dates and notices. Code only, on what the national index already has.

No network was used. Nothing was fetched, published, deployed or installed.

**The real national results are not on this machine.** `~/work/projects/land-query-national` (LQ_NATIONAL) and the
free service's prepared results do not exist here. The timings below come from a 2.47M-parcel stand-in with the real
column schema (see "Timings"). The lead asked for timings on the real national results; that run is listed under
"Needs lead".

## What changed

### 1. Scope: `search(district=…, region=…)`
- **Where the codes come from.** `pipeline/areas.py` already writes each parcel's 2023 district and region (`ta2023`,
  `ta_name`, `regc2023`, `region_name`) into `parcel_areas.parquet`. `prepare_national.py` now joins them into
  `units.parquet` beside the area columns, but only when the area files have all four.
- **Scope only.** `landquery.py` keeps these four columns out of `all_columns`, `columns`, `describe_columns`, `about`,
  search and parcel rows, and conditions. So:
  - current callers get the same answers as before;
  - the free Worker's build (`build_cells.py` reads `lq.columns`) gets no new columns, and a test checks this.
  - Districts already have a served column, `territorial_authority` (the official boundary, then addresses and
    localities), and its meaning is unchanged.
- **Matching.** `district` or `region` (one, not both) must exactly match the ladder's code (`"047"`) or name
  (`"Kāpiti Coast District"`). The meshblock holding the parcel's point decides. The scope can be combined with `bbox`
  and `where`; all of them must hold.
- **Refusals:**
  - An unknown name is refused with up to 5 close matches. For suggestions only, macrons and case are set aside, so
    `"Kapiti"` suggests `"Kāpiti Coast District" (047)`.
  - A name from the other level is refused with a pointer: "'Wellington Region' is a region of the area ladder, not a
    district: give it as region".
  - Results without the ladder (older area files, no area files, a council's results) get a clear message pointing to
    `prepare_national.py INDEX OUT AREAS_DIR` and to `territorial_authority`.
- **The answer.** A scoped search's answer has `scope: {level, code, name, source: "meshblocks"}`. An unscoped answer
  has no new key.
- **Limits.** Every existing limit applies unchanged: rows per call, offset cap, one query at a time, the
  `QUERY_SECONDS` deadline, condition and `in` limits, and the 20 km bbox. The box and condition checks moved into a
  shared `_where`, used by both search and export, with the same messages in the same order.
- **Ladder lookup.** The list of districts and regions is read once, on the first scoped call (0.07–0.09 s at 2.47M
  parcels), under the lock and deadline like every query.

### 2. Export: `service/export.py`
There are three entry points:
- **Function:** `export.export(lq, columns, where, district, region, bbox, offset)`;
- **MCP tool:** `export`;
- **CLI:** `cd service && python -m export RESULTS OUT.csv --columns … [--district … | --region …] [--where JSON]
  [--bbox …] [--offset N]`. It writes `OUT.csv` and `OUT.csv.txt`, each written to a temporary file and then renamed.

**CSV** (RFC 4180, UTF-8):
- `unit_id, appellation, block_id`, then the chosen columns (required, at most 60), ordered by `unit_id`;
- an empty cell means unknown;
- lists and objects are JSON with sorted keys;
- whole-number floats print as integers.

**Sidecar** (plain text):
- the rows it holds and the total, and the next offset if there is more;
- the CSV's sha256 (ties the pair together);
- the query as canonical JSON;
- the scope (level, name, code, how it is decided);
- the data's build (RUN.txt, index built date and commit);
- **Notices:**
  - always: "Information only, not advice; check the district plan and the title" with the estimates/no-warranty
    words and the terms URL;
  - always: what an empty value means;
  - for the columns chosen only: the map's caveats for zoning, flood and coastal areas, tsunami, liquefaction,
    conservation land and DOC tracks. The tracks caveat includes the date the data was acquired and "may now be out
    of date", which DOC's licence asks for.
- **Columns:** kind, meaning, sources and fit for each column;
- **Sources:** short name, licence and the fetch dates of the tiles the rows come from. For the hazard and DOC
  sources, each council or DOC source that has parcels in those tiles, with its own licence;
- **Credits (each once):** LINZ once for all LINZ sources, Stats NZ once for districts and meshblocks, each council
  or DOC credit once.

**Public rules in both audiences**, even internal:
- only licence-cleared columns that are served publicly;
- `PUBLIC_EXCLUDE` columns (title references, title types) are refused by name;
- no condition on a withheld or never-public column;
- the decile and the meshblock code are refused as a column ("never in a search or an export") and as a condition
  (landquery's existing refusal);
- no personal data: titles never reach `units.parquet`, and owner fields are not in the index.

**Cap: 5,000 rows a file; 1,000 with more than 20 columns or any note column.**
- **Why 5,000:** a district screen with a couple of conditions is hundreds to a few thousand parcels (Kāpiti Coast
  holds about 25,000 in all). 5,000 rows of about 10 columns is about 0.5 MB of CSV, made in about 0.25 s at
  national scale. That fits one MCP answer and stops a single file from being a copy of a region.
- **Why 1,000 for notes:** note columns run to 300+ characters each. On the stand-in, 5,000 rows with the four notes
  made 6.5 MB; 1,000 rows make about 1.3 MB.
- **Larger results:** they come in parts, with `offset` set to `next_offset`, up to the existing `MAX_OFFSET`
  (100,000).
- **A bigger export** (a whole region, more than 100,000 parcels) should not go through the service. It would be a
  bulk extract from the national index release, made by the owner offline with the same column rules and sidecar
  (`export.sidecar` can be reused), and priced on its own. That needs the owner's yes; it is not built.

**Determinism:** same query, same bytes.
- Rows are ordered by `unit_id`.
- There is no clock or randomness, and the sidecar shows the build's date, not the time of the export.
- JSON is written with sorted keys and fixed number formatting.
- A test checks this two ways: two preparations of the same files served by two services, and the CLI run twice.
  Both give identical CSV and sidecar bytes.

### 3. Docs and board
- `service/README.md`: the `search` scope, the `export` tool and the CLI, and how a bigger export would be done.
- `SOURCES.md`: a note in the `meshblocks` row that district and region are a scope only.
- `TASKS.md`: T-136 step 2 progress.

## Timings (stand-in for the national index)
The stand-in is `units.parquet` with 2,470,000 rows and the 84 columns of a national results folder prepared with
areas, the ladder and all four join files:
- the real schema, taken from the test fixture's real preparation;
- synthetic values, with notes of 300 characters;
- 67 districts and 16 regions, Zipf-sized. The largest district holds 1,106,395 parcels (45%, about twice Auckland's
  share), so it is a stress case; the smallest holds 4,042.
- Two row orders: tile-clustered, as the build writes it, and fully shuffled (the worst case for skipping row groups).
- Run through `LandQuery` with its real limits (DuckDB 2 threads, 1 GB), 5 runs each.

The table gives the median, with the worst of 5 in brackets.

| Call | Tile order | Shuffled |
| --- | --- | --- |
| Service start / first scoped call (ladder read) | 0.05 s / 0.07 s | 0.05 s / 0.09 s |
| Search, smallest district by name, 3 conditions, 10 columns | 0.031 s (0.032) | 0.189 s (0.219) |
| Search, largest district by code, 3 conditions (27,568 matches) | 0.108 s (0.121) | 0.201 s (0.222) |
| Search, largest district, no conditions, all columns (1.1M matches) | 0.137 s (0.169) | 0.619 s (0.658) |
| Search, largest district, offset 100,000 | 0.252 s (0.272) | 0.349 s (0.353) |
| Search, largest region, 3 conditions | 0.105 s (0.107) | 0.202 s (0.212) |
| Unknown district (refused with close matches) | 0.002 s | 0.001 s |
| Export, smallest district, 10 columns, 3 conditions (99 rows) | 0.032 s | 0.165 s |
| Export, largest district, 10 columns, 3 conditions (5,000 rows, 0.53 MB) | 0.153 s (0.161) | 0.251 s (0.262) |
| Export, largest region, 10 columns + 4 notes, 1 condition (1,000 rows by the note cap, 1.30 MB) | 0.159 s (0.180) | 0.215 s (0.223) |
| The same at 5,000 rows, before the note cap (6.52 MB: why the cap) | 0.357 s (0.383) | 0.440 s (0.498) |
| Export, largest district, 21 columns (1,000 rows) | 0.087 s | 0.280 s |

- Peak memory for the whole process: 0.60 GB.
- Every call is at least 15 times inside `QUERY_SECONDS` (10 s).
- Real parcels have more varied values than the stand-in, which affects compression and the cost of the
  `ORDER BY unit_id` sort only a little. Allow up to 2x.

## How it was checked
Every suite used `/usr/local/lib/claude-worker/venv-landquery/bin/python`, run from the file's own folder.

| Suite | Result |
| --- | --- |
| `service/test_service.py` | 79 ok (9 new); 6 skipped as before (they need `LANDQ_RESULTS`, the district workflow's) |
| `service/free/test_area_worker.py` | 7 ok |
| `service/free/test_density.py` | 4 ok |
| `service/free/test_deploy.py` | 6 ok |
| `site/test_site.py` | 64 ok |
| `site/test_popup.py` | 11 ok |
| `site/test_walk_refresh.py` | 10 ok |
| `pipeline/test_tsunami.py`, `test_liquefaction.py`, `test_areas.py` (they use `prepare_national.py` or the ladder) | 22, 38 and 9 ok |

`service/free/test_free.py` was not run: it needs `wrangler dev` and the real national results.

The 9 new tests in `service/test_service.py` cover the lead's list:
- `test_search_takes_a_district_or_region_of_the_ladder_by_name_or_code`:
  - name and code, for both levels and both audiences;
  - combined with a bbox and conditions;
  - both levels at once refused, bad value types refused;
  - the scope columns are never served, a condition or a row column;
  - an unscoped search's rows are the same as before.
- `test_an_unknown_district_or_region_is_refused_with_the_closest_names`:
  - without macrons, lower case, or part of a name: the right name is suggested;
  - nothing close: examples are given;
  - a name of the other level: refused with a pointer;
  - results without the ladder: the clear message.
- `test_the_export_writes_the_rows_and_a_sidecar_with_sources_credits_and_notices`: the notice, the empty-value line,
  caveats only for the chosen groups, scope, build, sha256, every column described, each credit once.
- `test_export_credits_each_hazard_and_doc_source_once_with_the_maps_caveats`:
  - on the real tsunami, liquefaction, conservation and tracks pipeline steps' fixtures;
  - each caveat once, and the caveats equal `liquefaction.CAVEAT`, `conservation.CAVEAT` and `tracks.CAVEAT`;
  - each council and DOC credit once, with each source's own licence;
  - notes in one cell each;
  - the note-column cap.
- `test_export_refuses_the_decile_meshblock_withheld_and_never_public_columns`:
  - the decile and meshblock as a condition (`=`, `in`, `not_null`) and as a column;
  - an uncleared column refused as a column and as a condition, even for the internal audience;
  - `PUBLIC_EXCLUDE` columns;
  - bad column lists.
- `test_export_rows_are_capped_and_come_in_parts`: the cap, `next_offset`, the sidecar's row range, both caps, bad
  offsets.
- `test_the_same_export_gives_the_same_bytes`: two preparations and the CLI twice give identical bytes; the CLI refuses
  the decile and suggests names.
- `test_the_mcp_server_offers_export_and_the_scoped_search`: the tool list and descriptions, the scoped search, error
  messages through `_call`, and no `scope` key for current callers.
- `test_the_free_workers_files_do_not_take_the_scope_columns`: `build_cells.main` writes no scope column into
  `meta.json` or the cells.

Commands:
```bash
P=/usr/local/lib/claude-worker/venv-landquery/bin/python
(cd service && $P test_service.py)
for f in service/free/test_area_worker.py service/free/test_density.py service/free/test_deploy.py \
         site/test_site.py site/test_popup.py site/test_walk_refresh.py \
         pipeline/test_tsunami.py pipeline/test_liquefaction.py pipeline/test_areas.py; do (cd $(dirname $f) && $P $(basename $f)); done
# timings: scope_standin.py builds the 2.47M stand-in (about 1 min each), scope_timings.py times a results folder
$P service/perf/scope_standin.py /tmp/t136/bench/tile tile && $P service/perf/scope_timings.py /tmp/t136/bench/tile
$P service/perf/scope_standin.py /tmp/t136/bench/random random && $P service/perf/scope_timings.py /tmp/t136/bench/random
```

## Needs lead
- **Timings on the real national results.** They are not on this machine. On the laptop, after a free publish has
  prepared the results with the area files (`$HOME/work/projects/land-query-free-results` or the host's results):
  `python service/perf/scope_timings.py RESULTS`. The script works on real results as they are; it picks the
  largest and smallest district and the largest region itself. Also check that the real `parcel_areas.parquet` holds `ta2023`, `ta_name`, `regc2023`
  and `region_name`. `areas.py` writes all `MB_FIELDS`, so it should, and without them the scope says so plainly.
- **The live services pick this up only after a re-prepare.** The next `prepare_national.py` run with the area files
  joins the scope columns. Until then, scoped calls get the "prepared without the area ladder" message. The free
  Worker is unchanged: it has no scope or export by design, and its build reads no new columns.
- **Owner questions:**
  - Is 5,000 rows / 1,000 with notes the right cap for a paid file?
  - Is a sidecar (rather than a header block inside the CSV) acceptable? A sidecar keeps the CSV clean for Excel and
    pandas, but the notices can be separated from the data. The CLI writes both files together and the sidecar
    carries the CSV's sha256.
  - A bulk-extract route for whole regions (not built).
  - Payment and outreach, as the proposal's step 3.
- **Not done:** no export in the free Worker, no zip bundle of CSV plus sidecar, no UTF-8 BOM. Excel on Windows can
  show macrons wrongly without a BOM; adding one is a one-line choice for the owner.
