# REPORT: terms page (T-138), decile off the map (review finding 7), area files into the query services (T-132) (worker session, 5 Dec 2026)

Branch `worker/20261205-0352`, three commits on top of `98a132b1` (main as handed over). Code and docs only. I had no network, deployed nothing and published nothing.

The brief also repeated the earlier `hazards-prev` goal (national.yml, branch `worker/20261204-2338`). That branch is already in this branch's history (`git merge-base --is-ancestor` passes), and `national.yml` already has the `hazards-prev` upload and download. So I did nothing more on it.

## What changed
1. **Decile off the map (finding 7)**, commit `0ec52684`. The chief of staff's decision was to stop drawing the NZDep decile on the map and keep it in the panel only.
   - In `site/build_map.py`, `nzdep_decile` is removed from `MEASURES`, `FIXED` and `NOTES`. With it go its menu entry, its legend entry, the "Area" menu group (it had no other measure) and its colour file.
   - `RANKS` and its branch in `blend_cells` are gone too. They were added for finding 1 and nothing else used them.
   - The panel keeps the decile, SA2 and town as panel-only fields (`PANEL_ONLY`, in `DETAIL`).
   - Council parcels take the panel's area fields from the national row through a new `fill_from_national`. Before, this was a loop inside `parcels()`.
   - In `site/map.js`, the measures loop no longer skips `nzdep_decile`, because the decile is no longer a measure. `areaItems` is unchanged.
   - Finding 7 is marked FIXED in the review doc. Finding 1's row says it was superseded. The T-132 row in TASKS.md is updated.
2. **Area files into the query services (T-132 "Left")**, commit `c4188442`.
   - `prepare_national.area_files(dir, if_present)` and a new `--areas-if-present` option:
     - both `parcel_areas.parquet` and `areas.json` present: they are joined. The existing checks then refuse files that `areas.json` does not describe (sha256) and files from another index build.
     - neither present: a `warning:` line, and the service is prepared without the area columns.
     - only one present: it stops.
   - Without the option, the folder must hold both files.
   - `service/free/publish_free_if_changed.sh` now runs prepare with `--areas-if-present`. Two existing bugs in it are fixed:
     - under `set -euo pipefail`, the `stat` of a missing area file made the `fp=` assignment end the script with no message;
     - the script now creates its state folder before writing to it.
   - `service/host/start.py` reads a new `LANDQ_AREAS_DIR`. `TAG.txt` now records the release and the area files, so new area files beside the same release get prepared again. If the release is already downloaded, it is not fetched again.
   - **Bug fixed:** `service/host/Dockerfile` did not copy `pipeline/areas.py`. `prepare_national.py` has imported it since the finding 16 fix, so the image's start would have failed on that import. The Dockerfile also has a comment on how to mount the area files.
   - **The decile stays out of search.** Both services already refused it as a condition and left it out of search rows (`NOT_FILTERABLE`, `PARCEL_ONLY`). Nothing new is searchable; a new test checks this through the publish path.
   - Updated: service/README.md, SOURCES.md (meshblocks row), TASKS.md.
3. **Terms of use (T-138)**, commit `32d8d3f9`.
   - `site/terms.html` covers:
     - information only, never advice, and not a substitute for a LIM, title search or survey;
     - no warranty: provided as is, and values are marked published, derived or modelled;
     - liability capped at what was paid, which is nil because nothing is sold, as far as the law allows;
     - land, never people: do not use the data to identify, profile or target people. **This section was not in the brief.** I added it because it follows D-12 and finding 6. Remove it if it is unwanted;
     - credits, which point to the map page's Sources section and footer, the `about` answer, and SOURCES.md, with the ODbL line;
     - service limits, changes, and contact.
   - Links:
     - the map's footer links `terms.html`;
     - `about` has `terms: https://landquery.sidnetski.com/terms.html` (`landquery.TERMS_URL`). The Worker's `about` comes from `meta.json`, which `build_cells.py` writes from `lq.about()`, so it gets this at the next build;
     - **the hosted service had no `GET /`.** It now answers `GET`/`HEAD /` with `server_text.HOME`. That is the free Worker's `HOME` text, now with a "Terms of use:" line, and a test keeps the two identical.
   - Build and publish:
     - `build_map.py` copies `terms.html` beside `index.html`;
     - `publish_full.sh` sends it to Pages, in both the build and `--no-build` paths;
     - `publish_full.sh` **refuses to publish while the page still contains `CONTACT_ADDRESS`**.
   - **Contact address:** the site and services show no email address anywhere; the only contact is the GitHub issues link. So the page has the clearly marked placeholder `CONTACT_ADDRESS`, with an HTML comment saying it must be replaced.

