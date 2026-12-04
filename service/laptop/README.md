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

## The monthly conservation land fetch (T-139)

- `landquery-conservation-fetch.timer`: the 1st of each month, 01:00 NZ (before the tsunami 01:30 and liquefaction
  01:45 fetches on the 1st, the walking refresh on the 2nd at 01:15, and the 02:20 publish). Runs
  `pipeline/conservation.py fetch ~/work/projects/land-query-conservation`: DOC's Public Conservation Land layer
  (CC BY 4.0, about 11,000 polygons) into `lands.parquet` and `lands.json`. A read that fails, is malformed (an
  unknown Type, the licence gone from the layer's description) or shrinks under half keeps last month's lands, marked
  stale, and every parcel's note then says "as of" their date. The fetch does not place parcels: the next publish does
  (`site/publish_full.sh`, about 10 minutes for the whole country), as it does for tsunami and liquefaction.

## The monthly DOC tracks fetch (T-139)

- `landquery-tracks-fetch.timer`: the 1st of each month, 01:10 NZ (after the conservation land fetch at 01:00). Runs
  `pipeline/tracks.py fetch ~/work/projects/land-query-tracks`: DOC's Tracks layer (DOC_Tracks_Open_Data, CC BY 4.0,
  about 3,300 lines) into `tracks.parquet` and `tracks.json`. A read that fails, is malformed (an unknown type, the
  licence gone from the item's licenseInfo, an item titled deprecated) or shrinks under half (count or length) keeps
  last month's tracks, marked stale; the page and every note then say "as of" their date. The fetch does not place
  parcels: the next publish does (`site/publish_full.sh`), as for conservation land.

