# Free service file count: packs (5 Dec 2026)

The free service published 17,377 static files on 5 Dec (14,530 cells, 1,730 idx squares, 400 ids, 400 names,
32 area_stats, 284 prov, meta.json). The Workers free plan allows 20,000 a deploy. With this change it is about
5,800 files on the same data, and the build stops over `MAX_FILES` = 8,000. Every answer is byte-identical.

## What changed

- **Cells**: 3 consecutive cells (along the Hilbert curve) to a file, `cells/<c // 3>.pack`. The cells themselves are
  unchanged.
- **idx squares**: 4 × 4 squares (160 km) to a file, `idx/<gx // 4>_<gy // 4>.pack`.
- **Provenance**: in 32 files by CRC-32 of the block id, `prov/<crc32 % 32>.pack`. The worker's first version had one
  `prov.pack`; on the stand-in that was 0.6 MB, fetched whole by every answer.
- **Pack format** (`build_cells.write_pack`): one JSON line `{member: [offset, length]}`, then the members' bytes. Each
  member's bytes are exactly the file it replaces.
- **Not packed**:
  - ids and names: one file a parcel lookup, and packing them would multiply the bytes each lookup parses.
  - area_stats: packing the 32 files 8 to a file saves 28 files and makes every parcel answer fetch 720 KB instead
    of 90 KB.
- **Worker** (`worker/src/index.js`): the Worker reads assets with `env.ASSETS.fetch` of the whole file (static assets
  have no Range reads). It now fetches a pack once per request (`Service._member`, cached per request) and decodes
  only the members it needs. `meta.json` gains `cell_pack`, `idx_block` and `prov_files`, and the Worker refuses a
  meta.json without them.

### Options weighed

- **A coarser cell grid where parcels are sparse, or bigger cells**: rejected. The refusal ("about N parcels") counts
  the parcels of the cells a box meets, so any change to the cells changes which boxes are refused and the number in
  the message. Answers would not stay identical.
- **Grouping by index square**: used for the idx squares, which are tiny (about 0.8 MB in all). For cells, squares are
  40 km, so packs would be far too large.
- **Merging area_stats**: not worth it (see above).
- **Packing cells**: the only lever that gets under 8,000.
  - 2 cells a pack: about 8,200 files on 5 Dec's data. No room.
  - 3 cells a pack: about 5,800.
  - 4 cells a pack: about 4,600, but fetches 2.4× the bytes at 400 m against 2.0× at 3 (sweep on the 2.47M stand-in).

## Numbers

### National stand-in: 2.47M parcels, worked out from counts

These were computed from the parcels' boxes (`service/perf/free_counts.py`, peak 0.8 GB), not built. The old count
matches a full old build of the same stand-in exactly (16,263 files, which had no area_stats). The density line also
matches that build's.

| | old | new |
|---|---|---|
| cells | 14,530 | 4,844 |
| idx | 463 | 40 |
| prov | 469 | 32 |
| ids + names + area_stats + meta | 833 | 833 |
| **total** | **16,295** | **5,749** |

- On 5 Dec's real data the same arithmetic gives about 4,844 + ≤ 150 idx packs + 800 + 32 + 32 + 1 ≈ **5,850**.
- 3M parcels would be at most 7,477 (`test_layout.test_a_national_build_fits_the_ceiling_with_room`).
- Largest file:
  - Stand-in: 0.84 MiB (a pack of 3 cells), against a largest cell of 0.28 MiB.
  - Real data: at most 3 × 0.44 MiB ≈ 1.3 MiB.
  - Bound: 3 × MAX_CELL_BYTES = 3 MiB, under 25 MiB.

Reads per box (2,000 density-check boxes a size; files are idx + cells, parcels stand for bytes; answered boxes):

| box | refused (both) | files old → new (mean / max) | parcels parsed (same both) | parcels fetched old → new (mean / max) |
|---|---|---|---|---|
| 100 m | 0.25% | 4.27 / 9 → 3.50 / 9 | 554 / 1,360 | 554 / 1,360 → 1,275 / 4,080 (2.35×) |
| 400 m | 6.65% | 6.14 / 10 → 4.39 / 9 | 870 / 1,360 | 870 / 1,360 → 1,722 / 4,080 (2.04×) |
| 1000 m | 72.5% | 5.60 / 10 → 4.05 / 8 | 777 / 1,360 | 777 / 1,360 → 1,549 / 3,570 (2.15×) |

### Built and compared: 500,000-parcel stand-in

Old (`04d4ad8b`) and new were built one after the other, then every query was run through each layout's own index.js
in node (`service/perf/free_layout.py`).

- Files: 4,673 → 1,856. Largest file: 0.28 MiB → 0.84 MiB.
- Density gate, identical in both: 100 m 0.5%, 400 m 8.6%, 1000 m 61.4%.
- **9,509 queries, 0 differences, 0 internal errors.** The queries covered:
  - about, columns, columns with `contains`;
  - 400 parcels by id, 100 appellations, a missing id and a bad id;
  - 6,000 box searches (100/400/1000 m, area_m2, 500 rows), plus every tenth box with a filter, `is_null`, all
    columns, offset, and the refused decile filter;
  - the far boxes.
