# REPORT: free Worker deploy waits for the new version before its live check (T-26) (worker session, 5 Dec 2026)

Branch `worker/20261205-0608`, on top of `7ad2c714`. Code, tests and board only. I had no network, so nothing was
deployed. The brief also repeated the `hazards-prev` goal (national.yml). That is already on main, so I did nothing more
on it. `build_map.py` is not touched.

## The problem
On 5 Dec, `service/free/worker/deploy.sh` ran its live comparison (`test_free.py` against the workers.dev URL) right
after `wrangler deploy`. The old version was still answering, so it found 31 differences and rolled back. A re-run a few
minutes later found 0.

## What changed
1. **Each deploy has its own id.** deploy.sh makes `<commit>-<UTC time>-<pid>-<random>` and deploys with
   `wrangler deploy --var DEPLOY_ID:<id>`. The id is per deploy, not per data run: a code-only redeploy of the same
   run still gets a new id, so the old version cannot pass for the new one. (The `run` in meta.json would not tell
   these apart.)
2. **The Worker names its deploy** (`worker/src/index.js`). `GET /health` still answers `ok`, and now has the header
   `x-landquery-deploy: <DEPLOY_ID>` (`none` when not set, as in local `wrangler dev`) and `cache-control: no-store`.
   Nothing else in the Worker changed.
3. **deploy.sh waits, then checks.**
   - After deploying it polls `<LIVE_URL without /mcp>/health` (no-cache header and a random query string).
   - The comparison starts only after **3 answers in a row** carry the new id. A rollout can mix versions; any old
     answer resets the count to 0.
   - The time limit is 180 s. If the new id has not shown by then, it rolls back and stops (exit 2) with
     `NEW VERSION NOT LIVE after 180s (last answer from deploy <id or none>, wanted <id>): rolling the Worker back`.
     It does not compare against the old version.
   - Once the new version is confirmed live, `test_free.py`'s live comparison runs **once**. Any failure means
     `LIVE CHECK FAILED: rolling the Worker back` and exit 2, as before. Real differences are not retried.
   - Both rollbacks leave `public/` as it was before (the existing cleanup).
   - Settings you can change: `LQ_LIVE_WAIT` (180), `LQ_LIVE_POLL` (5 s), `LQ_LIVE_CONFIRM` (3).
4. **Tests** (`service/free/test_deploy.py`, 6 new). A copy of deploy.sh runs in a throwaway git repo with stand-ins:
   wrangler (dev, deploy, rollback), python (build_cells.py, test_free.py) and curl. The curl stand-in plays both the
   local dev server and the live edge. This sandbox allows no sockets, not even loopback, so a local HTTP server could
   not be used. The cases:
   - new version visible at once: compared after 3 polls, kept;
   - visible after 7 old answers: compared after poll 10, kept;
   - mixed rollout (new, new, old, new, old, new, new, ...): compared only after 3 in a row (poll 8);
   - never visible: rolled back, no comparison, clear message, `public/` restored;
   - visible but with differences: compared once against the new version, rolled back at once, `public/` restored;
   - the Worker's `/health` header, checked in node with and without `DEPLOY_ID`.
   Against the old deploy.sh, the 5 deploy cases fail. Only the Worker header test passes there, since it checks
   index.js.
5. Board: the T-26 line in TASKS.md.

## How I checked it
- `pytest service/free/test_deploy.py`: 6 passed (5 s). With the old deploy.sh: 5 failed.
- `pytest service/free service/test_service.py site/test_site.py`: 109 passed (36 s).
- The existing deploy.sh test (test_service.py, which replaces deploy.sh with a stand-in in its own temp repo) is
  unchanged and passes.

## Needs lead
- **First real deploy.** I could not run wrangler here. I believe `wrangler deploy --var KEY:VALUE` is a real flag in
  wrangler 3 and 4, but I could not confirm it. On the next `LQ_FREE_DEPLOY=yes deploy.sh`, look for the line
  `new version live after Ns (<id>)`. If wrangler rejects `--var`, the deploy stops before anything changes ("wrangler
  deploy failed").
- The wait adds about 15 s or more to each deploy (3 polls 5 s apart), and up to 3 minutes when the rollout is slow.
