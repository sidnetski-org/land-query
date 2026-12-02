#!/usr/bin/env bash
# deploy.sh SITE_DIR: publish SITE_DIR/data (a full-mode build_map.py output, LQ_FULL=1) as
# https://landquery-data.<account>.workers.dev/builds/<build>/..., where <build> is SITE_DIR/BUILD.txt.
# Only the newest build is kept (one Worker version holds at most 20,000 files): a page loaded before an update
# finds its data gone, and a reload fixes it.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd); site=$(cd "$1" && pwd); build=$(cat "$site/BUILD.txt")
n=$(find "$site/data" -type f | wc -l); [ "$n" -lt 19500 ] || { echo "too many files for the free plan: $n"; exit 1; }
big=$(find "$site/data" -type f -size +24M | head -1); [ -z "$big" ] || { echo "file over 24 MiB: $big"; exit 1; }
rm -rf "$here/public"; mkdir -p "$here/public/builds"
cp -al "$site/data" "$here/public/builds/$build" 2>/dev/null || cp -a "$site/data" "$here/public/builds/$build"
cat > "$here/public/_headers" <<'H'
/builds/*
  Access-Control-Allow-Origin: *
  Cache-Control: public, max-age=31536000, immutable
H
cd "$here" && "${WRANGLER:-$HOME/work/seal-relay/node_modules/.bin/wrangler}" deploy
echo "deployed build $build ($n files)"
