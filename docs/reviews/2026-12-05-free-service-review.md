# Free query service: fresh-eyes review, 5 Dec 2026 (Fable 5.2, read-only, before first deploy)

Reading is done (all nine files plus `area_text.py` and the wrangler version); here is the review. Nothing was run: every finding is from reading the code, and the CPU figures are estimates, not measurements.

## High

**1. Every search probably exceeds the 10 ms CPU limit** — `worker/src/index.js:82`, `:134`
- `cells.json` (about 10,000 entries, roughly 1.5 MB by my estimate) is fetched and parsed on every search, before any cell is read.
- A search or a many-cell appellation lookup then parses up to 8 cells of up to 0.58 MiB each, about 4.6 MB of JSON.
- Failure: searches in towns return Cloudflare error 1102 instead of an answer, while the local test passes because `wrangler dev` has no CPU limit.
- Fix:
  - Shrink the index: drop the unused `box` field, round `pbox` to whole metres, store as arrays.
  - Cache the parsed index in a module global, as `META` is at `:231`.
  - Lower `CELL_MAX` (the design said 300, `build_cells.py:21` has 700) or `MAX_CELLS`.
  - Measure with `wrangler tail` on a preview deploy before announcing.

**2. No rate limit, and the daily request quota is account-wide** — `worker/wrangler.toml:7`
- The free plan's 100,000 requests a day cover every Worker on the account.
- Failure: one crawler or loop against `/mcp` uses up the day, and seal-relay (the owner channel), landquery-data and the other sites fail until midnight UTC, if they are on the same account as `deploy.sh:3` suggests.
- Fix: serve it on a custom domain with a free rate-limiting rule and set `workers_dev = false`, or put it on a separate Cloudflare account.

## Medium

**3. Prototype names are accepted as ops** — `index.js:111`
- `OPS[op]` is truthy for `"constructor"`, `"toString"`, `"valueOf"`, `"__proto__"` and `"hasOwnProperty"`.
- Failure: `{"column":"area_m2","op":"constructor","value":1}` becomes an always-true condition instead of "unknown op"; `"__proto__"` and `"hasOwnProperty"` throw a TypeError and return the generic "could not answer" error.
- No data leak: the withheld and decile checks run first.
- Fix: `Object.hasOwn(OPS, op)` or a `Map`, plus a regression test.

**4. The decile rule is literal only, and its list is duplicated** — `index.js:9`, `landquery.py:23`
- `mb2023` and `sa2_2023` are filterable. NZDep2023 is public per area, so `mb2023 in [decile-10 meshblocks]` within a box is a decile search.
- A search with `columns:["nzdep_decile"]` returns 500 deciles a call for client-side filtering.
- Both hold for `landquery.py` too, so the free service exposes nothing extra, but the stated aim ("cannot list addresses by deprivation") is not met by either.
- The Worker's list is a hand copy with no test that the two are equal.
- Fix:
  - Write `NOT_FILTERABLE` into `meta.json` from `landquery.py` and read it in the Worker.
  - Decide whether `mb2023` and `sa2_2023` join the list.
  - Decide whether `search` should return the decile at all, or only `parcel`.

**5. `columns` handling differs from the reference** — `index.js:89-96`, `:130` against `landquery.py:224-231`, `:149`
- More than 20 columns: the Worker returns all served columns, Python returns the ones asked for.
- `columns: []`: the Worker returns rows with empty `values` and a 500-row cap, Python returns all columns with a 100-row cap.
- Error text differs: `unknown column 'x'` against `unknown columns: ['x']`, and likewise for withheld columns.
- Fix: return `[...columns]` as Python does, treat an empty list as null, match the messages, and add tests.

**6. `in` with many values is a CPU blowup** — `index.js:114`
- `v.some(...)` runs per row: 1,000 values over about 5,600 rows is 5.6 million calls.
- Failure: a valid request is killed with error 1102.
- Fix: build one `Set` per value type once and test with `set.has(x)`.