## How I checked it
Python: `/usr/local/lib/claude-worker/venv-landquery/bin/python -m pytest`. All pass:

| Suite | Tests |
| --- | --- |
| `pipeline/` (all) | 183 (`test_areas.py` 8) |
| `service/test_service.py` | 53 |
| `site/test_site.py` | 27 (includes `test_popup.py`) |
| `service/free/test_area_worker.py` (node) | 5 |

- The four files also pass when run directly with `python file.py`, as `publish_full.sh` runs them.
- `node --check` passes on `index.js`, and `bash -n` passes on both publish scripts.
- `service/free/test_free.py` compares against a live or local Worker, so I could not run it here.

I ran each new test against the old code:
- `test_the_nzdep_decile_is_not_drawn_on_the_map_but_reaches_the_panel` and `test_the_decile_is_shown_once_in_the_panel`: fail on the old code, pass now.
- `test_area_files_are_taken_only_as_a_whole_set`, `test_the_free_services_publish_passes_the_area_files_when_present_and_stops_on_bad_ones`, `test_the_hosted_service_prepares_with_the_area_files_when_present` and `test_the_host_image_holds_every_pipeline_module_the_service_imports`: fail on the old code, pass now.
  - The publish test runs the real script in a stand-in checkout: a real `prepare_national.py` and a `deploy.sh` that only records what it was given.
  - It covers five cases: good files are deployed with the area columns; no files are deployed without them, with a warning; files from another index build, a half set, and a parquet file `areas.json` does not describe all fail before deploying.
- `test_the_map_links_the_terms_of_use_and_the_build_and_publish_carry_them`, `test_about_and_get_slash_carry_the_terms_of_use` and `test_the_worker_links_the_terms_from_get_slash_and_about`: fail on the old code, pass now. The Worker test runs `fetch("/")` and `about` in node.
- Guard tests that also passed before, because the protections already existed:
  - `test_the_decile_comes_through_the_publish_path_for_a_parcel_and_never_for_a_search`: decile in `parcel` only, refused as a condition or column, absent from search rows, in both audiences.
  - `test_prepare_on_the_command_line_stops_on_area_files_of_another_index_build`.

## Needs lead
1. **Fill in the contact address before merging to main.** I need an address on the project's domain (landquery.sidnetski.com or sidnetski.com) to replace `CONTACT_ADDRESS` in `site/terms.html`.
   - Until then, `publish_full.sh` stops with a message.
   - Because `publish_if_changed.sh` runs with `set -e`, a merge with the placeholder would stop the nightly map publish and the free-service publish after it.
   - I did not create or invent an address.
2. **Wording of the terms is for the owner.** I am not a lawyer. Please check the "nil liability, as far as the law allows" clause and the "land, never people" use rule I added.
3. **Deploying once merged to main** (I cannot deploy). The nightly `site/publish_if_changed.sh` does all of the following on its own once main changes and the address is in. By hand, on the laptop:
   - **Map and terms:** `site/publish_full.sh`, or `site/publish_full.sh --no-build` for the page alone. Note that `--no-build` copies the new `map.js` and `terms.html`, but not the new `map.html` footer. The decile also stays in the old build's data until a full build. So run a full build: `site/publish_full.sh`.
   - **Free service:** `service/free/publish_free_if_changed.sh --force`. It prepares with `LQ_AREAS_DIR` (default `~/work/projects/land-query-areas/out`), then runs `deploy.sh`'s local and live checks. If the area files were built from an older index than `LQ_NATIONAL`, it now stops with "rebuild them (pipeline/areas.py)". `publish_full.sh` rebuilds them when the index is newer.
   - **Hosted service** (not running anywhere; T-126 waits for the owner): `docker build -f service/host/Dockerfile -t land-query .`, then `docker run -p 8000:8000 -e LANDQ_ALLOWED_HOSTS=… -v /path/to/areas/out:/data/areas:ro -e LANDQ_AREAS_DIR=/data/areas land-query`.
4. **Found, not changed (outside the brief):** `site/publish_if_changed.sh` builds its `fp=` line the same way the free script did. If `parcel_tsunami.parquet` is missing (the last `stat`), the script exits silently under `set -e`. The fix is the same `|| true`.
5. **Still open:** area-ladder findings 6 (owner's question), 8 (credit link and change notice) and 9.
6. **Practices README/CHANGELOG** (AGENTS.md) not checked: no network.
