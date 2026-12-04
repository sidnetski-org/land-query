#!/usr/bin/env bash
# Monthly OpenStreetMap refresh of the walking distances (T-135), on Sid's laptop:
#   site/walk_refresh.sh [--force]            # refresh (landquery-walk-refresh.timer, the 2nd of each month, 01:15 NZ)
#   site/walk_refresh.sh --release [--dry-run] # opt-in, by a person: release the file in use under the ODbL
# Refresh:
# 1. downloads Geofabrik's new-zealand-latest.osm.pbf.md5; if it equals the one beside the extract in use, stops there
#    (nothing new; --force builds anyway); else downloads the extract to a temporary file and checks it against that md5;
# 2. builds into OUT.new (pipeline/walking.py build, ~5 min, ~3.7 GB) from the national index, then checks it against
#    the walk.json in use (pipeline/walk_check.py: parcel counts per measure may drop at most 5 %, places at most 10 %,
#    no walk shorter than the straight line);
# 3. only then swaps: OUT -> OUT.prev, OUT.new -> OUT; the extract and its .md5 replace the old ones (kept as .prev).
# The whole run holds the map publish's lock (the one publish_full.sh takes), waiting for a running publish to end
# (at most LQ_WALK_LOCK_WAIT seconds, default 90 min), and runs under nice and idle I/O. Any failure leaves last
# month's files as they were and exits non-zero with the reason (also noted in ~/work/NEXT.md under the timer); the
# nightly publish then carries on with them. publish_if_changed.sh sees the new file's mtime and publishes it.
# Release (ODbL): the file in use goes out as release walking-YYYY-MM-01 (the extract's month) of the public
# repository, as walking-2026-12-01 did; never by the timer, never in tests. The map page links the release by name
# (site/map.html): point it at the new tag after releasing.
# Paths: LQ (this clone), LQ_NATIONAL (the national index folder), LQ_WALK (the walking file publish_full.sh reads; its
# folder is OUT, OUT's parent holds osm/ with the extract).
set -euo pipefail
LQ=${LQ:-$HOME/work/projects/land-query}
NAT=${LQ_NATIONAL:-$HOME/work/projects/land-query-national}
WALK=${LQ_WALK:-$HOME/work/projects/land-query-walk/out/parcel_walk.parquet}
OUTD=$(dirname "$WALK"); W=$(dirname "$OUTD"); OSM=$W/osm; PBF=$OSM/new-zealand-latest.osm.pbf; NEWD=$OUTD.new
PY=$LQ/.venv/bin/python
URL=https://download.geofabrik.de/australia-oceania/new-zealand-latest.osm.pbf
LOCK=$HOME/.local/state/claude/landquery-publish.lock
WAIT=${LQ_WALK_LOCK_WAIT:-5400}
NEXT=${LQ_NEXT:-$HOME/work/NEXT.md}
CODE=sidnetski/land-query
UA="walk-refresh/1 (monthly download of the New Zealand extract)"

mode=refresh force=0 dry=0
while [ $# -gt 0 ]; do
  case "$1" in --force) force=1;; --release) mode=release;; --dry-run) dry=1;; *) echo "unknown: $1"; exit 2;; esac; shift
done

extract_of() { "$PY" -c 'import json,sys; print(json.load(open(sys.argv[1])).get("extract") or "")' "$1" 2>/dev/null || true; }
fail() {
  local msg="walking refresh failed: $*; the walking distances in use stay as they were (extract $(extract_of "$OUTD/walk.json"))"
  echo "$msg" >&2
  [ -t 1 ] || { mkdir -p "$(dirname "$NEXT")" && echo "- $(date +%F) $msg" >> "$NEXT"; } || true   # under the timer: the idle nudge shows it to Sid
  exit 1
}

renice -n 10 -p $$ >/dev/null 2>&1 || true; ionice -c 3 -p $$ >/dev/null 2>&1 || true   # children inherit both
mkdir -p "$(dirname "$LOCK")"
exec 9>"$LOCK"
if ! flock -n 9; then
  echo "a map publish holds the publish lock: waiting for it (at most ${WAIT} s)"
  flock -w "$WAIT" 9 || fail "a map publish still held the publish lock after ${WAIT} s: not run"
fi

