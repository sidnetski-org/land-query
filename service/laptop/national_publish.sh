#!/usr/bin/env bash
# Bring a new national index from Actions to the private repository and the laptop (D-27, D-29):
#   service/laptop/national_publish.sh [--run RUN_ID] [--force] [--dry-run]
# national.yml (public sidnetski-org/land-query) builds the index and keeps it as the run's `national-index` artifact
# (30 days; title columns already dropped by national_merge.py). This script, on the laptop:
# 1. picks the newest successful national.yml run (or --run), and stops quietly if the laptop already has it;
# 2. downloads the artifact, strips it again (public_strip.py, belt and braces) and compares it with the current
#    index (national_compare.py); if a check fails it stops (exit 3) and the index waits for a person, who looks and
#    runs this again with --force (D-27: the first index after a review is always published by a person);
# 3. publishes it as a release `national-DATE-RUN` in the private sidnetski-org/land-query-data;
# 4. swaps it into LQ_NATIONAL (the previous one kept as LQ_NATIONAL.prev), where publish_full.sh draws the map from.
# Run before each weekly map publish (landquery-publish.service, ExecStartPre, failures there do not stop the map).
set -euo pipefail
LQ=${LQ:-$HOME/work/projects/land-query}
NAT=${LQ_NATIONAL:-$HOME/work/projects/land-query-national}
CODE=sidnetski-org/land-query DATA=sidnetski-org/land-query-data
run="" force=0 dry=0
while [ $# -gt 0 ]; do
  case "$1" in --run) run=$2; shift;; --force) force=1;; --dry-run) dry=1;; *) echo "unknown: $1"; exit 2;; esac; shift
done
have=$(cat "$NAT/RUN_ID" 2>/dev/null || true)
art() { gh-sid api "repos/$CODE/actions/runs/$1/artifacts" --jq '.artifacts[] | select(.name=="national-index" and (.expired|not)) | .id' | grep -q .; }
if [ -z "$run" ]; then   # the newest successful run that left an index (a publish-only or bulk-test run leaves none)
  for r in $(gh-sid api "repos/$CODE/actions/workflows/national.yml/runs?status=success&per_page=20" --jq '.workflow_runs[].id'); do
    art "$r" && { run=$r; break; }
  done
  [ -n "$run" ] || { echo "no successful national.yml run with an index"; exit 0; }
else art "$run" || { echo "run $run has no national-index artifact (expired, or built no index)"; exit 1; }
fi
[ "$run" != "$have" ] || { echo "already have run $run"; exit 0; }

new="$NAT.new"; rm -rf "$new"; mkdir -p "$new"
trap 'rm -rf "$new"' EXIT
gh-sid run download "$run" -R "$CODE" -n national-index -D "$new"
[ -s "$new/index.parquet" ] && [ -s "$new/provenance.json" ] && [ -s "$new/run.json" ] || { echo "artifact incomplete"; exit 1; }
( source "$LQ/.venv/bin/activate"
  python3 "$LQ/pipeline/public_strip.py" "$new"
  if [ -s "$NAT/index.parquet" ]; then
    python3 "$LQ/pipeline/national_compare.py" "$NAT/index.parquet" "$new/index.parquet"
  else echo "no current index to compare with"; exit 1; fi ) || {
  [ $force = 1 ] || { msg="land-query: national index run $run failed the comparison (or nothing to compare): not published; look, then service/laptop/national_publish.sh --run $run --force"
    echo "$msg"; [ -t 1 ] || grep -qF "run $run failed" "$HOME/work/NEXT.md" 2>/dev/null || echo "- $msg" >> "$HOME/work/NEXT.md"   # under the timer: the idle nudge shows it to Sid
    exit 3; }
  echo "checks failed; publishing anyway (--force)"; }
[ $dry = 0 ] || { echo "dry run: would publish run $run"; exit 0; }

tag="national-$(date -u +%Y-%m-%d)-$run"
commit=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['commit'])" "$new/provenance.json")
notes="Every primary parcel in New Zealand, from LINZ data (CC BY 4.0; attribute Land Information New Zealand) with district boundaries from Stats NZ (CC BY 4.0; attribute Stats NZ) and elevation including Geographx's 8 m model. Built from $commit by run $run of $CODE. Each tile's sources are in provenance.json; columns: SOURCES.md; counts: run.json."
gh-sid release view "$tag" -R "$DATA" >/dev/null 2>&1 \
  || gh-sid release create "$tag" "$new/index.parquet" "$new/provenance.json" "$new/run.json" -R "$DATA" \
       --title "National index $(date -u +%Y-%m-%d)" --notes "$notes"
printf '%s\n' "$notes" "" "Release $tag in $DATA, $(date -u +%FT%TZ)." > "$new/notes.md"
echo "$run" > "$new/RUN_ID"
trap - EXIT
rm -rf "$NAT.prev"; [ -d "$NAT" ] && mv "$NAT" "$NAT.prev"; mv "$new" "$NAT"
echo "published $tag; $NAT now holds run $run"
