# Report: T-132 step 2b, area figures in the map panel and the query services (worker session, 4 Dec 2026)

Branch `worker/20261204-1447`. Nothing pushed or deployed.

## What I did (commits)

- `6a59e81` **Map panel** (`site/map.js` only). When you select a parcel, the panel now opens with an **Area** group: Neighbourhood (Stats NZ SA2), Town (Stats NZ urban or rural area), District, and Deprivation (NZDep2023) "N of 10". Under the decile is one plain line, for example "Decile 9 of 10: among the 20% most deprived areas in New Zealand. It describes the area's people as a whole, never this parcel or who owns or lives on it." Then the credit: Stats NZ (CC BY 4.0) and NZDep2023 from the University of Otago (CC BY 4.0).
  - Everything comes from panel data the build already writes (`sa2_name`, `urban_rural_name`, `nzdep_decile`, `territorial_authority`). **`build_map.py` is not changed**, so the next build is not cold.
  - The decile no longer shows a second time among the measures.
  - A parcel with no area values gets no Area group.
- `d9cd35b` **Query services' parcel answer.**
  - New `service/area_text.py` holds the wording and builds `area_summary`.
  - `LandQuery.parcel` adds `area` to each row: `sa2`, `town`, `district`, `nzdep_decile`, `nzdep_meaning`, `sources`, `licence`, `credit`.
  - The response's `sources` carries the two new sources, `meshblocks` (Stats NZ) and `nzdep` (University of Otago), with their licence and provenance. `about` names both in `dataset` and `licence_note`.
  - `prepare_national.py INDEX OUT [AREAS_DIR]` joins `pipeline/areas.py`'s `parcel_areas.parquet` by parcel id. It adds five columns (`mb2023`, `sa2_2023`, `sa2_name`, `urban_rural_name`, `nzdep_decile`) plus the `meshblocks` and `nzdep` provenance. It refuses area files that list a parcel twice, and copes with area files built without NZDep.
  - `catalogue.py` and SOURCES.md register the two sources and the five columns. SOURCES.md's outdated "Not yet in ... the map" line is corrected.
  - The free Worker gives the same `area`. Its wording comes from `meta.json`, which `build_cells.py` fills from `area_text.meta()`, so the Worker has no wording of its own to drift. With a `meta.json` from an older build it answers as before.
  - The `parcel` tool descriptions (server.py and the Worker) and service/README.md mention `area`.
- `c9600d4` Board: T-132 step 2b recorded in TASKS.md.

## Test results

- **Ran here and passed:**
  - `python3 site/test_popup.py`, 6 tests. They run map.js's real area code in node and check the decile wording and credit match `area_text.py` for deciles 0 to 11 and odd inputs; also escaping, missing values, and the decile showing once.
  - `python3 service/free/test_area_worker.py`, 3 tests. They run the real Worker's `Service.parcel` in node over hand-made asset files and check `area` equals `area_text.area_summary`, including the sources, an unplaced parcel, partial columns and an old `meta.json`.
  - `node --check` on map.js and index.js.
  - The catalogue reads the new SOURCES.md rows: both sources cleared, every new column described.
- **Written but not run here:**
  - New tests in `service/test_service.py`: the area answer end to end through `prepare_national.py`, its sources and licence note, partial columns, no area files, area files without NZDep, a duplicate parcel refused, and the Worker test again.
  - `site/test_site.py`, which now also runs `test_popup.py`.
  - This machine has no duckdb, pandas, shapely, pyarrow, mcp or pytest, and there is no network to install them. CI (`national.yml`) runs `test_service.py`. Please run both suites before merging (one line each below).

## What is left

- The real service data does not have the area columns yet. The hosted service (`service/host/start.py`) and the free service prepare without area files, so they answer exactly as before until someone runs `prepare_national.py` with `AREAS_DIR` (the laptop's T-132 output), or the area columns go into the published index.
- The map needs **no new build data** for this step. Note: the panel shows the district from the index's `territorial_authority`, not Stats NZ's `ta_name` (they agree on 99.98% of parcels). Adding `ta_name` would mean changing `AREA_COLS` in build_map.py, which makes the next build cold, so I didn't.
- I haven't looked at the panel in a browser. The tests cover the HTML it produces, not its look.
- T-132 step 3, the fresh-eyes review before outside use, is still to do.

## Needs from chief of staff

- Run `python3 service/test_service.py` and `python3 site/test_site.py` in an environment with the pipeline's packages (not available here).
- Decide where the area files come from for the services: run `prepare_national.py … AREAS_DIR` on the laptop for the free service, or put the area columns into the published index for the host.
- Deploy the map (map.js) after review. I have deployed nothing.

## Suggested next goal

T-132 step 3, the fresh-eyes review of the area ladder, the panel and the `area` answer. Then get the area files into the free service's data, so a professional can query SA2 and decile per parcel. That opens T-137's "search by conditions" on area figures.
