#!/usr/bin/env bash
# deploy.sh RESULTS_DIR: build the free query service's files from a prepared national index (prepare_national.py
# output) and deploy the Worker `landquery-mcp` on Sid's free Cloudflare account (no card). build_cells.py checks the
# free plan's limits (at most MAX_FILES = 8,000 files, packed: the plan allows 20,000; none over 24 MiB, no cell over 1 MiB) and the read budget (density_check: few
# 100 m and 400 m boxes too dense, on 2,000 fixed boxes a size). Before deploying, a local copy is
# compared with service/landquery.py (test_free.py); after deploying, the live one is, and a failed live check rolls
# the Worker back. Any failure before that puts the previous files back in public/ (re-review 5 Dec).
# The live check waits for the new version first: each deploy carries its own id (--var DEPLOY_ID), the Worker returns
# it on /health (x-landquery-deploy), and the check starts once LQ_LIVE_CONFIRM answers in a row (default 3) carry it.
# Not seen within LQ_LIVE_WAIT seconds (default 180; polled every LQ_LIVE_POLL, default 5): rolled back. On 5 Dec the
# check ran while the old version still answered (31 differences, rolled back; a re-run minutes later found none).
# Differences once the new version answers still roll back at once (no retry).
# Refuses unless LQ_FREE_DEPLOY=yes, and unless the service's code is committed (what ships is a reviewed commit).
# LIVE_URL: the live /mcp (default the workers.dev one). LQ_PYTHON: the venv's python (a worktree has none of its own).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); lq=$(cd "$here/../../.." && pwd); res=$(cd "$1" && pwd)
W=${WRANGLER:-$HOME/work/seal-relay/node_modules/.bin/wrangler}
PY=${LQ_PYTHON:-$lq/.venv/bin/python3}
LIVE_URL=${LIVE_URL:-https://landquery-mcp.seal-relay.workers.dev/mcp}
PORT=8799
WAIT=${LQ_LIVE_WAIT:-180}; POLL=${LQ_LIVE_POLL:-5}; CONFIRM=${LQ_LIVE_CONFIRM:-3}
[ "${LQ_FREE_DEPLOY:-}" = yes ] || { echo "not deploying: set LQ_FREE_DEPLOY=yes"; exit 1; }
exec 9>"$here/.deploy.lock"; flock -n 9 || { echo "another deploy.sh is running"; exit 1; }
[ -z "$(git -C "$lq" status --porcelain -- service/free service/landquery.py service/area_text.py service/catalogue.py)" ] \
  || { echo "not deploying: the service's code has uncommitted or untracked changes"; exit 1; }
commit=$(git -C "$lq" rev-parse --short HEAD)
if curl -s -m 2 -o /dev/null "http://127.0.0.1:$PORT/"; then echo "port $PORT is in use (an old dev server?)"; exit 1; fi
# a previous run cut short: its saved files are the last good ones
if [ -d "$here/public.prev" ]; then rm -rf "$here/public"; mv "$here/public.prev" "$here/public"; fi
dev=; done_ok=
cleanup() {
  [ -n "$dev" ] && kill "$dev" 2>/dev/null
  rm -rf "$here/public.new"
  if [ -z "$done_ok" ] && [ -d "$here/public.prev" ]; then rm -rf "$here/public"; mv "$here/public.prev" "$here/public"; echo "previous files restored"; fi
  rm -rf "$here/public.prev"
}
trap cleanup EXIT
# build beside the live files (never in /tmp: about 1.3 GB), then swap
"$PY" "$lq/service/free/build_cells.py" "$res" "$here/public.new"
[ -d "$here/public" ] && mv "$here/public" "$here/public.prev"
mv "$here/public.new" "$here/public"
( cd "$here" && exec "$W" dev --local --port $PORT --ip 127.0.0.1 > "$here/.dev.log" 2>&1 ) & dev=$!
for i in $(seq 1 60); do curl -sf -m 2 "http://127.0.0.1:$PORT/health" >/dev/null && break; sleep 2; done
"$PY" "$lq/service/free/test_free.py" "$res" "http://127.0.0.1:$PORT/mcp" 100 || { echo "local test failed: nothing deployed"; exit 1; }
kill "$dev"; wait "$dev" 2>/dev/null || true; dev=
deploy_id="$commit-$(date -u +%Y%m%dT%H%M%SZ)-$$-$RANDOM"
rollback() {
  echo "$1: rolling the Worker back"
  ( cd "$here" && "$W" rollback --message "$2 for $commit" -y ) || echo "ROLLBACK FAILED: roll back by hand"
  exit 2
}
( cd "$here" && "$W" deploy --message "land-query $commit" --var "DEPLOY_ID:$deploy_id" ) || { echo "wrangler deploy failed"; exit 1; }
# wait until the live Worker answers as the new version (LQ_LIVE_CONFIRM times in a row), at most LQ_LIVE_WAIT seconds
health="${LIVE_URL%/mcp}/health"; t0=$SECONDS; seen=0; got=
while :; do
  got=$(curl -s -m 10 -H 'cache-control: no-cache' -D - -o /dev/null "$health?d=$RANDOM" 2>/dev/null | tr -d '\r' \
        | awk -F': *' 'tolower($1) == "x-landquery-deploy" { print $2 }' | tail -1) || got=
  if [ "$got" = "$deploy_id" ]; then seen=$((seen + 1)); [ "$seen" -ge "$CONFIRM" ] && break; else seen=0; fi
  [ $((SECONDS - t0)) -ge "$WAIT" ] && rollback "NEW VERSION NOT LIVE after ${WAIT}s (last answer from deploy ${got:-none}, wanted $deploy_id)" "new version not live in ${WAIT}s"
  sleep "$POLL"
done
echo "new version live after $((SECONDS - t0))s ($deploy_id)"
"$PY" "$lq/service/free/test_free.py" "$res" "$LIVE_URL" 20 || rollback "LIVE CHECK FAILED" "live check failed"
done_ok=1
echo "deployed and checked $commit: $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["run"][:80])' "$here/public/meta.json")"
