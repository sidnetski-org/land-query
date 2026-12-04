# REPORT: T-134 follow-ups, previous hazards for the national build and a SOURCES row for tsunami (worker session, 4–5 Dec 2026)

Branch `worker/20261204-2338`, fast-forwarded onto `worker/20261204-2238` (its parent was this branch's start), so it holds T-134 and these commits on top. Code and docs only: no network, no deploys, workflow not run or turned on. `build_map.py` was not touched.

## What changed
1. **`national.yml`, bulk job: new step "Last release's hazard areas"**, after `pip install` and before `bulk.py`.
   - It runs `gh release view` / `gh release download` (latest release of `${{ github.repository }}`, `GH_TOKEN` = workflow token, patterns `hazards.parquet` and `hazards.json`) into `$GITHUB_WORKSPACE/prev-hazards`. That folder sits outside `bulk/`, so it is never uploaded.
   - On success it sets `LQ_HAZARDS_PREV` (the folder) and `LQ_HAZARDS_PREV_FROM` ("release TAG of REPO") through `$GITHUB_ENV`.
   - It goes on without them (first run) in three cases: no release, a failed download (for example, no matching assets), or a missing or empty file. It prints a `::warning::` with the reason and sets `LQ_HAZARDS_PREV_FROM=none (reason)`. The step itself never fails.
   - Nothing else in the workflow changed.
2. **The manifest records it.** `hazards.previous_from()` returns `LQ_HAZARDS_PREV_FROM`, else "folder <LQ_HAZARDS_PREV>", else "none (LQ_HAZARDS_PREV not set)". `bulk.py` writes it as `manifest["hazards"]["previous"]`.
3. **SOURCES.md, "Register: national index": a row for `tsunami_zone`, `tsunami_zone_pct` and `tsunami_zone_note`**, after `hazards` and in the same style. It covers:
   - the four sources in `tsunami.py` `SOURCES` (Wairarapa, Marlborough, Nelson Tasman, Christchurch) and each licence as recorded there (Wairarapa CC BY 3.0 NZ, the others CC BY 4.0);
   - the monthly refetch from the laptop, with stale regions kept and marked "as of";
   - the 10% / 1,000 m² rule, Outside versus empty, and own district only;
   - the regions held back or left out on licence.
4. **TASKS.md:** the T-134 progress note is updated.

## How I checked it
Python: `/usr/local/lib/claude-worker/venv-landquery/bin/python -m pytest`. All pass: **pipeline 181** (177 + 4 new), **service 47**, **site 30**. `python3 test_national.py` without pytest, as the share job runs it, still passes; the new tests sit below its `__main__` runner, like the other T-134 tests, and need no pytest import.

The new tests are in `pipeline/test_national.py`:
- **Step order.** `test_national_workflow_fetches_last_release_hazards_before_bulk` reads the bulk job's steps and checks the order pip install < this step < `bulk.py` < upload. It also checks the token and repository, that the folder is outside `bulk/`, and that no other job touches `LQ_HAZARDS_PREV`.
  - The venv has no YAML parser (no pyyaml or ruamel), and I can't install one, so the steps are read by indentation. If PyYAML is installed, the test also parses the whole file and checks that both readings agree.
  - Mutation check: with the step moved after `bulk.py`, the test fails.
- **The step's own shell script**, run with a stand-in `gh`:
  - a release with both files sets `LQ_HAZARDS_PREV`;
  - no release, no matching assets, or one file missing: no `LQ_HAZARDS_PREV`, a warning, and the reason in `LQ_HAZARDS_PREV_FROM`.
- **`fetch_all` from the environment.** `test_fetch_all_keeps_a_failing_source_from_LQ_HAZARDS_PREV`: with `LQ_HAZARDS_PREV` pointing at a fixture folder of last month's files, a failing source is kept (stale, with its old date and count) and the other source is fresh. Without the folder the source fails as before. It also checks `previous_from()`.

## Needs lead
1. **No release holds `hazards.parquet`/`hazards.json` yet, so this step will always take the "none" path.**
   - `national.yml` publishes no releases. It leaves only artifacts: `bulk`, which holds the hazards files but is kept 2 days, and `national-index`, kept 30 days.
   - Releases are made on the laptop by `service/laptop/national_publish.sh`, in the **private** `sidnetski/land-query-data`, with only `index.parquet`, `provenance.json` and `run.json`.
   - The public repo's workflow token cannot read another, private repo's releases.
   - To make the step useful, the lead or owner should choose one of these:
     - (a) Have `national_publish.sh` also attach the run's hazards files to a release that the workflow token can read. That means a release in the public `sidnetski/land-query`; the data is CC BY council data, but it is publishing, so it needs a yes.
     - (b) Point the step at `sidnetski/land-query-data` with a secret token that can read it (an account and secret change).
     - (c) Instead, upload a small `hazards` artifact from the bulk job with 90-day retention, and download it from the last successful run (`actions: read` is already granted). No secrets and no releases, but it changes the step from "release" to "artifact".
   - I recommend (c). I did not do it because the brief said releases and "workflow otherwise unchanged".
2. **Monthly tsunami refetch.** The repo still has nothing that runs `tsunami.py fetch` monthly. The SOURCES row states the lead's description ("refetched monthly from the laptop"). Please confirm that the laptop timer exists and uses `~/work/projects/land-query-tsunami`.
3. **Practices README/CHANGELOG** (AGENTS.md) not checked: no network.