if [ "$mode" = release ]; then
  [ -s "$OUTD/walk.json" ] && [ -s "$OUTD/parcel_walk.parquet" ] && [ -s "$OUTD/places.parquet" ] || fail "no walking build in $OUTD to release"
  extract=$(extract_of "$OUTD/walk.json"); [ -n "$extract" ] || fail "$OUTD/walk.json names no extract"
  tag="walking-${extract:0:7}-01"
  rel=$(mktemp -d); trap 'rm -rf "$rel"' EXIT
  cp -l "$OUTD/parcel_walk.parquet" "$OUTD/places.parquet" "$OUTD/walk.json" "$rel/" 2>/dev/null \
    || cp "$OUTD/parcel_walk.parquet" "$OUTD/places.parquet" "$OUTD/walk.json" "$rel/"   # a fixed copy: a refresh may swap OUT meanwhile
  flock -u 9   # the upload does not hold up a publish
  commit=$(git -C "$LQ" rev-parse --short HEAD 2>/dev/null || echo unknown)
  notes="Walking distances from the parcels of the national index to the nearest school, bus stop, supermarket, GP, park and the coast, along OpenStreetMap paths and roads (network distance, never straight-line; cut at 10 km), built by pipeline/walking.py ($CODE, commit $commit) from Geofabrik's New Zealand extract of $extract. Contains information from OpenStreetMap, © OpenStreetMap contributors, available under the Open Database Licence 1.0 (https://opendatacommons.org/licenses/odbl/1-0/); this file is a derivative database under the same licence. Method and counts: walk.json and docs/proposals/2026-12-04-walking-distances.md."
  cmd=(gh-sid release create "$tag" "$rel/parcel_walk.parquet" "$rel/places.parquet" "$rel/walk.json" -R "$CODE"
       --title "Walking distances ${extract:0:7} (OpenStreetMap, ODbL)" --notes "$notes")
  if [ "$dry" = 1 ]; then printf '%q ' "${cmd[@]}"; echo; echo "(dry run: nothing released)"; exit 0; fi
  if gh-sid release view "$tag" -R "$CODE" >/dev/null 2>&1; then
    if gh-sid release view "$tag" -R "$CODE" --json body --jq .body | grep -qF "extract of $extract"; then
      echo "release $tag already holds the extract of $extract: nothing to do"; exit 0
    fi
    fail "release $tag exists with another extract: not replacing it (a person decides)"
  fi
  "${cmd[@]}"
  echo "released $tag (extract $extract)"
  grep -q "releases/tag/$tag" "$LQ/site/map.html" || echo "site/map.html still links another walking release: point it at $tag"
  exit 0
fi

[ -s "$NAT/index.parquet" ] || fail "no national index at $NAT/index.parquet"
mkdir -p "$OSM"
tmp=$(mktemp -d "$W/incoming.XXXXXX")
trap 'rm -rf "$tmp" "$NEWD"' EXIT
get() {   # one plain download, --fail, curl's own retries with growing waits (1 s, 2 s, 4 s, ...)
  curl --fail --silent --show-error --location --user-agent "$UA" --retry 5 --retry-connrefused --connect-timeout 30 \
       --max-time "$2" -o "$3" "$1"
}
get "$URL.md5" 120 "$tmp/new-zealand-latest.osm.pbf.md5" || fail "could not download $URL.md5"
sum=$(awk 'NR==1{print $1}' "$tmp/new-zealand-latest.osm.pbf.md5")
[[ "$sum" =~ ^[0-9a-f]{32}$ ]] || fail "$URL.md5 holds no md5 sum"
old_sum=$(awk 'NR==1{print $1}' "$PBF.md5" 2>/dev/null || true)
if [ "$force" = 0 ] && [ "$sum" = "$old_sum" ] && [ -s "$OUTD/walk.json" ]; then
  echo "unchanged: Geofabrik's extract has the md5 of the one in use ($sum); no rebuild"; exit 0
fi
get "$URL" 3600 "$tmp/new-zealand-latest.osm.pbf" || fail "could not download $URL"
got=$(md5sum "$tmp/new-zealand-latest.osm.pbf" | cut -d' ' -f1)
[ "$got" = "$sum" ] || fail "the downloaded extract's md5 ($got) is not the published one ($sum)"
echo "downloaded the extract ($(du -h "$tmp/new-zealand-latest.osm.pbf" | cut -f1), md5 $sum); building into $NEWD"

rm -rf "$NEWD"
log=$W/refresh-build.log
"$PY" "$LQ/pipeline/walking.py" build "$tmp/new-zealand-latest.osm.pbf" "$NAT/index.parquet" "$NEWD" > "$log" 2>&1 \
  || fail "the build failed (last lines of $log: $(tail -n 3 "$log" | tr '\n' ' '))"
for f in parcel_walk.parquet places.parquet walk.json; do [ -s "$NEWD/$f" ] || fail "the build wrote no $f"; done
check=$("$PY" "$LQ/pipeline/walk_check.py" "$OUTD/walk.json" "$NEWD/walk.json" 2>&1) \
  || fail "the checks refused the new build: $(echo "$check" | grep -E '^refused|Error' | tr '\n' ' ')"
echo "$check"

# the swap: OUT -> OUT.prev, OUT.new -> OUT (under the publish lock, so no publish reads in between); then the extract
rm -rf "$OUTD.prev"
[ -d "$OUTD" ] && mv "$OUTD" "$OUTD.prev"
mv "$NEWD" "$OUTD" || { [ -d "$OUTD.prev" ] && mv "$OUTD.prev" "$OUTD"; fail "could not move $NEWD into place"; }
for f in "$PBF" "$PBF.md5"; do [ -e "$f" ] && ln -f "$f" "$f.prev"; done
mv -f "$tmp/new-zealand-latest.osm.pbf" "$PBF" && mv -f "$tmp/new-zealand-latest.osm.pbf.md5" "$PBF.md5" \
  || fail "the new distances are in place but the extract could not be moved to $PBF (a rebuild by publish_full.sh would use the old one)"
echo "$(date -u +%FT%TZ) extract $(extract_of "$OUTD/walk.json") md5 $sum" >> "$W/refresh.log"
echo "walking distances refreshed: extract $(extract_of "$OUTD/walk.json") (was $(extract_of "$OUTD.prev/walk.json")); the next map publish carries them"
echo "ODbL: release them with site/walk_refresh.sh --release (a person runs it), then point site/map.html at the new tag"