**7. The body cap is checked after the whole body is read** — `index.js:240-243`
- A chunked request has no `content-length`, so `req.text()` buffers the whole body first.
- `text.length` counts UTF-16 units, not bytes.
- Fix: read `req.body` with a byte counter and stop at 64 KiB.

**8. `test_free.py` hides Worker errors on boxes** — `test_free.py:69`
- `if "error" in w: continue` skips any error, including "the service could not answer".
- `checked` can be 0 and the script still exits 0.
- Fix: skip only the "too many parcels" refusal, count anything else as a difference, and fail if fewer than about half the boxes were compared.

**9. Nothing is checked after the deploy** — `deploy.sh:18-19`
- The script prints "deployed" without one request to the live URL.
- Fix, after `wrangler deploy`:
  - Run `test_free.py` against the live `/mcp` with a small N.
  - Assert that `/meta.json`, `/cells.json` and `/cells/r.json` return 404, which proves `run_worker_first` holds (wrangler 4.170.0 supports it).
  - Add the site to `health-check.py`.

**10. No terms, warranty notice or contact** — `index.js:238`, `build_cells.py:102`
- Attribution is good: sources and licence on every answer, credit and "changed by" in `area`, and `licence_note` in `about`.
- Missing: nothing on the 404 page or in `about` says "no warranty" or links terms and a contact, which your own-site rule asks for.
- Fix: a plain-text `GET /` with attribution, a terms link and a contact, and the same link in `about`.

## Low

- **False truncation note** — `index.js:67-68`: `keys.length >= MAX_CELLS` is evaluated after the slice, so exactly 8 cells gives the "only the first 8" note wrongly. Fix: compute `truncated = keys.length > MAX_CELLS` before slicing.
- **Partial answers for spread-out appellations** — `index.js:67`: an appellation with 9 to 20 parcels in 9 or more cells is answered in full by Python and partially here. Fix: store `[unit_id, cell]` pairs in `names/`, read the cells of the lowest 20 ids, and report the true total.
- **Uncaught errors** — `index.js:218`, `:222`, `:232`: `meta(env)` runs outside the try, and a missing `meta.json` gives null then a TypeError and a Cloudflare 1101 page. Fix: wrap it and return a JSON-RPC error.
- **`op: null`** — `index.js:101`: `cond.op ?? "="` reads null as `=`, where Python refuses it.
- **`contains` on numbers** — `index.js:118`: `String(3)` is `"3"`, where DuckDB's cast gives `3.0`, so `contains "."` differs. Fix: refuse `contains` on number columns or document it.
- **`has_class` is missing** — `index.js:119`: correct for the national index (`server.py:64` leaves it out too), but worth a comment.
- **Dead code and stale wording** — `index.js:5`, `:11`, `:13`, `:197`: `WHOLE` and `FIXED` are unused, and "about 300 parcels" should say 700. The design doc's "paging by cell" was not built.
- **No per-cell size check** — `build_cells.py:54`, `:126`: 50 m cells may hold any number of stacked titles and the only check is 24 MiB. Fix: fail the build if any cell passes about 1 MiB.
- **Missing bbox columns fail silently** — `index.js:137`: if the `bbox_*` columns ever leave the served set, every search returns nothing. Fix: assert in `build_cells.py` that they are in `cols`.
- **Temp build location** — `deploy.sh:11-13`: the roughly 3.7 GB build goes to `mktemp -d`; if `/tmp` is tmpfs it fills RAM, and the fallback `cp -a` doubles it. Fix: build into `$here/public.new` and `mv` it into place.
- **Untested files left behind** — `deploy.sh:13`: `public/` is replaced before the test, so a failed test leaves untested files where a manual `wrangler deploy` would ship them.
- **Stale dev server** — `deploy.sh:14-17`: `$dev` is the subshell's PID, so `kill` may leave workerd running on port 8799, and the next run could then test the old server. Fix: use `exec` inside the subshell and check the port is free first.
- **No account pin or clean-tree check** — `wrangler.toml`, `deploy.sh`: there is no `account_id`, and nothing checks that `index.js` matches the reviewed commit.
- **Subdomain name is public** — `wrangler.toml:7`: the workers.dev URL shows the account's subdomain; check that against the anonymity rule.

