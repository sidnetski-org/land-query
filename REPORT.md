# REPORT: the free service deploy that stopped on "1 of 21 100 m boxes refused" (worker session, 5 Dec 2026)

Branch `worker/20261205-0522`, on top of `26cf179a`. This is code, tests and docs only. I had no network: nothing was
fetched or deployed. The brief also repeated the `hazards-prev` goal (national.yml); that is already on main, so I did
nothing more on it. `build_map.py` is not touched.

## What made the box "too dense" (not the notes' bytes)
- The Worker has one density refusal (`index.js`, `_search`): `read > meta.max_read` (1,400). `read` is the sum of the
  **parcel counts** of the idx entries `[key, parcels, xmin, ymin, xmax, ymax]` whose parcel box meets the bbox. The
  row bytes, the parse time and the CPU play no part. In `wrangler dev` no CPU limit applies at all.
- The cells and their boxes come from `build_cells.py`: Hilbert order of the parcels' box centres, then 170 parcels a
  cell, then the box around those parcels' bboxes. Only `unit_id` and the four bbox values decide them, so the tsunami and
  liquefaction columns cannot change a cell or a refusal. The new test checks this with realistic note sizes (below).
- **The real cause is that `test_free.py` is flaky.** It picked its parcels and box centres with DuckDB
  `USING SAMPLE … ROWS`, which is unseeded: it returns different rows on every call. I checked this on the venv's DuckDB
  2.0.1. `SEED` only seeded the Python side. So the run before the hazard columns and the failing run tested
  **different boxes**. The gate was "at most 2% of the ~21 100 m boxes", so any single refusal failed it.
- The design allows about 1% of small city boxes over the budget (sim/chunk_sim.py: 99–100% answered). At 1%, 21 random
  boxes contain at least one refusal about 19% of the time. The deploy gate failed about one run in five, whatever
  changed. "0 of 21" before and "1 of 21" after are two draws from the same index layout.
- I cannot say which box failed: the log does not print it, and the sample cannot be reproduced.

## What changed
1. **`service/free/build_cells.py`: the density gate moves into the build, on many fixed boxes.**
   - `reads(index, x, y, half)` gives the parcels the Worker would read for each box. It uses the same rule as
     `search()`: the cells whose parcel box meets the box.
   - `density()` picks 2,000 parcels with a fixed seed (`DENSITY_SEED`), in `unit_id` order. The same index gives the
     same boxes, whatever the other columns hold or the order the rows come in. It gives the share refused for 100 m,
     400 m and 1 km boxes centred on those parcels.
   - `density_check` stops the build if more than 2% of the 100 m boxes are refused, or more than 30% of the 400 m
     boxes. These are test_free's own limits. It prints, for example,
     `boxes over the read budget (2000 parcel-centred boxes a size, seed 20261205): 100 m 0.1%, 400 m 18.7%, 1000 m 98.4%`.
     A failure stops `deploy.sh` before anything is deployed, as before.
2. **`service/free/test_free.py`:**
   - `picked()` chooses rows by `ORDER BY hash(unit_id, seed), unit_id`, in place of `USING SAMPLE`. A rerun on the same
     index and `SEED` checks the same parcels, appellations and boxes, whatever the file's columns.
   - The rate gate on ~21 boxes is removed (density_check replaces it). The test still prints the refusal counts. It
     still fails on any difference from `landquery.py`, and when fewer than a quarter of the boxes could be compared.
3. **No note references.** I did not move the note text into meta.json. It would not change a single refusal, because
   the refusal never looks at bytes, and it adds a second copy of the note logic to keep equal with the host. The
   Worker's answers and the host service are unchanged, so equality holds as before. The host needed no change.
   - The notes do cost CPU: about +30% parse time in the worst case in Tasman, under the 10 ms limit by the last
     session's measurement. If `wrangler tail` after deploying shows CPU near the limit, note references are the next step.
4. `deploy.sh` (comment), board T-26.

## How I checked it
New `service/free/test_density.py` (4 tests):
- **Realistic rows:** a made-up town of 25,600 parcels of 25 m and 20 long road parcels. Its refusal shares are like
  the real ones: 100 m 0.1%, 400 m 18.7%. It is built through the real `prepare` (`hazard_fixture`) and
  `build_cells.main`, once with every parcel carrying both notes at their real sizes (~280 and ~470 bytes) and once
  with none. Result:
  - the cell files are more than 1.5 times larger with the notes;
  - the `idx/` files, the `ids/` files and the density line are **byte for byte the same**.
- **`reads` equals the Worker:** `reads` is compared with the Worker's own `search` in node on the built files, over 60
  boxes of mixed sizes (both refused and answered). A box is refused exactly when the count is over 1,400, with the
  same "about N" in the message. A mutation (strict edge test in `reads`) makes this test fail.
- **The gate:**
  - A grid with about 1% of the boxes over the budget passes, and gives the same shares on every run and in any row order.
  - The old gate's chance of failing at that share is over 5% (asserted).
  - About 3% fails the build with the message.
- **`picked`:** the same rows on every run, and across two tables with other columns and the reverse row order. Another
  seed gives other rows. A mutation (going back to `USING SAMPLE`) makes this test fail.

Suites (`/usr/local/lib/claude-worker/venv-landquery/bin/python -m pytest`): see the table below. `bash -n deploy.sh`
passes.

| Suite | Tests |
| --- | --- |
| `pipeline/` (all) | 207 passed |
| `service/test_service.py` | 59 passed |
| `site/test_site.py` | 34 passed |
| `service/free/` (`test_area_worker.py` in node, new `test_density.py`) | 10 passed (4 new) |

## Needs lead
1. **Deploy (you run it):** `service/free/publish_free_if_changed.sh --force`. `build_cells.py` now prints the
   `boxes over the read budget …` line. Check that 100 m is at most 2% and 400 m at most 30%, or the build stops there
   with the shares.
   - test_free then compares fixed boxes. Its "refused as too dense" counts are shown for information and no longer
     fail the deploy by themselves.
   - I could not run it on the real index (not on this machine), so I cannot quote the real shares. The made-up town
     gives 100 m 0.1% and 400 m 18.7%.
   - If 400 m is over 30% on the real index, the cell grouping needs work (for example, long road parcels in cells of
     their own, as `sim/chunk_sim.py`'s extent classes). That is not a reason to put the notes in meta.json.
2. **After deploy:** `wrangler tail` on a 400 m box in Richmond (Tasman, both notes) and central Christchurch, to check
   that CPU stays under 10 ms. If it does not, the note references in meta.json are the fix for CPU.
3. **Practices README/CHANGELOG** (AGENTS.md): not checked, no network.
