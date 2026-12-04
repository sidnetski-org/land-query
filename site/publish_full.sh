#!/usr/bin/env bash
# Build and publish the whole-country map in full (D-29), on Sid's laptop (no Actions, no keys on GitHub):
#   site/publish_full.sh [--no-build]
# 1. build (LQ_FULL with the national index; about 35 min), unless --no-build reuses the last build;
# 2. the data (about 14,000 files) to Cloudflare Workers static assets (service/data-worker/deploy.sh);
# 3. checks the data answers at its new address before the page points at it;
# 4. the page (index.html, map.js, earcut.min.js, terms.html, BUILD.txt; CNAME and .nojekyll kept) to the gh-pages branch of the
#    public repository, which GitHub Pages serves at landquery.sidnetski.com;
# 5. waits until the live page names the new build.
# Paths: LQ (this clone), LQ_NATIONAL (the national index folder), OUT (build folder), PAGES (gh-pages checkout).
set -euo pipefail
LQ=${LQ:-$HOME/work/projects/land-query}
NAT=${LQ_NATIONAL:-$HOME/work/projects/land-query-national}
AREAS=${LQ_AREAS:-$HOME/work/projects/land-query-areas/out/parcel_areas.parquet}   # T-132; left out if missing
WALK=${LQ_WALK:-$HOME/work/projects/land-query-walk/out/parcel_walk.parquet}          # T-135 (ODbL); left out if missing
TSUNAMI=${LQ_TSUNAMI:-$HOME/work/projects/land-query-tsunami/parcel_tsunami.parquet}   # T-134; left out if missing
LIQ=${LQ_LIQUEFACTION:-$HOME/work/projects/land-query-liquefaction/parcel_liquefaction.parquet}   # T-134; left out if missing
CONS=${LQ_CONSERVATION:-$HOME/work/projects/land-query-conservation/parcel_conservation.parquet}   # T-139; left out if missing
TRACKS=${LQ_TRACKS:-$HOME/work/projects/land-query-tracks/parcel_tracks.parquet}   # T-139 (DOC tracks); left out if missing
# T-139: pipeline/area_stats.py's area_stats.parquet and area_stats.json (jobs, industry, new dwellings consented by SA2),
# in the area ladder's out folder; built by hand once per Stats NZ release (REPORT.md); left out if missing
STATS=${LQ_AREA_STATS:-$(dirname "$AREAS")}
OUT=${OUT:-$HOME/work/projects/landquery-build-full}
PAGES=${PAGES:-$HOME/work/projects/landquery-pages}
DATA_URL=${LQ_DATA_URL:-https://landquery-data.seal-relay.workers.dev}
SITE_URL=${SITE_URL:-https://landquery.sidnetski.com}
# one publish at a time (2026-12-03: a timer started during a hand-run publish and began deleting its build folder)
exec 9>"$HOME/.local/state/claude/landquery-publish.lock"
flock -n 9 || { echo "another map publish is running: not starting a second"; exit 1; }
gh_auth=(-c credential.helper= -c "credential.helper=!f() { echo username=x-access-token; echo password=\$(vault get 'github oauth sidnetski'); }; f")

# the terms of use (T-138) go out with the page; never with their contact address still a placeholder
if grep -q CONTACT_ADDRESS "$LQ/site/terms.html"; then
  echo "site/terms.html still has the CONTACT_ADDRESS placeholder: put the contact address in, then publish"; exit 1
fi

PREV=$OUT.prev
was_live=$(curl -sf "$SITE_URL/BUILD.txt?nocache=$RANDOM" | tr -d '[:space:]' || true)   # the build live before this publish
if [ "${1:-}" != --no-build ]; then
  cd "$LQ" && git fetch -q origin          # the results branches come from land-query-data
  A=$(dirname "$(dirname "$AREAS")")   # the area ladder's folder: mb/, nzdep/, out/ (T-132)
  if [ -s "$A/mb/meshblocks.parquet" ] && [ "$NAT/index.parquet" -nt "$AREAS" ]; then   # a newer index: place it again
    "$LQ/.venv/bin/python" "$LQ/pipeline/areas.py" build "$NAT/index.parquet" "$A/mb" "$A/nzdep/NZDep2023_MB2023-text.txt" "$A/out" > "$A/build.log" 2>&1 \
      || echo "area ladder rebuild failed ($A/build.log): the map keeps the last one"
  fi
  W=$(dirname "$(dirname "$WALK")")   # the walking folder: osm/ (the OpenStreetMap extract), out/ (T-135)
  if [ -s "$W/osm/new-zealand-latest.osm.pbf" ] && [ "$NAT/index.parquet" -nt "$WALK" ]; then   # a newer index: walk again (~6 min)
    "$LQ/.venv/bin/python" "$LQ/pipeline/walking.py" build "$W/osm/new-zealand-latest.osm.pbf" "$NAT/index.parquet" "$W/out" > "$W/build.log" 2>&1 \
      || echo "walking distances rebuild failed ($W/build.log): the map keeps the last ones"
  fi
  # a newer index, or zones refetched since (tsunami.py fetch; a source that failed keeps its zones, "as of" their date):
  # place parcels again (~1 min, saved zones)
  if [ -s "$(dirname "$TSUNAMI")/zones.parquet" ] && { [ "$NAT/index.parquet" -nt "$TSUNAMI" ] || [ "$(dirname "$TSUNAMI")/zones.json" -nt "$TSUNAMI" ]; }; then
    "$LQ/.venv/bin/python" "$LQ/pipeline/tsunami.py" build "$NAT/index.parquet" "$(dirname "$TSUNAMI")" > "$(dirname "$TSUNAMI")/build.log" 2>&1 \
      || echo "tsunami zones rebuild failed ($(dirname "$TSUNAMI")/build.log): the map keeps the last ones"
  fi
  # the same for liquefaction (liquefaction.py fetch, monthly; a council that failed keeps its areas "as of" their date)
  if [ -s "$(dirname "$LIQ")/areas.parquet" ] && { [ "$NAT/index.parquet" -nt "$LIQ" ] || [ "$(dirname "$LIQ")/areas.json" -nt "$LIQ" ]; }; then
    "$LQ/.venv/bin/python" "$LQ/pipeline/liquefaction.py" build "$NAT/index.parquet" "$(dirname "$LIQ")" > "$(dirname "$LIQ")/build.log" 2>&1 \
      || echo "liquefaction rebuild failed ($(dirname "$LIQ")/build.log): the map keeps the last ones"
  fi
  # the same for conservation land (conservation.py fetch, monthly; a failed read keeps last month's lands "as of" their
  # date); every parcel in the country, ~10 min, peak under 4 GB
  if [ -s "$(dirname "$CONS")/lands.parquet" ] && { [ "$NAT/index.parquet" -nt "$CONS" ] || [ "$(dirname "$CONS")/lands.json" -nt "$CONS" ]; }; then
    "$LQ/.venv/bin/python" "$LQ/pipeline/conservation.py" build "$NAT/index.parquet" "$(dirname "$CONS")" > "$(dirname "$CONS")/build.log" 2>&1 \
      || echo "conservation land rebuild failed ($(dirname "$CONS")/build.log): the map keeps the last one"
  fi
  # the same for DOC tracks (tracks.py fetch, monthly; a failed read keeps last month's tracks "as of" their date);
  # every parcel in the country
  if [ -s "$(dirname "$TRACKS")/tracks.parquet" ] && { [ "$NAT/index.parquet" -nt "$TRACKS" ] || [ "$(dirname "$TRACKS")/tracks.json" -nt "$TRACKS" ]; }; then
    "$LQ/.venv/bin/python" "$LQ/pipeline/tracks.py" build "$NAT/index.parquet" "$(dirname "$TRACKS")" > "$(dirname "$TRACKS")/build.log" 2>&1 \
      || echo "DOC tracks rebuild failed ($(dirname "$TRACKS")/build.log): the map keeps the last one"
  fi
  # the build that is live now is kept as OUT.prev: the data host holds only the newest build, so going back means
  # deploying that one's data again (live-check rollback below)
  if [ -s "$OUT/site/BUILD.txt" ] && [ "$(cat "$OUT/site/BUILD.txt")" = "$was_live" ]; then rm -rf "$PREV"; mv "$OUT" "$PREV"; fi
  rm -rf "$OUT" && mkdir -p "$OUT"
  ( source "$LQ/.venv/bin/activate"; export LQ_NATIONAL="$NAT" LQ_FULL=1 LQ_DATA_URL="$DATA_URL"
    [ -s "$AREAS" ] && export LQ_AREAS="$AREAS"
    [ -s "$WALK" ] && export LQ_WALK="$WALK"
    [ -s "$TSUNAMI" ] && export LQ_TSUNAMI="$TSUNAMI"
    [ -s "$LIQ" ] && export LQ_LIQUEFACTION="$LIQ"
    [ -s "$CONS" ] && export LQ_CONSERVATION="$CONS"
    [ -s "$TRACKS" ] && export LQ_TRACKS="$TRACKS"
    [ -s "$AREAS" ] && [ -s "$STATS/area_stats.json" ] && export LQ_AREA_STATS="$STATS"
    export LQ_LAYERS="${LQ_LAYERS:-$HOME/work/projects/land-query-layers}"   # water, land and coastline saved once per national index (4 Dec); delete a file there to fetch it again
    # incremental build (4 Dec): places kept from build to build and unchanged pieces linked from the last build;
    # delete this folder to force a full build (the output is byte for byte the same either way)
    export LQ_PLACES="${LQ_STATE:-$HOME/work/projects/land-query-state}/places.npz" LQ_CACHE="${LQ_STATE:-$HOME/work/projects/land-query-state}/cache"
    mkdir -p "$(dirname "$LQ_PLACES")"
    python3 "$LQ/site/test_site.py" && python3 "$LQ/site/build_map.py" "$OUT/site" ) > "$OUT/build.log" 2>&1 \
    || { echo "site tests or map build failed: not publishing; the end of $OUT/build.log:"; tail -n 25 "$OUT/build.log"; exit 1; }   # it exited silently before (5 Dec)
fi
if [ "${1:-}" = --no-build ]; then   # the page code from this clone, stamped with its hash so browsers fetch it again
  cp "$LQ/site/map.js" "$OUT/site/map.js"; cp "$LQ/site/terms.html" "$OUT/site/terms.html"
  sed -i -E "s/map\.js\?v=[0-9a-zA-Z]+/map.js?v=$(sha256sum "$OUT/site/map.js" | cut -c1-12)/" "$OUT/site/index.html"
fi
build=$(cat "$OUT/site/BUILD.txt")
grep -q "builds/$build/" "$OUT/site/index.html" || { echo "the page does not point at builds/$build/"; exit 1; }

# the owner's STOP (stop-bg.sh) kills the build at once; from here on it leaves this job running, because stopping
# between the data deploy and the page switch would leave the live page pointing at deleted data
source "$HOME/.local/bin/stop-safe.sh"; stop_safe_register "map publish (data and page switch)"
"$LQ/service/data-worker/deploy.sh" "$OUT/site"
for i in $(seq 1 30); do
  code=$(curl -s -o /dev/null -w '%{http_code}' "$DATA_URL/builds/$build/meta.json" || true); [ "$code" = 200 ] && break; sleep 10   # || true: a dropped TLS handshake (curl 35) just tries again (3 Dec)
done
[ "$code" = 200 ] || { echo "the data is not answering at $DATA_URL/builds/$build/ (HTTP $code): page not changed"; exit 1; }
acao=$(curl -s --retry 5 --retry-all-errors --retry-delay 2 -D - -o /dev/null -H "Origin: $SITE_URL" "$DATA_URL/builds/$build/meta.json" | tr -d '\r' | sed -n 's/^access-control-allow-origin: //Ip')
[ -n "$acao" ] || { echo "the data answers without CORS: the page could not read it; page not changed"; exit 1; }

cd "$PAGES"
git "${gh_auth[@]}" pull -q --ff-only origin gh-pages
git rm -rq --ignore-unmatch data
cp "$OUT/site/index.html" "$OUT/site/map.js" "$OUT/site/earcut.min.js" "$OUT/site/terms.html" "$OUT/site/BUILD.txt" .
[ -f CNAME ] && [ -f .nojekyll ] || { echo "CNAME or .nojekyll missing in the Pages checkout"; exit 1; }
before_page=$(git rev-parse HEAD)
git add -A
git -c user.name=Claude -c user.email=noreply@anthropic.com commit -qm "Map: whole country in full, build $build (data on Cloudflare)" || echo "page unchanged"
git "${gh_auth[@]}" push -q origin gh-pages

live=
for i in $(seq 1 60); do
  curl -s "$SITE_URL/?nocache=$RANDOM" | grep -q "$build" && { echo "live: $SITE_URL shows build $build"; live=1; break; }
  sleep 10
done
[ -n "$live" ] || { echo "pushed, but $SITE_URL does not show build $build after 10 minutes"; exit 1; }
# end-to-end check of what is live (owner 2026-12-03); on failure the previous page (and so the previous build's data,
# which deploy.sh keeps) goes back
if ! ( source "$LQ/.venv/bin/activate"; [ -s "$AREAS" ] && export LQ_AREAS="$AREAS"; [ -s "$WALK" ] && export LQ_WALK="$WALK"; [ -s "$TSUNAMI" ] && export LQ_TSUNAMI="$TSUNAMI"; [ -s "$LIQ" ] && export LQ_LIQUEFACTION="$LIQ"; [ -s "$CONS" ] && export LQ_CONSERVATION="$CONS"; [ -s "$TRACKS" ] && export LQ_TRACKS="$TRACKS"; [ -s "$STATS/area_stats.json" ] && export LQ_AREA_STATS="$STATS"; export LQ_DATA_URL="$DATA_URL"
       python3 "$LQ/site/check_live.py" "$OUT/site" "$SITE_URL" ); then
  if [ -n "$was_live" ] && [ "$(cat "$PREV/site/BUILD.txt" 2>/dev/null)" = "$was_live" ] && [ "$(git rev-parse HEAD)" != "$before_page" ]; then   # revert only a page commit this run made
    "$LQ/service/data-worker/deploy.sh" "$PREV/site" \
      && git -c user.name=Claude -c user.email=noreply@anthropic.com revert --no-edit HEAD >/dev/null && git "${gh_auth[@]}" push -q origin gh-pages \
      && echo "live check failed: build $was_live (data and page) put back" || echo "live check failed AND the rollback failed: fix by hand"
  else echo "live check failed; no kept copy of the previous build ($was_live) to put back: fix by hand"; fi
  exit 1
fi