- Peak memory:
  - stand-in made: 2.1 GB
  - old build: 2.7 GB
  - new build: 2.7 GB
  - comparison: 2.3 GB
  - national counts: 0.8 GB
  - All runs were one at a time, all under 4 GB.

Everything a request reads, all files (answered boxes; KB fetched, mean / p95 / max):

| box | files old → new (mean / max) | KB fetched old | KB fetched new | KB decoded new |
|---|---|---|---|---|
| 100 m | 10.2 / 17 → 8.8 / 15 | 1,152 / 2,062 / 2,387 | 2,792 / 4,540 / 6,285 | 1,155 / 2,391 (max) |
| 400 m | 12.7 / 24 → 10.2 / 20 | 1,530 / 2,362 / 2,407 | 3,266 / 5,401 / 6,323 | 1,533 / 2,410 (max) |
| 1000 m | 12.0 / 25 → 9.5 / 20 | 1,441 / 2,366 / 2,407 | 2,931 / 4,576 / 6,354 | 1,444 / 2,410 (max) |

- These file counts include prov files. On the stand-in a box's rows span about 5 blocks, because blocks are drawn at
  random within a district.
- KB decoded new is the old bytes plus the pack heads, so the parsing the 10 ms is spent on is unchanged.
- Parcel by id: 3 files either way, 327 KB → 930 KB fetched.

## Against the read budget

- **Files a request reads**: fewer at every size, and never more for any query (asserted in `test_layout.py`). If
  asset reads count as subrequests (unconfirmed, review 5 Dec), this is a gain.
- **Bytes parsed (CPU)**: unchanged. A request decodes and scans only its cells' members, with the same `max_read` cap
  (1,400 parcels).
- **Bytes fetched: worse, about 2.0–2.5× at 100 and 400 m.** This part of the brief ("bytes must not get worse") is
  **not met**, and cannot be met:
  - Static assets have no Range reads, so a pack is fetched whole.
  - Any way of reaching 8,000 files with identical answers must put several unchanged cells in one file.
  - Fetching costs a copy of at most about 6 MB per request (well inside the 128 MB memory), not parsing. Its share
    of the 10 ms CPU has not been measured on Cloudflare (see "needs lead").
- **1000 m**: the same 72.5% refused (stand-in), the same refusal text. Answered boxes read fewer files and fetch
  about 2.2× the bytes.

## Tests

- `service/free/test_layout.py` (new), on a 30,000-parcel stand-in:
  - old (`04d4ad8b`, built from `git archive`) vs new answers, byte-identical, including a cut-short 'Crown Land';
  - determinism (two builds, the same bytes);
  - the same density line;
  - fewer files per query;
  - the build stops over `MAX_FILES`;
  - the national ceiling arithmetic.
- `test_density.py`, `test_area_worker.py`, `test_deploy.py`, `test_free.py` (no-pack paths are 404) and
  `service/test_service.py`: updated where they wrote or read the old files.

## Commands (laptop)

```bash
cd ~/work/projects/land-query
PY=.venv/bin/python
# stand-in (500k; omit --n for 2.47M)
$PY service/perf/free_standin.py /tmp/lq-s500/res --n 500000
# old layout from the last commit before packs, then the new one: one at a time
git worktree add /tmp/lq-old 04d4ad8b
(cd /tmp/lq-old && $PY service/free/build_cells.py /tmp/lq-s500/res /tmp/lq-s500/old)
$PY service/free/build_cells.py /tmp/lq-s500/res /tmp/lq-s500/new
# answers and reads, old vs new (exit 1 on any difference)
$PY service/perf/free_layout.py /tmp/lq-s500/res /tmp/lq-s500/old /tmp/lq-old/service/free/worker/src/index.js \
    /tmp/lq-s500/new service/free/worker/src/index.js
# national counts and reads per box from counts alone (real results work too)
$PY service/perf/free_counts.py ~/work/projects/land-query-free-results
# tests
$PY -m pytest -q service/free/test_*.py service/test_service.py
git worktree remove /tmp/lq-old
```

## Measured on Cloudflare (lead, 5 Dec 2026 ~12:00 NZ)

Deployed a1cbf74fb (5,842 files, largest 1.30 MiB; live check 0 differences). `wrangler tail` CPU per request on
100/200/400 m boxes in central Auckland, Wellington, Christchurch and Hamilton, two warm rounds each, same script, the
old version (6f2c880f, one file a cell) switched in by `wrangler rollback` for the comparison and then switched back:
- old layout: 3-17 ms, median about 8, 5 of 20 over 10 ms;
- packed (now live): 4-18 ms, median about 10, 9 of 22 over 10 ms.
No errors and no CPU-limit outcomes in either. About 2 ms more at the median, as expected from fetching whole packs.
Kept, because the old layout leaves room for only one or two more layers. Watch for 1102 (CPU limit) once it is used.
If they appear: lower max_read, slim the rows, or try CELL_PACK 2 (about 8,200 files, ceiling raised to match).
