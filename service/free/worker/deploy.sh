#!/usr/bin/env bash
# deploy.sh RESULTS_DIR: build the free query service's files from a prepared national index (prepare_national.py
# output) and deploy the Worker `landquery-mcp` on Sid's free Cloudflare account (no card). Checks the free plan's
# limits (under 19,500 files, none over 24 MiB; build_cells.py checks too) and, before deploying, compares a local copy
# with service/landquery.py (test_free.py). NOT PUBLIC until its fresh-eyes review (project review rule): until then run
# only with LQ_FREE_DEPLOY=yes, set by hand.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); lq=$(cd "$here/../../.." && pwd); res=$(cd "$1" && pwd)
W=${WRANGLER:-$HOME/work/seal-relay/node_modules/.bin/wrangler}
[ "${LQ_FREE_DEPLOY:-}" = yes ] || { echo "not deploying: the free service waits for its review (set LQ_FREE_DEPLOY=yes)"; exit 1; }
tmp=$(mktemp -d); trap 'rm -rf "$tmp"; [ -n "${dev:-}" ] && kill "$dev" 2>/dev/null || true' EXIT
"$lq/.venv/bin/python3" "$lq/service/free/build_cells.py" "$res" "$tmp/cells"
rm -rf "$here/public"; cp -al "$tmp/cells" "$here/public" 2>/dev/null || cp -a "$tmp/cells" "$here/public"
( cd "$here" && "$W" dev --local --port 8799 --ip 127.0.0.1 > "$tmp/dev.log" 2>&1 ) & dev=$!
for i in $(seq 1 60); do curl -sf -m 2 http://127.0.0.1:8799/health >/dev/null && break; sleep 2; done
"$lq/.venv/bin/python3" "$lq/service/free/test_free.py" "$res" http://127.0.0.1:8799/mcp 100
kill "$dev"; dev=
( cd "$here" && "$W" deploy )
echo "deployed: $(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["run"][:80])' "$here/public/meta.json")"
