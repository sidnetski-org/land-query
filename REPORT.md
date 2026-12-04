# REPORT: liquefaction, the next T-134 hazard (worker session, 5 Dec 2026)

Branch `worker/20261205-0442`, on top of `54ce2832` (the sources research and the Tasman fixture). Code and docs only.
I had no network: nothing was fetched, deployed or published.

The brief also repeated the earlier `hazards-prev` goal (national.yml). That work is already merged on main (`eda1d4e1`),
so I did nothing more on it.

## What changed
1. **`pipeline/liquefaction.py`** (commit `2f38044e`), built like `tsunami.py`.
   - **`fetch OUT_DIR`:**
     - Reads each enabled council layer with `arcgis.query_all`: the object ids, then checked chunks, falling back to `resultOffset` paging. The query uses outSR 2193, GeoJSON and `maxAllowableOffset=1`.
     - Writes `areas.parquet` (council, cls, label, wkb) and `areas.json` (source, licence, counts per class, water polygons skipped, the council's labels, the assessment dates from the `Date` field in NZ time).
     - A source that fails, reads empty, holds an unknown category, is missing its class field, or shrinks under half (by count or area) keeps last month's areas through `keep_last.py`. It is marked stale (since, last tried, why) and its note says "as of" that date. With nothing to keep, the source fails and its district stays empty, never Outside. Both files are replaced together.
   - **`build INDEX OUT_DIR`:** writes `parcel_liquefaction.parquet` with these columns:
     - **`liq_class`:** the class covering most of the parcel, where it covers at least 10% of it or 1,000 m², the same threshold as tsunami.
       - Classes side by side that pass together: the larger one. A tie: the more severe.
       - Otherwise **"Outside"**, where the council's study area covers that much of the parcel. The study area is every polygon of the layer, water included, so in practice Outside means mostly water, or slivers.
       - Otherwise empty: not assessed. An unassessed parcel is never "Unlikely".
     - **`liq_pct`:** the share of the parcel in that class; for Outside, the share in any class.
     - **`liq_note`:** the council, the assessment level and dates, the council's own label(s) with each one's share of the parcel, the credit, and "Council-scale screening, not site-specific; not a substitute for a geotechnical investigation".
     - `build.json` holds counts per class, not assessed, and stale sources.
   - **Classes**, one national list in severity order: `High, Medium, Possible, Low, Unlikely, Very low`, plus `Outside`.
     - "Damage is possible" maps to Possible and "damage is unlikely" to Unlikely.
     - Tasman's "Very Low Liquefaction Vulnerability" maps to Very low.
     - The Level B+ grades Very low, Low, Medium and High take their own names.
     - "Water" is skipped but counted. Any other label makes the source malformed.
     - "Possible" sits between Medium and Low because at Level A it can hold any grade. That order only breaks ties and sets the legend.
   - **Sources:**
     - Tasman District Council Level A, MapServer/8, field `LiquefactionCategory`, enabled.
     - Auckland Council's calibrated layer is registered with `enabled=False`. Enabling it is that one flag.
2. **Map** (commit `5ae5bb4d`):
   - **`site/build_map.py`:**
     - `liq_class` (cat) and `liq_pct` (%) are in the Hazards group, with `liq_note` as the panel note.
     - `LQ_LIQUEFACTION` and `LIQ_COLS` are joined and duplicate-checked by `check_joins`, the same as `LQ_TSUNAMI`. They are also in the full-mode NAT column loop.
     - Colours: warm for High to Low, pale blue-greys for Unlikely and Very low (no green), and Outside the same neutral slate as tsunami.
     - The grey key reads "Not assessed, or no liquefaction assessment published openly".
   - **`publish_full.sh`:**
     - The `LIQ` path; parcels are placed again when the index or `areas.json` is newer than the parcel file.
     - `LQ_LIQUEFACTION` is exported for the build and for the live check.
   - **`publish_if_changed.sh`:** `liquefaction <mtime>` is in the fingerprint, and `test_liquefaction.py` is in the gate.
   - **`map.html`:**
     - A Sources row and the footer carry "Contains data from Tasman District Council, licensed under CC BY 4.0".
     - The stale "Tsunami, fault, liquefaction: held" line now says what is live.
3. **SOURCES.md, board** (commit `3b1866ec`):
   - Register rows `liq_class`/`liq_pct`/`liq_note` (Tasman, ✅ CC BY 4.0, the credit, the column meanings and caveat) and `liq_auckland` (◐, not used, what to check before enabling).
   - T-134 progress line in TASKS.md.

## How I checked it
Python: `/usr/local/lib/claude-worker/venv-landquery/bin/python -m pytest`. All pass:

| Suite | Tests |
| --- | --- |
| `pipeline/` (all) | 206 (23 new in `test_liquefaction.py`) |
| `service/test_service.py` | 53 |
| `site/test_site.py` | 33 (4 new, 1 extended) |
| `service/free/test_area_worker.py` | 5 |

`node --check site/map.js` and `bash -n` on both publish scripts also pass.

- **Placement on the real Tasman fixture:**
  - A parcel fully inside Possible gets Possible, 100%.
  - A 5% sliver of Possible with the rest outside every polygon is empty, not Unlikely.
  - Across two classes (the Very low and Unlikely polygons) it takes Very low at 60.6%, and the note lists both labels with their shares.
  - A parcel inside the Water polygon is Outside.
  - A parcel off every polygon is not assessed.
  - Other districts and failed sources stay empty.
  - The fixture's labels, its date range (2021-11-28 to 2021-12-10), the layer metadata (field names, polygon type, layer id = URL) and every renderer category are known.
- **Rules on boxes:** a 5% sliver of another class; a tie; mostly water; the own council only; side-by-side classes; the 1,000 m² rule.
- **`keep_last`:** source failure, empty read, malformed label, shrink by count, a changed source accepted, nothing to keep, nothing at all writes nothing, the stale date kept, mismatched files refused. `build` end to end (columns, note, credit, caveat, "as of", counts).
- **Auckland and the register:** disabled sources are not fetched, Auckland's grades are mapped, and the SOURCES.md register is read through `service/catalogue.load_national` (Tasman cleared with its credit, Auckland not).
- **Site:**
  - the join, the measure in Hazards, classes equal to the pipeline's, no green, the same neutral Outside;
  - a duplicate parcel stops `check_joins`;
  - the credit is on the page (Sources and footer);
  - the publish re-places parcels after a refetch or a new index;
  - the stand-in `publish_if_changed.sh` run with the liquefaction file missing, and with all four missing.
- **Mutation checks:** each of these made a test fail:
  - liquefaction dropped from the fingerprint;
  - the join removed;
  - unassessed parcels labelled "Unlikely";
  - the side-by-side rule removed.

## Needs lead
1. **Monthly fetch timer:** you add it. The exact command, on the laptop:
   ```
   cd $HOME/work/projects/land-query && .venv/bin/python pipeline/liquefaction.py fetch $HOME/work/projects/land-query-liquefaction
   ```
   That folder is the default `LQ_LIQUEFACTION` location (`.../land-query-liquefaction/parcel_liquefaction.parquet`). The next map publish then runs `liquefaction.py build` on its own, because `areas.json` is newer than the missing parcel file.
   - Run the fetch once by hand first. It is the first live read of Tasman's layer: 257 polygons, so it should take seconds. Check that `areas.json` shows 3 classes plus "Water skipped", and `build.json`'s counts after the publish.
2. **Auckland (T-35):**
   - Check Auckland Council's open-data licence clause on on-supply of third-party data.
   - Read the layer's class field name and values. I could not; the registered field `LIQUEFACTION_VULNERABILITY` is a placeholder.
   - Then set `enabled=True`, fix the field if needed, and add Auckland to the map page's credit. A wrong field or an unknown value fails only that source, loudly.
3. **Services:** liquefaction reaches the map only, as tsunami does. Neither is in the query services. To serve it:
   - `service/prepare_national.py` would join `parcel_liquefaction.parquet` the way it joins the area files (with an `areas.json` check that both are from the same fetch);
   - `catalogue.NATIONAL_COLUMN_SOURCES` would need `(r"liq_\w+", ["parcels", "liq_class"])`;
   - the free service's `publish_free_if_changed.sh` fingerprint would need the file.

   I did not do this, because tsunami is not served either. Say if both should go in.
4. **Not changed:** `site/check_live.py` checks area and walking values against their files, but not tsunami or liquefaction. I left it at parity.
5. **Practices README/CHANGELOG** (AGENTS.md) not checked: no network.