## Missing tests

- **HTTP layer:** bad JSON, batch, oversized and chunked bodies, GET, notification, unknown method and tool, non-object `params`, and `initialize` (`test_free.py:9` imports `instructions` but never compares it).
- **Decile refusal:** over HTTP on the real build, and equality of the two `NOT_FILTERABLE` lists.
- **Ops:** `=`, `!=`, `in` and `contains`, text columns, and prototype-name ops.
- **Columns:** `[]`, more than 20, unknown and withheld.
- **Appellations:** macrons (CRC-32 parity on non-ASCII) and the truncated note.
- **Limits:** boxes over 20 km and over 8 cells, and `offset` bounds.

## Checked and sound

- **Path traversal:** no user text reaches an asset path. Ids are safe non-negative integers modulo a constant, names go through CRC-32, and cell and block keys come from the build.
- **Withheld columns:** they never enter the cell files or `column_meta`.
- **Box handling:** validation matches Python, and the `pbox` cell selection is correct for parcels assigned by centre.
- **Build:** it fails loudly on duplicate ids or a miscount.

Verdict: not ready to deploy. Fix 1 (measure CPU), 2, 3, 5, 8 and 9 first, and take 4 to the owner as a decision.

## Outcomes (Sid, written on Opus, 5 Dec)

