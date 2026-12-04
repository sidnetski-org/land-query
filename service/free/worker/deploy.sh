#!/usr/bin/env bash
# deploy.sh RESULTS_DIR: build the free query service's files from a prepared national index (prepare_national.py
# output) and deploy the Worker `landquery-mcp` on Sid's free Cloudflare account (no card). build_cells.py checks the
# free plan's limits (under 19,500 files, none over 24 MiB, no cell over 1 MiB). Before deploying, a local copy is
# compared with service/landquery.py (test_free.py); after deploying, the live one is (LIVE_URL, small N).
# Refuses unless LQ_FREE_DEPLOY=yes, and unless the service's code is committed (what ships is a reviewed commit).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); lq=$(cd "$here/../../.." && pwd); res=$(cd "$1" && pwd)
W=${WRANGLER:-$HOME/work/seal-relay/node_modules/.bin/wrangler}
PORT=8799
PY=${LQ_PYTHON:-$lq/.venv/bin/python3}   # a worktree has no .venv of its own: LQ_PYTHON=~/work/projects/land-query/.venv/bin/python3
[ "${LQ_FREE_DEPLOY:-}" = yes ] || { echo "not deploying: set LQ_FREE_DEPLOY=yes"; exit 1; }
git -C "$lq" diff --quiet HEAD -- service/free/worker/src service/free/worker/wrangler.toml service/free/build_cells.py \
  service/landquery.py service/area_text.py service/server_text.py service/catalogue.py \
  || { echo "not deploying: the service's code has uncommitted changes"; exit 1; }
commit=$(git -C "$lq" rev-parse --short HEAD)
if curl -s -m 2 -o /dev/null "http://127.0.0.1:$PORT/"; then echo "port $PORT is in use (an old dev server?)"; exit 1; fi
dev=
cleanup() { [ -n "$dev" ] && kill "$dev" 2>/dev/null; rm -rf "$here/public.new" "$here/public.prev"; }
trap cleanup EXIT
# build beside the live files (never in /tmp: about 1.3 GB), then swap; a failed test puts the previous files back
rm -rf "$here/public.new" "$here/public.prev"
"$PY" "$lq/service/free/build_cells.py" "$res" "$here/public.new"
[ -d "$here/public" ] && mv "$here/public" "$here/public.prev"
mv "$here/public.new" "$here/public"
( cd "$here" && exec "$W" dev --local --port $PORT --ip 127.0.0.1 > "$here/.dev.log" 2>&1 ) & dev=$!
for i in $(seq 1 60); do curl -sf -m 2 "http://127.0.0.1:$PORT/health" >/dev/null && break; sleep 2; done
if ! "$PY" "$lq/service/free/test_free.py" "$res" "http://127.0.0.1:$PORT/mcp" 100; then
  echo "local test failed: previous files restored, nothing deployed"
  rm -rf "$here/public"; [ -d "$here/public.prev" ] && mv "$here/public.prev" "$here/public"
  exit 1
fi
kill "$dev"; wait "$dev" 2>/dev/null || true; dev=
( cd "$here" && "$W" deploy --message "land-query $commit" )
echo "deployed $commit: $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["run"][:80])' "$here/public/meta.json")"
if [ -n "${LIVE_URL:-}" ]; then
  "$PY" "$lq/service/free/test_free.py" "$res" "$LIVE_URL" 20 || { echo "LIVE CHECK FAILED"; exit 2; }
fi
