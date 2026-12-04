# The weekly map publish, on Sid's laptop

The map page (gh-pages branch, landquery.sidnetski.com) and its whole-country data (Cloudflare Workers static
assets, service/data-worker) are built and published from Sid's laptop by `site/publish_full.sh`, not by Actions
(the old pages.yml, which aimed at the owner's R2 plan, is gone; no keys on GitHub).

- `landquery-publish.timer`: Tuesday 02:20 NZ; build ~32 min, upload ~7 min, done before the laptop's 04:00
  update restart (the laptop's reboot guard also postpones that restart while the job runs).
- Installed as systemd user units in `~/.config/systemd/user/`; these are copies for the record.
- It draws the national index in `~/work/projects/land-query-national` (LQ_NATIONAL). Before each publish,
  `national_publish.sh` (ExecStartPre; its failure never stops the map) takes the newest index national.yml built (a
  run artifact, kept 30 days), compares it with the current one, releases it in the private land-query-data and swaps
  it in (the previous one kept as `land-query-national.prev`). If the comparison fails it stops (exit 3) and the
  index waits for a person: look, then `national_publish.sh --run RUN --force` (D-30).

## The monthly walking refresh (T-135)

- `landquery-walk-refresh.timer`: the 2nd of each month, 01:15 NZ (before the 02:20 publish; the tsunami and
  liquefaction fetches run on the 1st). Runs `site/walk_refresh.sh`: Geofabrik's New Zealand extract and its md5;
  nothing more when the md5 equals the one in use; else a build into `land-query-walk/out.new`, checked against
  `out/walk.json` (`pipeline/walk_check.py`) and only then swapped in (`out.prev`, `osm/*.prev` kept). It holds the
  publish's lock for the whole run (waiting up to 90 min for a running publish), so the two never overlap. A failure
  keeps last month's file, exits non-zero and adds a line to `~/work/NEXT.md`.
- The ODbL release of each new file is not automatic: a person runs `site/walk_refresh.sh --release` (look first with
  `--release --dry-run`), then points the release link in `site/map.html` at the new tag.
