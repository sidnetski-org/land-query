# The weekly map publish, on Sid's laptop

The map page (gh-pages branch, landquery.sidnetski.com) and its whole-country data (Cloudflare Workers static
assets, service/data-worker) are built and published from Sid's laptop by `site/publish_full.sh`, not by Actions
(the old pages.yml, which aimed at the owner's R2 plan, is gone; no keys on GitHub).

- `landquery-publish.timer`: Tuesday 02:20 NZ; build ~32 min, upload ~7 min, done before the laptop's 04:00
  update restart (the laptop's reboot guard also postpones that restart while the job runs).
- Installed as systemd user units in `~/.config/systemd/user/`; these are copies for the record.
- It draws the national index in `~/work/projects/land-query-national` (LQ_NATIONAL). When national.yml publishes a
  newer index to land-query-data, that folder must be refreshed first (not automatic yet).
