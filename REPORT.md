# REPORT: tsunami and liquefaction in the query services (worker session, 5 Dec 2026)

Branch `worker/20261205-0507`, on top of `d98092cb` (main after the liquefaction merge). This is code and docs only. I
had no network: nothing was fetched, deployed or published.

The brief also repeated the earlier `hazards-prev` goal (national.yml). That work is already on main
(`national.yml`'s bulk job uploads and downloads `hazards-prev`), so I did nothing more on it. `build_map.py` is not
touched.

## What changed
1. **`build.json` records what it was built from** (`d873e691`). `tsunami.py build` and `liquefaction.py build` now add
   these fields through `keep_last.placed_record`:
   - `index_built` and `index_commit`, from `provenance.json` beside `index.parquet` (the fields `areas.json` uses);
   - `parcels` (the row count) and the parcel file's `sha256`;
   - `sources`: each source used, with its fetch time as `zones.json` / `areas.json` recorded it.
2. **`service/prepare_national.py`** (`7bd79fb8`) takes `--tsunami DIR` and `--liquefaction DIR`, each folder holding
   the parcel file, `build.json` and `zones.json` / `areas.json`.
   - **Optional, like the area files:** with `--tsunami-if-present` / `--liquefaction-if-present`, a folder holding none
     of the three is skipped with a warning. One or two of the three always stops the preparation ("incomplete …
     rebuild them").
   - **Stale or mismatched files are refused** with the `build` command to run. All checks run before anything is
     written. A file is refused when:
     - a parcel id appears twice;
     - its sha256 or row count differs from `build.json`;
     - it was placed with fetches other than the ones the record holds now: a refetch since, or a source failing this
       month;
     - `build.json` names another index build (built or commit);
     - its parcels are not exactly the index's parcels in the districts its sources cover. This check works on any
       `build.json`, including ones written before today (counts only), so the files on the laptop are checked too.
   - **Joining:** the columns are `tsunami_zone`, `tsunami_zone_pct`, `tsunami_zone_note`, `liq_class`, `liq_pct` and
     `liq_note`. A parcel missing from a file gets empty values.
   - **Provenance:** two new entries, `tsunami` and `liquefaction`. Each lists every council source with its URL,
     licence, credit, fetch date and districts (and "as of" where last month's areas were kept). Per 40 km tile, it
     lists the sources whose parcels lie in that tile. It also records the index build the file was placed on.
3. **Catalogue and SOURCES.md:**
   - `NATIONAL_COLUMN_SOURCES` maps the three tsunami columns to `["parcels", "tsunami"]` and the three liquefaction
     columns to `["parcels", "liquefaction"]`.
   - The register rows gained the keys `tsunami` and `liquefaction`. The column keys are kept, so the existing register
     test still holds.
   - The national column table gained six rows. Their meanings are taken from the register text: evacuation zones are
     not risk; the liquefaction caveat; empty means not assessed.
   - The liquefaction row no longer says "map only".
4. **Searching** (`landquery.py`; Worker `a9de79b6`):
   - The classes and shares are ordinary conditions: `liq_class = "Possible"`, `tsunami_zone in ["Red","Orange"]`,
     `liq_pct >= 50`, `is_null`.
   - The notes come back in parcel answers and in search rows, but are never a condition. `NOTE_ONLY` gives the
     message "… is a note to read with each parcel, not a search condition: filter on liq_class".
   - `zone_plan` is left filterable as before. The hazard notes are per-parcel free text with shares in them, so I
     held them back.
   - The free Worker gets the same rule from `meta.json`'s `note_only` (written by `build_cells.py`). A `meta.json`
     without it fails closed, like the other lists.
5. **About:**
   - `dataset` names "council tsunami evacuation zones" and "council liquefaction assessments".
   - A new `credits` field lists each council source with its licence, credit and fetch date.
   - `licence_note` adds each source by name. Wairarapa's zones are CC BY 3.0 NZ, not 4.0, and Tasman gets its exact
     credit.
   - GET / (`server_text.HOME` and the Worker's copy) names the tsunami and liquefaction licences.
6. **Free publish (`publish_free_if_changed.sh`):**
   - The folders come from `LQ_TSUNAMI` / `LQ_LIQUEFACTION`, with the same defaults as `publish_full.sh`.
   - The fingerprint includes the mtimes of each parcel file, its `build.json`, and `zones.json` / `areas.json`.
   - Prepare is called with `--tsunami DIR --tsunami-if-present --liquefaction DIR --liquefaction-if-present`.
7. **Host:**
   - `start.py` reads `LANDQ_TSUNAMI_DIR` and `LANDQ_LIQUEFACTION_DIR`, treated like `LANDQ_AREAS_DIR`.
   - `TAG.txt` includes a hash of each `build.json`, so a new placement prepares again.
   - The Dockerfile comments show the mounts. No new pipeline module is needed in the image.
8. **`site/check_live.py`** (`77dc7521`): each sample parcel's `tsunami_zone`, `tsunami_zone_pct`, `tsunami_zone_note`,
   `liq_class`, `liq_pct` and `liq_note` must equal the values in `LQ_TSUNAMI`'s and `LQ_LIQUEFACTION`'s files. Shares
   may differ by up to 0.05 (the map rounds them); a parcel missing from a file must be empty. This matches the area
   and walking checks. `publish_full.sh` already exports both variables to it.
9. Board T-134, `service/README.md` (the `about` row and a Hazards paragraph).

## How I checked it
Python: `/usr/local/lib/claude-worker/venv-landquery/bin/python -m pytest`. All pass, and each test file also passes run
directly:

| Suite | Tests |
| --- | --- |
| `pipeline/` (all) | 207 (1 new, 1 extended) |
| `service/test_service.py` | 59 (6 new; `run_publish_free` extended) |
| `site/test_site.py` | 34 (1 new) |
| `service/free/test_area_worker.py` | 6 (1 new, in node) |

- **Hazard folders in the tests** are made by the real `tsunami.py` and `liquefaction.py` `fetch` (from made-up areas)
  and `build`, over the test index with districts. They are then prepared and served.
- **Serving, public and internal:**
  - The values come back.
  - Each class and share works as a condition.
  - Four kinds of condition on the notes are refused.
  - The notes come back in search rows.
  - The sources show per tile with licence and credit.
  - `about` gives the credits and the licence note.
  - Column meta: kind, meaning, cleared.
- **Refusals:** each case above, one at a time. An old-style `build.json` passes on its own index and is refused on
  another one.
- **Command line:** joined; empty folder warned and skipped; flag without folder is a usage error; stale file is
  refused with nothing written.
- **Stand-in publish run** (`publish_free_if_changed.sh` as it is, deploy stubbed): both joined; "nothing changed" on a
  rerun; republished after the parcel file is placed again; a refetch not yet placed stops it before deploying;
  without the files it publishes without them, with both warnings.
- **Host:** `start.prepare_release` with both folders, `TAG.txt`, a stale file stops the start.
- **Worker in node:** notes refused with the Python message, classes accepted, fails closed without `note_only`. I also
  ran `build_cells.py` on the hazard fixture: `meta.json` has `note_only` and the credits, and the cells carry the six
  columns.
- **Mutation checks:**
  - With the `NOTE_ONLY` refusal removed, the serving test fails.
  - With the hazard part removed from the publish fingerprint, the republish test fails.
  - The new live-check test fails on the old `check_live.py`.
- `bash -n` on the publish script and `node --check` on the Worker pass.

### Effect on the free Worker's cells (CPU and size limits)
- **Every parcel** gains the six columns. Outside covered districts they are 6 nulls: about +30 bytes a row (+3–5%),
  and about 90 bytes once in each cell's header.
- **Covered districts:** the tsunami note goes on every parcel of a covered district, Outside included. That is
  Wairarapa's three districts, Marlborough, Nelson, Tasman and Christchurch, which together hold most of the effect.
  Those rows gain about +270–300 bytes.
- **Tasman:** parcels assessed for liquefaction gain about another +470 bytes, so about +770 bytes in all.
- **Cell size:** a 170-parcel cell in Tasman grows from about 145 KB to about 270 KB. That is far under the 1 MiB
  `MAX_CELL_BYTES`. File count and the 24 MiB limit are unchanged.
- **CPU, measured in node on the laptop** (synthetic rows, the Worker's scan-and-parse loop, all 1,400 readable rows
  parsed, the worst case):

  | Rows | ms |
  | --- | --- |
  | Before | 1.95 |
  | All-null hazard columns | 1.96 |
  | Tsunami-covered | 2.05 |
  | Tasman, both hazards | 2.56 |

  A real search parses only the rows inside its box, so it costs less. The free plan allows 10 ms, and the earlier
  measurements on Cloudflare were 3–10 ms. So check it after deploying (below).
- **If it is too slow:** keep the note text in `meta.json` per source and send a short reference in each row. The
  tsunami note is the same for every parcel of a region. That needs a matching change in the Worker.

## Needs lead
1. **Deploy (the lead runs it; I cannot):**
   - Merge, then the nightly `site/publish_if_changed.sh` runs `publish_free_if_changed.sh`. Its code fingerprint
     changes, so the free service is rebuilt and redeployed. Or run it now:
     `$HOME/work/projects/land-query/service/free/publish_free_if_changed.sh --force`
   - If the tsunami or liquefaction folders hold a parcel file older than their `zones.json` / `areas.json` (fetched
     but not yet placed), the publish now stops with "placed with other fetches". Run
     `.venv/bin/python pipeline/tsunami.py build $NAT/index.parquet $HOME/work/projects/land-query-tsunami` (and the same
     with `liquefaction.py` and its folder), or let the map publish place them first.
   - The files there now have the old `build.json`. They pass if they match the index's parcels. The next `build`
     writes the new fields.
2. **After deploy:**
   - Run `wrangler tail` on a 400 m search box in central Christchurch and one in Richmond (Tasman). Confirm CPU stays
     under 10 ms and that `liq_class` = "Possible" returns rows.
   - Call `about` and check `credits`.
3. **Host (if used):** add the two `-v … -e LANDQ_TSUNAMI_DIR/LANDQ_LIQUEFACTION_DIR` mounts from the Dockerfile
   comment. The files must be placed on the same index build as the release it downloads, or the start stops.
4. **Your decision:** I refused the notes as conditions (`contains` included). If professional users want to search the
   council's own label text, it could be allowed on `liq_note` only.
5. **Practices README/CHANGELOG** (AGENTS.md): not checked, no network.
