# REPORT: T-134 follow-up, the monthly hazard refetch never loses zones (worker session, 4 Dec 2026)

Branch `worker/20261204-2238`. Code only, no network, no deploys. `build_map.py` was not touched.

## What I did (commits)
- `398e0aa` **New `pipeline/keep_last.py`; changes to `tsunami.py`.**
  - `tsunami.py fetch OUT` now checks each region against last month's zones in OUT. Four cases count as a bad read: the read fails, it yields no areas, it holds a zone value outside the scheme, or it has shrunk under 50% of last month's areas by count or by total area.
  - A region with a bad read keeps last month's zones. `zones.json` marks it `stale` with `since`, `last_tried` and `reason`. It keeps the date the zones were really read (`fetched`).
  - Each parcel's `tsunami_zone_note` then says "as of <date>: the source could not be read correctly since …". `build.json` lists the stale regions.
  - A region with nothing to keep fails as before: empty, never "Outside".
  - The network read is split out (`read_source`), so tests can pass in a made-up reader.
  - Files are written to temporary names and moved into place only after every region is settled. This applies to `zones.parquet` and `zones.json`, and to `parcel_tsunami.parquet` and `build.json`.
  - `build`, and the next `fetch`, refuse a zones file and record whose per-region counts disagree.
- `1eae23e` **`hazards.fetch_all` (council flood and coastal areas).**
  - Each council source follows the same rule.
  - Last month's files come from `prev=`, else `$LQ_HAZARDS_PREV`, else OUT.
  - `hazard_columns` adds "(as of <date> …)" to a stale source's `flood_area`/`coastal_area` label. That label is the text the map and the query service show.
  - `bulk.py`'s manifest lists stale sources.
- `ee08b86` **`publish_full.sh`.** Before, tsunami parcels were placed again only when the national index was newer. A monthly zones refetch, and its "as of" text, would not have reached the map until the next index. They are now placed again when `zones.json` is newer, too.
- `e12838f` **Docs.** The SOURCES.md hazards row, a section in the tsunami proposal, and the T-134 board entry.

## How I checked it
I used `/usr/local/lib/claude-worker/venv-landquery/bin/python -m pytest`. All suites pass: pipeline 177, service 47, site 30.

New tests, all on made-up fixtures with no network:
- **Tsunami.** The source fails; returns empty; is malformed; returns half (by count, and by area); is changed but valid (accepted); two sources with one failing.
- **Stale dates.** A second failure keeps the first stale date, and a recovery clears it. With nothing to keep, the source fails as before. If every source fails, nothing is written.
- **Crash and file checks.** A crash midway leaves last month's files byte for byte. Mismatched files are refused. The note and the build say "as of". Exactly half is accepted.
- **Hazards.** Fail, empty, halved and changed-but-valid; previous files from another folder, with the "as of" label; nothing to keep.
- **Publish script.** The test runs the script's own condition against files with set times.

16 of the new tests fail on the old `tsunami.py`/`hazards.py`, and the publish test fails on the old script.

## Needs lead
1. **The national build gets no previous hazards.** It runs `bulk.py ../bulk` on Actions in a fresh folder, so `hazards.fetch_all` has no last month to keep. A failed council source there still drops that month, and the D-27 index comparison is the only guard. To close this, `national.yml` needs a step that downloads the last release's `hazards.parquet`/`hazards.json` and sets `LQ_HAZARDS_PREV`. That is a CI change against the private data repo, which I could not test here.
2. **Where the monthly refetch runs.** Nothing in the repo runs `tsunami.py fetch` monthly; I assume a timer on the laptop does. It must keep using the same OUT folder (`~/work/projects/land-query-tsunami`), because that is where last month's zones are read from.
3. **`survey/council_layers.json` does not exist in this repo.** It is the output of `council_survey.py`. The sources actually fetched are the `SOURCES` lists in `tsunami.py` and `hazards.py`, and those are what this work covers.
4. **No SOURCES.md row for the national tsunami columns.** SOURCES.md has no register row for `tsunami_zone`, `tsunami_zone_pct` or `tsunami_zone_note`. I left this alone; it is outside this goal.
5. **A count drop can hide a valid change.** If a council merges many polygons into a few, the read is held stale under the "features" half of the rule, even though it is valid. It is visible as `stale` with its reason, and needs a person to accept it: delete the region's entry in `zones.json` and its rows, or refetch into an empty folder.
6. **Practices README not checked.** AGENTS.md asks for the ai-working-practices README and CHANGELOG to be read. I could not, with no network.
