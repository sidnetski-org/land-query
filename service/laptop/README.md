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
