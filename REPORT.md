# REPORT: NZDep credit and meaning (area-ladder review findings 8 and 9), map publish fingerprint fix (worker session, 5 Dec 2026)

Branch `worker/20261205-0404`, two commits on top of `b4e89a38` (main as handed over), plus this report. Code and docs only. I had no network, deployed nothing and published nothing.

The brief also repeated the earlier `hazards-prev` goal (national.yml). `national.yml` on this branch already has the `hazards-prev` upload and download, so I did nothing more on it.

## What changed
1. **Findings 8 and 9: credit and meaning**, commit `477e6dc9`. The wording comes from the Stats NZ and NZDep pages the chief of staff read on 5 Dec.
   - **Credit (finding 8).** `service/area_text.NZDEP_CREDIT` now reads:
     > This work is based on Stats NZ's data which are licensed by Stats NZ for reuse under the Creative Commons Attribution 4.0 International licence (https://creativecommons.org/licenses/by/4.0/): Meshblock Higher Geographies 2023. Deprivation: NZDep2023, by Atkinson, Salmond and Crampton, University of Otago, CC BY 4.0 (https://www.otago.ac.nz/wellington/research/groups/research-groups-in-the-department-of-public-health/hirp/socioeconomic-deprivation-indexes). Changed by land-query: land-query placed the areas and the decile on parcels (each parcel takes the values of the meshblock that holds a point inside it), and the plain-language meaning is land-query's.
   - **Meaning (finding 9).** For decile 9, for example:
     > Decile 9 of 10 (1 least, 10 most deprived): this small area (SA1) ranked against all others in New Zealand; about a tenth of people live in areas of each decile. Relative, not absolute. It describes the area, not this parcel or anyone in it.

     The old "among the 20% most deprived areas" wording is gone.
   - **The three copies:**
     - `site/map.js` has the same strings. The existing node cross-check (`test_popup.py`) keeps them equal to `area_text`.
     - In the panel, the credit's two addresses are now links. The long Otago address shows as "otago.ac.nz".
     - The free Worker (`index.js`) has no wording of its own. It reads the meanings and credit from `meta.json`, which `build_cells.py` writes from `area_text.meta()`. Its test now also checks that none of the new phrases are copied into `index.js`.
   - **SOURCES.md:**
     - the `meshblocks` row has Stats NZ's adapted-data credit, the licence link and "words, not the logo";
     - the `nzdep` row has the authors, the Otago page and the change statement;
     - the Area ladder table's Stats NZ row matches;
     - the `nzdep_decile` column meaning has the FAQ's definition. The query service's column meanings come from this table.
   - Findings 8 and 9 are marked FIXED (5 Dec 2026) in `docs/reviews/2026-12-04-area-ladder-review.md`, with the quoted source wording.
2. **`site/publish_if_changed.sh` fingerprint**, commit `96c84fdd`.
   - **Cause:** the `fp=` assignment ended in `$(stat … "$TSUNAMI")`. When a file was missing, that failing command substitution set the assignment's status, and under `set -e` the script exited 1 with no message.
   - **Fix:** a `fingerprint` function with `mtime() { stat … || true; }`, and `|| true` on the `RUN_ID` cat. The function is used for both the check and the state file, so the two lines can no longer drift apart.
   - The fingerprint text is unchanged, so the laptop's existing state file still matches. No extra publish is triggered.

## How I checked it
Python: `/usr/local/lib/claude-worker/venv-landquery/bin/python -m pytest`.

All pass:

| Suite | Tests |
| --- | --- |
| `pipeline/` (all) | 183 |
| `service/test_service.py` | 53 |
| `site/test_site.py` (includes `test_popup.py`) | 29 |
| `service/free/test_area_worker.py` (node) | 5 |

- `test_popup.py` and `test_area_worker.py` also pass when run directly with `python file.py`.
- `node --check site/map.js` and `bash -n site/publish_if_changed.sh` pass.
- **New tests:**
  - `site/test_popup.py::test_decile_meanings_say_what_a_decile_is` and `::test_the_credit_uses_stats_nzs_words_for_adapted_data_and_says_what_land_query_changed`. The panel test now also checks the two links.
  - `site/test_site.py::test_the_map_publish_goes_on_when_an_input_file_is_missing`. It runs the real script in a stand-in checkout: a bare origin, `main`, and stand-ins for the area/tsunami tests, `publish_full.sh` and the free publish.
    - It covers all files present, then each of tsunami, walk, areas and `RUN_ID` missing, then all three files missing.
    - Each case expects exit 0, a publish whose fingerprint has that part empty, and "nothing changed" on a second run.
    - On the old script it failed: exit 1, empty output.
- Updated assertions in `service/test_service.py` and `service/free/test_area_worker.py` for the new wording.

## Needs lead
1. **Deploying once merged** (I cannot deploy). The nightly `publish_if_changed.sh` picks up the code change. The map shows the new panel text after a build. The free Worker shows the new credit and meanings after `build_cells.py` rewrites `meta.json`, which happens when the free publish runs on the new commit.
2. **Authors:** as briefed, the credit names Atkinson, Salmond and Crampton. The full manual citation, which also names Viggers and Lacey, stays in SOURCES.md, `pipeline/areas.py` and the map page's Sources table. Re-check the manual's own citation wording when the Otago pages can be read.
3. **Not changed (outside the brief):** the short `GET /` notice in the Worker and `server_text.HOME` still says "Stats NZ data (CC BY 4.0), the NZDep2023 index (Otago, CC BY 4.0)". It points to `about` for the full credits. Say if it should carry the "based on" form too.
4. **Still open:** area-ladder finding 6 (the owner's question).
5. **Practices README/CHANGELOG** (AGENTS.md) not checked: no network.
