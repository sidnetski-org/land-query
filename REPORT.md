# REPORT: T-132 step 3, fresh-eyes review of the area ladder (worker session, 4 Dec 2026)

Branch `worker/20261204-1458`. Full review: [docs/reviews/2026-12-04-area-ladder-review.md](docs/reviews/2026-12-04-area-ladder-review.md).

## What I did (commits)
- `295b7bc` **areas.py.**
  - A parcel without a point (NaN or infinite `rep_x`/`rep_y`) now stays unplaced. Before, GEOS raised an error and the whole national build stopped.
  - An index with a parcel id twice is now refused. Before, one duplicate counted that parcel four times in its meshblock and every area above it.
  - `areas.json` now records the index build it came from (`index_built`, `index_commit`) and is written whole.
- `a858ef9` **prepare_national.py.** It refuses area files from another index build. It prints how many index parcels the files lack and records that count in the `meshblocks` provenance. Before, stale area files were joined with no check.
- `5e3bdbc` **build_map.py.** When the map is zoomed out, a blended cell now takes the NZDep decile covering most of its area. Before, it drew an area-weighted mean: decile 2 and decile 9 areas came out as about 6. That broke the "never averaged" rule on the live map. The decile layer's data changes at the next map build.
- `f318df6` **Docs.** The review document, the SOURCES.md "Area ladder" note, the T-132 board entry, and an area_text.py docstring that named a test file that doesn't exist.

## Test results
I ran the tests with `/usr/local/lib/claude-worker/venv-landquery/bin/python -m pytest`:

| Test file | Passed | New tests |
| --- | --- | --- |
| `pipeline/test_areas.py` | 6 | 3 |
| `service/test_service.py` | 42 | 1 |
| `site/test_site.py` | 22 | 1 |

Each new test fails on the code from before its fix.

## What is left (open findings 6 to 16 in the review)
- **6, serious, owner's call.** The query service lets anyone search and filter parcels by `nzdep_decile`, so it can list addresses by how deprived their neighbours are. I suggest the decile is shown in the parcel answer only, not as a search condition. Decide before outside use.
- **7.** The map colours each parcel by its area's decile. Consider drawing it by area outline instead, or showing it only in the panel.
- **8.** The credit has no licence link and doesn't say the decile was placed on parcels by land-query. Stats NZ's and Otago's requested wording needs checking on their pages; I had no network.
- **9 to 11, wording.**
  - The "10% of areas" phrasing needs checking against the NZDep manual.
  - The decile belongs to the parcel's SA1, but the panel shows it right after the SA2.
  - The district comes from the index while the SA2 and town come from the meshblock.
- **12.** The map build joins `LQ_AREAS` with no staleness or duplicate check. I left it alone because it touches the nightly publish.
- **13 to 16, minor.**
  - Points on a shared edge are settled by file order, not meshblock code.
  - `land_m2` includes road and water parcels.
  - The three copies treat a decile outside 1 to 10 differently.
  - The output files are each written whole, but not together as a set.
- Not done: AGENTS.md says to read the ai-working-practices README on GitHub. With no network I couldn't, and followed the local files.

## Needs from chief of staff
- An owner decision on finding 6 (searching or filtering by deprivation decile) before the area columns go to outside users.
- A check of Stats NZ's and Otago's attribution wording online (finding 8) and the NZDep manual's decile definition (finding 9).
- An OK to add the area-file check to `site/build_map.py` (finding 12), since it touches the nightly publish.

## Suggested next goal
Settle findings 6 to 8 with the owner, then put the area files into the query service's data (prepare with `AREAS_DIR` after rebuilding them so `areas.json` names the index build) and serve it to the first professional users.