- **1 CPU:** `cells.json` (1.5 MB, 14 ms to parse on the laptop) replaced by `idx/` squares (20 km at first: 2,671 files, largest 33 KB; 40 km once the cells changed, below). A request reads cells holding at most 1,500 parcels (`max_read`), so it no longer reads up to 8 × 700. Cells over 1 MiB stop the build. Still to do: measure on Cloudflare with `wrangler tail`.
- **2 Shared daily quota:** not fixed yet. Before the service is announced, it moves to `landquery.sidnetski.com/mcp` behind a rate-limiting rule, with `workers_dev = false`. That needs a Cloudflare token with WAF rights (dashboard, owner present). Until then it is not announced or linked anywhere.
- **3 Prototype names as ops:** ops are a `Map`. Tested (constructor, `__proto__`, hasOwnProperty).
- **4 Decile:** `mb2023` is not a search condition either. A search no longer returns `nzdep_decile`; only `parcel` shows it. Both lists live in landquery.py (`NOT_FILTERABLE`, `PARCEL_ONLY`) and reach the Worker through meta.json, the same as the owner's pending morning question, option a (reversible). SA2 stays filterable, because an SA2 holds many deciles.
- **5 `columns`:** these match landquery.py: empty means all, more than 20 means those columns, and the messages are the same. Compared in test_free.
- **6 `in`:** one Set lookup a row.
- **7 Body:** read as a byte-counted stream, stopped at 64 KiB. A chunked request is tested.
- **8 test_free:** only the free service's own refusal is skipped. It fails when fewer than half the boxes are compared, and it compares "Crown Land" and a macron appellation (exact total, rows a prefix of Python's).
- **9 After deploy:** deploy.sh takes `LIVE_URL` and re-runs test_free against the live Worker. test_free also checks that no static file is served directly.
- **10 Notice:** `GET /` (and a browser's GET on /mcp) gives a plain notice: information only, not advice, check before relying, no warranty, credit, contact. `about` has the same caution and a contact. A terms page for the whole site is a separate task.
- **Low:**
  - These are fixed: the false truncation note (rewritten), appellations spread over many cells (names files hold the exact total and the first 20 ids with their cells; cut-short answers say so and never show a later parcel in a missing one's place), uncaught errors (JSON-RPC error, never Cloudflare's page), `op: null`, `contains` on numbers (refused in both, text columns only), dead code and stale wording, the per-cell size check, the bbox-columns check.
  - Also fixed in deploy.sh: the build is made beside the live files and swapped only after the local test passes, the dev server is stopped with `exec`, the port is checked first, a clean tree is required, and the account is pinned.
  - The workers.dev subdomain is the one seal-relay already uses, so nothing new is revealed.

## Re-review of the fixes (Fable 5.2, 5 Dec 02:33)

Reading is finished; nothing was run, so every finding below is from the code alone. The fixes to the appellation cut-short logic, the idx squares (including negative coordinates and boxes on square edges) and the body reader are sound, but there is one new bug and several gaps.

### High

**1. CPU is still unmeasured, and the budget is thin** — `build_cells.py:30`, `index.js:172`, `index.js:270`
- 1,500 parcels at about 1 KB a row is about 1.5 MB, or 6 ms to parse by the author's own laptop figure.
- The answer is then serialised twice (`JSON.stringify(out)` plus `structuredContent`), which for 100 rows of all columns is roughly 0.5 MB more.
- Failure: searches near the budget return Cloudflare error 1102, and the local test cannot see it because `wrangler dev` has no CPU limit.
- Fix: measure with `wrangler tail` on a deploy before relying on 1,500, and lower `MAX_READ` to fit.

**2. The shared daily quota is still open** — `wrangler.toml:10`
- `workers_dev = true` with no rate limit, as the outcomes admit.
- Failure: one crawler uses the account's daily requests and takes seal-relay down with it.
- Fix: as planned (custom domain, rate rule, `workers_dev = false`) before any link or announcement.

### Medium

**3. New: a huge coordinate loops forever** — `index.js:109-110`
- `bbox: [2e20, 0, 2e20, 0]` passes every check (finite, zero width).
- `gx` is then above 2^53, so `gx++` changes nothing and the loop pushes tile names until the CPU or memory limit.
- Failure: error 1102 on Cloudflare, and a hung or out-of-memory dev server locally; Python returns an empty answer.
- Fix: compute the four square numbers once and return no cells when any coordinate is outside a sane range (say |v| > 1e8), plus a regression test.

**4. The decile can still be listed through search via `mb2023`** — `landquery.py:26`, `index.js:120`
- `PARCEL_ONLY` holds only `nzdep_decile`, so `mb2023` is in a search's default rows and can be asked for with `columns: ["mb2023"]`.
- The comment at `landquery.py:24-25` itself says a meshblock code is a decile.
- Failure: 500 parcels a call with meshblock codes, joined to the public NZDep2023 meshblock table, is the list the rule is meant to prevent.
- Fix: add `mb2023` to `PARCEL_ONLY`, with a test in both suites.
- Remaining by design: search gives ids and `parcel` gives the decile one id at a time, so only the rate limit (finding 2) slows enumeration.
- I found no other route: the filter check runs before every op (`index.js:141`), and `area` is added only in `parcel`.

**5. Type mismatches silently return nothing** — `index.js:143`, `:148`, `:221`
- `{"column":"unit_id","op":"=","value":"123"}` gives total 0 here. DuckDB should cast the text and find the parcel, or return an error if it cannot (not run).
- Failure: a client that sends numbers as text gets a confident "no parcels".
- Fix: refuse with a QueryError when the value's type does not match the column (`meta.text_columns` already tells text from number), and add a test.

**6. The "too many parcels" refusal can be permanent for a spot** — `index.js:113`, `:172`
- The budget counts every cell whose parcel box meets the bbox, and one long parcel (a river or rail corridor) stretches its cell's box widely.
- Failure: a 100 m box where three 700-parcel cells overlap, or any box touching a stacked-title cell over 1,500, is refused however small it gets, while the message says "use a smaller bbox".
- `test_free.py:121` skips these and tolerates up to half the boxes, so the rate is invisible.
- Fix: print the refused share in the test, fail above a set rate, and have the build report how much area is unreachable.

**7. Possible subrequest limit** — `index.js:112`, `:174`, `:194`
- A rural 20 km box can meet dozens of small cells, plus 4 idx files and one prov file per block.
- If asset-binding fetches count toward the free plan's 50 subrequests (I have not confirmed this), the request fails with the generic error, and only on Cloudflare.
- Fix: check the limit, and refuse above a fixed cell count with a clear message.

**8. deploy.sh loses the previous files on most failure paths** — `deploy.sh:18`, `:33`, `:36`
- `cleanup` deletes `public.prev` on every exit; only the failed-local-test branch restores it.
- Failure paths:
  - Ctrl-C or SIGTERM during the test leaves untested files in `public/` with the old ones gone.
  - A failed `wrangler deploy` leaves `public/` no longer matching what is live.
  - A failed live check (exit 2) leaves the broken version live, with no rollback and no old files.
- Fix:
  - Restore `public.prev` in the trap unless a "deployed and verified" flag is set.
  - Run `wrangler rollback` when the live check fails.
  - At start, restore a leftover `public.prev` instead of deleting it (`:21`).

**9. The live check is optional** — `deploy.sh:35`
- Without `LIVE_URL` the script prints "deployed" unchecked, which is the earlier finding 9 again.
- Fix: default it to the Worker's URL, or refuse to run without it.

### Low

- **Clean-tree check misses a file** — `deploy.sh:13`: it names `service/server_text.py`, but the file is `service/free/server_text.py`, so uncommitted instruction text can ship. Untracked files and `test_free.py` are not checked either. Fix: correct the path and add `service/free`.
- **Fails open on an old meta.json** — `index.js:30`: missing `not_filterable`, `parcel_only` or `max_read` gives empty sets and no budget. Fix: throw if any is missing.
- **`has_class` message** — `index.js:157`: the refusal lists `has_class` as an op to use. Fix: drop it from the list in both services for the national index.
- **Small differences from landquery.py:**
  - `columns: ""` or `0` and `where: {}` are refused here and read as empty in Python (`index.js:121`, `:163`).
  - `appellation: []` gives an empty answer here and an error in Python (`index.js:53`).
  - The bbox is checked before `columns` here, after in Python.
  - `op` in the "takes a single value" message is not quoted Python's way (`index.js:136`).
- **GET** — `index.js:324-328`: `HEAD /` returns 404, and GET `/mcp` without the event-stream header returns 200 text where the MCP spec expects 405. Fix: answer HEAD, or note the choice.
- **Tests:**
  - "Māori Freehold Land" proves CRC parity only if it exists in the data (`test_free.py:104`). Fix: assert its total is above 0.
  - There is no explicit test for a box on a 20 km line, negative coordinates or finding 3.
  - `ok_box` is undefined when no box is compared (`:134`).
  - The chunked test may hit a broken pipe if the server answers early (`:42-46`).
- **No lock** — `deploy.sh`: two runs can overlap. Fix: `flock`.

### Checked and sound

- **Appellation cut-short** (`index.js:72-84`): ids are read in order, the `unit_id < cutoff` condition stops a later parcel filling a gap, and the total is exact.
- **Idx squares**: build and Worker both use floor division, so negative coordinates and boxes on square edges always share a square; a box touches at most 4.
- **Body reader**: byte-counted, cancels at 64 KiB, and handles a missing body.
- **Errors**: `meta()` failures become JSON-RPC errors; ops are a `Map`; `in` uses a `Set`.
- **`_columns`**: messages and row caps match Python for lists.

Verdict: not ready to announce — fix 3, 4, 5, 8 and 9, measure CPU (1) and settle the quota (2) first; the rest can follow.

### Outcomes of the re-review (Sid, written on Opus, 5 Dec)

- **1 CPU, measured:** deployed unannounced to workers.dev and measured with `wrangler tail`.
  - Searches took 0 to 3 ms. "Crown Land" (reading about 1,500 parcels) took 8 ms and a parcel by id took 3 ms.
  - `MAX_READ` is lowered to 1,400 for margin.
  - The measurement also showed finding 6 at its worst: a 100 m box in central Auckland was refused (1,641 parcels read for 30 hits), because roads stretched the quadtree cells' parcel boxes to about 1.1 km.
- **6 Over-reading:** index squares are now 40 km (20 km squares made 6,663 files with the new cells, over the limit), and cells are 170 parcels each, consecutive along a Hilbert curve through the box centres; the quadtree is gone.
  - Simulated on the real index (`sim/chunk_sim.py`, 400 points within 1.5 km of five city centres), 100 m boxes go from 95% to 100% within budget and 300 m boxes from 82% to about 97%.
  - Grouping by parcel size class was tried and made things worse.
  - test_free now prints the refused share and fails above a fifth.
- **2 Quota:** unchanged; the service stays unannounced until the route and the rate-limiting rule exist.
  - Also found: Cloudflare refuses Python-urllib's default user agent on workers.dev (error 1010), while node, undici, httpx, axios and curl pass. Check this on the custom domain, where the zone's settings decide.
- **3 Huge coordinates:** a bbox with any value beyond 1e8 m reads no squares (an empty answer, as in Python). Tested.
- **4 `mb2023`:** now in `PARCEL_ONLY` as well, so a search neither returns it nor filters by it. Tested in both suites.
- **5 Kinds:** both services refuse a value whose kind (text, number, true/false) differs from its column's, in `in` too. Python used to cast '7' to 7. Tested in both suites.
- **7 Subrequests:** asset reads through the ASSETS binding are not outgoing subrequests as far as I know (unconfirmed). The live rural 20 km box worked.
- **8, 9 deploy.sh:**
  - Every failure restores the previous files.
  - A failed live check runs `wrangler rollback`, and the live check always runs (default URL).
  - A leftover `public.prev` from an earlier cut-short run is restored first.
  - Concurrent runs are locked out with flock.
  - The clean-tree check covers all of `service/free` and untracked files.
- **Low:**
  - meta.json without the new lists fails closed; HEAD `/` answers.
  - The test asserts the macron appellation exists and that `ok_box` is set, tolerates an early 413 on the chunked body, and covers negative coordinates, a point on a square's corner and far boxes.
  - `has_class` stays in the message as in Python (no change).
  - GET `/mcp` without the event-stream header returns the notice: a deliberate choice for browsers, since MCP clients ask for the stream.

### Measured on Cloudflare after the fixes (5 Dec, about 03:30)

- **Format:** cells are text lines with a box-and-id prefix, and a row is parsed only when it can match (4.5 times less parsing on the laptop). Each answer is serialised once.
- **Answers:** central Auckland now gives 10 parcels in a 100 m box, 30 in 200 m, 87 in 300 m, and 173 in 400 m (first 100 rows). The same boxes were all refused before.
- **CPU per request (`wrangler tail`):** 3 to 10 ms, with no CPU-limit error in about 35 requests. `MAX_READ` stays at 1,400, because 1,200 refused 44% of 400 m boxes.
- **Margin:** thin. A fixed share (meta, the index squares, decoding the cell text) costs about 4 ms even for a 100 m box. If CPU-limit errors (1102) appear once it is used, lower `max_read` or slim the rows (about 650 bytes a parcel, many empty columns).
- **Deploys:** deploy.sh's live check rolled back one deploy after a dropped TLS handshake (test_free now retries those), and refused one local build at `max_read` 1,200.
