#!/usr/bin/env bash
# Publish the map whenever something it is built from has changed (owner 2026-12-03: "move quite fast ... without
# sacrificing quality"), instead of on a fixed weekday:
#   site/publish_if_changed.sh [--force]
# Run nightly by landquery-publish.timer (after national_publish.sh has brought in any new national index), and by
# hand straight after a change. What counts as a change: the main branch's commit, the national index's run, the area
# ladder's file, the walking distances' file, the tsunami, liquefaction, conservation land and DOC tracks files, and the area stats (T-139). The same gates as before: the site tests (publish_full.sh), the index comparison (national_publish.sh),
# the area tests here, and the live page naming the new build. A failed gate leaves the live map as it was.
set -euo pipefail
LQ=${LQ:-$HOME/work/projects/land-query}
NAT=${LQ_NATIONAL:-$HOME/work/projects/land-query-national}
AREAS=${LQ_AREAS:-$HOME/work/projects/land-query-areas/out/parcel_areas.parquet}
WALK=${LQ_WALK:-$HOME/work/projects/land-query-walk/out/parcel_walk.parquet}
TSUNAMI=${LQ_TSUNAMI:-$HOME/work/projects/land-query-tsunami/parcel_tsunami.parquet}
LIQ=${LQ_LIQUEFACTION:-$HOME/work/projects/land-query-liquefaction/parcel_liquefaction.parquet}
CONS=${LQ_CONSERVATION:-$HOME/work/projects/land-query-conservation/parcel_conservation.parquet}
TRACKS=${LQ_TRACKS:-$HOME/work/projects/land-query-tracks/parcel_tracks.parquet}
STATS=${LQ_AREA_STATS:-$(dirname "$AREAS")}   # T-139: area_stats.json there (pipeline/area_stats.py, once per Stats NZ release)
STATE=$HOME/.local/state/claude/landquery-published   # the fingerprint of the last successful publish
cd "$LQ"
if ! flock -n "$HOME/.local/state/claude/landquery-publish.lock" true; then echo "a map publish is running: not starting another"; exit 0; fi
# build only from a clean main that matches the remote: never from half-finished local work
[ "$(git branch --show-current)" = main ] || { echo "the clone is on $(git branch --show-current), not main: not publishing"; exit 1; }
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "uncommitted changes in the clone: not publishing"; exit 1; }
git fetch -q origin && git merge -q --ff-only origin/main
# what the map is built from; a missing file is an empty part (|| true: a failing stat or cat in the assignment used
# to stop the script under set -e with no message, as publish_free_if_changed.sh's did before 5 Dec)
mtime() { stat -c %Y "$1" 2>/dev/null || true; }
fingerprint() { echo "code $(git rev-parse HEAD); index $(cat "$NAT/RUN_ID" 2>/dev/null || true); areas $(mtime "$AREAS"); walk $(mtime "$WALK"); tsunami $(mtime "$TSUNAMI"); liquefaction $(mtime "$LIQ"); conservation $(mtime "$CONS"); tracks $(mtime "$TRACKS"); area_stats $(mtime "$STATS/area_stats.json")"; }
fp=$(fingerprint)
if [ "${1:-}" != --force ] && [ "$fp" = "$(cat "$STATE" 2>/dev/null)" ]; then echo "nothing changed since the last publish"; exit 0; fi
( cd pipeline && "$LQ/.venv/bin/python" test_areas.py >/dev/null && "$LQ/.venv/bin/python" test_tsunami.py >/dev/null && "$LQ/.venv/bin/python" test_liquefaction.py >/dev/null && "$LQ/.venv/bin/python" test_conservation.py >/dev/null && "$LQ/.venv/bin/python" test_tracks.py >/dev/null && "$LQ/.venv/bin/python" test_area_stats.py >/dev/null ) || { echo "area, area stats, tsunami, liquefaction, conservation or tracks tests failed: not publishing"; exit 1; }
"$LQ/site/publish_full.sh"
# the areas file may have been rebuilt by publish_full.sh (a newer index): record what was actually published
fingerprint > "$STATE"
echo "published: $(cat "$STATE")"
# the free query service, from the same index and area files (its own fingerprint; after the map, never before it)
"$LQ/service/free/publish_free_if_changed.sh"
