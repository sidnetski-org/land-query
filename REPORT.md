# REPORT: T-134, previous hazards for the national build from an artifact, not a release (worker session, 5 Dec 2026)

Branch `worker/20261204-2342`, reset to `worker/20261204-2338` (the reviewed branch; it was a fast-forward from this branch's start) with one commit on top. This is option (c) from the last report, chosen by the chief of staff on 4 Dec: no releases, no secrets. Code and docs only. No network, no deploys, and the workflow was not run or turned on. `build_map.py` was not touched.

## What changed
1. **`national.yml`, bulk job, new step "Keep this run's hazard areas for the next run"** (`actions/upload-artifact@v4`), placed right after the `bulk.py` step.
   - Artifact `hazards-prev` holds only `bulk/hazards.parquet` and `bulk/hazards.json`, at the artifact's root. It is kept for 90 days.
   - It runs only when both files exist: `if: hashFiles('bulk/hazards.parquet') != '' && hashFiles('bulk/hazards.json') != ''`, plus `if-no-files-found: error`.
2. **The step "Last release's hazard areas" is replaced by "Last run's hazard areas"** (same place: after `pip install`, before `bulk.py`).
   - It runs `gh run list -R $REPO -w national.yml -b $BRANCH --status success -L 5 --json databaseId,createdAt` and takes the newest run, never this run itself (`GITHUB_RUN_ID`). It then runs `gh run download ID -R $REPO -n hazards-prev -D $GITHUB_WORKSPACE/prev-hazards`.
   - `GH_TOKEN` is `github.token`. The job already has `actions: read`. `BRANCH` is `github.event.repository.default_branch`, or `main` if the event doesn't carry it.
   - The JSON is read with `python3` (set up two steps earlier).
   - On success it sets `LQ_HAZARDS_PREV` to the folder and `LQ_HAZARDS_PREV_FROM` to "run ID of REPO (createdAt)".
   - Otherwise it prints a `::warning::` and sets `LQ_HAZARDS_PREV_FROM=none (why)`. The cases are:
     - the run list fails;
     - there is no earlier successful run;
     - the download fails, for example because the artifact is missing or expired;
     - a file is missing or empty.
   - The step never fails. No releases are used anywhere.
3. **Wording.** The `hazards.previous_from()` docstring and the T-134 note in TASKS.md now describe the artifact instead of a release. No code logic changed outside the workflow.

## How I checked it
Python: `/usr/local/lib/claude-worker/venv-landquery/bin/python -m pytest`. All pass: **pipeline 181, service 47, site 30**. `python test_national.py` without pytest, as the share job runs it, also passes.

Tests in `pipeline/test_national.py`:
- **`test_national_workflow_fetches_last_runs_hazards_before_bulk_and_keeps_its_own`** checks:
  - the step order: pip < previous-hazards step < `bulk.py` < `hazards-prev` upload;
  - that the upload holds only the two files, has retention 90 and the both-files `if`;
  - the `gh run list` and `gh run download` flags, the token, the repository and the default branch;
  - that the step has no "release", no secrets and no `continue-on-error`;
  - that no other job touches `LQ_HAZARDS_PREV` or `hazards-prev`.
- **The step's own script, run under `bash -e -o pipefail` (as Actions runs it) with a stand-in `gh`** that logs its calls:
  - a run with the artifact: the folder and FROM are set, and the exact `gh` calls are checked;
  - this run listed as successful: the next run is taken instead;
  - no successful run;
  - the run list fails;
  - the artifact is missing;
  - a file is missing;
  - a file is empty.
  - Each failure case gives a warning and `none (why)`, with no `LQ_HAZARDS_PREV`.
- **Mutation checks.** A test fails when any one of these is broken:
  - the self-run filter;
  - the `-n hazards-prev`;
  - retention 90;
  - the upload's `if`;
  - the no-run branch.
- **YAML.** The system `python3` has PyYAML. Its parse of every job's steps (name, uses, run) is identical to the test's indentation reader. The upload step parses to `with: {name: hazards-prev, path: "bulk/hazards.parquet\nbulk/hazards.json\n", retention-days: 90, if-no-files-found: error}`.

## Needs lead
1. **The first run after this has nothing to keep.** No earlier run uploaded `hazards-prev`, so the monthly run after the merge logs "none (run N: no valid artifacts…)". From the run after that, it works.
2. **Only the newest successful run is tried, as briefed.** A newer successful run that made no `hazards-prev` hides an older one that did. Such runs are a `merge_run`/`bulk_run` dispatch, or a run where bulk.py wrote no hazards. The build then goes on without previous hazards, with a warning.
   - If you want it, a small change would try each of the 5 listed runs in turn until one has the artifact. I did not make it, because it goes beyond the brief.
   - A `stop_after_bulk` test run that succeeds also uploads `hazards-prev`, and it becomes "last month's". That is real fetched data, so it is fine, but worth knowing.
3. **The workflow stays as it was on GitHub.** I did not run it, dispatch it or turn it on, and its `schedule:` line is unchanged.
4. **Still open from the last report:** confirm that the laptop's monthly `tsunami.py fetch` timer exists.
5. **Practices README/CHANGELOG** (AGENTS.md) not checked: no network.
