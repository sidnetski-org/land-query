#!/usr/bin/env bash
# Rebuild and redeploy the free query service (service/free) when what it is built from has changed: the national
# index's run, the area ladder's files (with its area stats, T-139), the tsunami and liquefaction parcel files (T-134), the conservation land and DOC tracks files (T-139), or the service's own code. Run by site/publish_if_changed.sh after the map
# (so a failure here never holds the map back; it fails the unit, which health-check.py reports).
# Gates: deploy.sh's local comparison with landquery.py, then its live check (a failed live check rolls back).
set -euo pipefail
LQ=${LQ:-$HOME/work/projects/land-query}
NAT=${LQ_NATIONAL:-$HOME/work/projects/land-query-national}
AREAS_DIR=${LQ_AREAS_DIR:-$HOME/work/projects/land-query-areas/out}
# the hazard join files, as site/publish_full.sh names them (it builds them for the map, before this runs); their folders
# hold the parcel file, build.json and the fetch's record (zones.json, areas.json)
TSUNAMI=${LQ_TSUNAMI:-$HOME/work/projects/land-query-tsunami/parcel_tsunami.parquet}
LIQ=${LQ_LIQUEFACTION:-$HOME/work/projects/land-query-liquefaction/parcel_liquefaction.parquet}
CONS=${LQ_CONSERVATION:-$HOME/work/projects/land-query-conservation/parcel_conservation.parquet}
TRACKS=${LQ_TRACKS:-$HOME/work/projects/land-query-tracks/parcel_tracks.parquet}   # T-139
TS_DIR=$(dirname "$TSUNAMI"); LIQ_DIR=$(dirname "$LIQ"); CONS_DIR=$(dirname "$CONS"); TRACKS_DIR=$(dirname "$TRACKS")
RES=${LQ_FREE_RESULTS:-$HOME/work/projects/land-query-free-results}   # prepare_national.py's output for the service
STATE=$HOME/.local/state/claude/landquery-free-published
cd "$LQ"
code=$(git log -1 --format=%H -- service/free service/landquery.py service/area_text.py service/catalogue.py service/prepare_national.py pipeline/area_stats.py SOURCES.md)
mtimes() { { stat -c %Y "$@" 2>/dev/null || true; } | tr '\n' ' '; }   # a missing file is an empty part
fp="code $code; index $(cat "$NAT/RUN_ID" 2>/dev/null); areas $(mtimes "$AREAS_DIR/parcel_areas.parquet" "$AREAS_DIR/areas.json" "$AREAS_DIR/area_stats.parquet" "$AREAS_DIR/area_stats.json")"
fp="$fp; tsunami $(mtimes "$TSUNAMI" "$TS_DIR/build.json" "$TS_DIR/zones.json"); liquefaction $(mtimes "$LIQ" "$LIQ_DIR/build.json" "$LIQ_DIR/areas.json")"
fp="$fp; conservation $(mtimes "$CONS" "$CONS_DIR/build.json" "$CONS_DIR/lands.json")"
fp="$fp; tracks $(mtimes "$TRACKS" "$TRACKS_DIR/build.json" "$TRACKS_DIR/tracks.json")"
# (|| true: without area files, a failing stat made this assignment stop the script under set -e, with no message)
if [ "${1:-}" != --force ] && [ "$fp" = "$(cat "$STATE" 2>/dev/null)" ]; then echo "free service: nothing changed"; exit 0; fi
rm -rf "$RES.new"
# the area files (T-132) are joined when there; with neither file it goes on without them, saying so; one file alone,
# files areas.json does not describe, or area files of another index build stop here, and nothing is deployed; the
# same for the tsunami and liquefaction files (a set cut short, or parcel files stale against their fetch or the index)
"$LQ/.venv/bin/python" service/prepare_national.py "$NAT" "$RES.new" "$AREAS_DIR" --areas-if-present \
  --tsunami "$TS_DIR" --tsunami-if-present --liquefaction "$LIQ_DIR" --liquefaction-if-present \
  --conservation "$CONS_DIR" --conservation-if-present --tracks "$TRACKS_DIR" --tracks-if-present
rm -rf "$RES"; mv "$RES.new" "$RES"
LQ_FREE_DEPLOY=yes nice bash service/free/worker/deploy.sh "$RES"
mkdir -p "$(dirname "$STATE")"; printf '%s\n' "$fp" > "$STATE"
echo "free service published: $fp"
