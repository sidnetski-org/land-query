#!/usr/bin/env bash
# Rebuild and redeploy the free query service (service/free) when what it is built from has changed: the national
# index's run, the area ladder's files, or the service's own code. Run by site/publish_if_changed.sh after the map
# (so a failure here never holds the map back; it fails the unit, which health-check.py reports).
# Gates: deploy.sh's local comparison with landquery.py, then its live check (a failed live check rolls back).
set -euo pipefail
LQ=${LQ:-$HOME/work/projects/land-query}
NAT=${LQ_NATIONAL:-$HOME/work/projects/land-query-national}
AREAS_DIR=${LQ_AREAS_DIR:-$HOME/work/projects/land-query-areas/out}
RES=${LQ_FREE_RESULTS:-$HOME/work/projects/land-query-free-results}   # prepare_national.py's output for the service
STATE=$HOME/.local/state/claude/landquery-free-published
cd "$LQ"
code=$(git log -1 --format=%H -- service/free service/landquery.py service/area_text.py service/catalogue.py service/prepare_national.py SOURCES.md)
fp="code $code; index $(cat "$NAT/RUN_ID" 2>/dev/null); areas $( { stat -c %Y "$AREAS_DIR/parcel_areas.parquet" "$AREAS_DIR/areas.json" 2>/dev/null || true; } | tr '\n' ' ')"
# (|| true: without area files, a failing stat made this assignment stop the script under set -e, with no message)
if [ "${1:-}" != --force ] && [ "$fp" = "$(cat "$STATE" 2>/dev/null)" ]; then echo "free service: nothing changed"; exit 0; fi
rm -rf "$RES.new"
# the area files (T-132) are joined when there; with neither file it goes on without them, saying so; one file alone,
# files areas.json does not describe, or area files of another index build stop here, and nothing is deployed
"$LQ/.venv/bin/python" service/prepare_national.py "$NAT" "$RES.new" "$AREAS_DIR" --areas-if-present
rm -rf "$RES"; mv "$RES.new" "$RES"
LQ_FREE_DEPLOY=yes nice bash service/free/worker/deploy.sh "$RES"
mkdir -p "$(dirname "$STATE")"; printf '%s\n' "$fp" > "$STATE"
echo "free service published: $fp"
