"""Cut a prepared national index into small static files for the free query Worker (T-26,
docs/proposals/2026-12-03-free-query-service.md): build_cells.py RESULTS_DIR OUT_DIR.

RESULTS_DIR is prepare_national.py's output (units.parquet, provenance.json, RUN.txt). OUT_DIR gets:
- cells/<key>.txt: CELL_N parcels each, consecutive along a Hilbert curve through their box centres (about 14,500
  cells), in write_cell's text format (columns, then a box-and-id prefix and the row's raw stored values a line; the
  Worker formats values as landquery.py's _value does), rows ordered by unit_id. A quadtree of up to 700 parcels a cell made a 100 m box in central Auckland
  read 1,641 parcels for 30 hits (its cells' parcel boxes stretched to 1.1 km by roads); Hilbert chunks of 150-170
  answered 99-100% of 100-300 m city boxes within the read budget, against 82-95% (sim/chunk_sim.py, review 5 Dec);
- idx/<gx>_<gy>.json: for each GRID_M square, [key, parcels, xmin, ymin, xmax, ymax] of every cell whose parcels' box
  (the box around its parcels' own boxes, whole metres outward) meets the square: a search reads the squares its bbox
  touches, then only the cells whose parcel box meets the bbox (one index of every cell took 14 ms to parse, over the
  free plan's 10 ms: free-service review 5 Dec, finding 1);
- ids/<n>.json: unit_id -> cell key, in ID_FILES files by unit_id % ID_FILES;
- names/<n>.json: appellation -> {"n": parcels with it, "first": [[unit_id, cell key, parcels in that cell], ...] for
  the lowest PARCEL_ROWS ids}, by a stable hash of the appellation (the parcel tool's 20 rows and exact total);
- area_stats/<n>.json (T-139, when prepared with them): each SA2's jobs and new dwellings, by SA2 code % AREA_STATS_FILES;
- meta.json: run, the area summary's wording (area_text.py) and the area stats' credits, columns served (public audience only: withheld columns never leave the laptop), counts.
Checks: under 19,500 files, none over 24 MiB (the free plan's limits), no cell over MAX_CELL_BYTES (CPU), every parcel
in exactly one cell, the bbox columns served (a search needs them), and few small boxes over the read budget
(density_check: DENSITY_N fixed boxes a size, from the cells' parcel counts and boxes, which no column's bytes change).
"""
import json, math, os, sys, zlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import duckdb
from landquery import LandQuery, NOT_FILTERABLE, PARCEL_ONLY, NOTE_ONLY
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CELL_N = 170            # parcels a cell (file count: about 14,500 cells + 800 id/name files + 2,700 idx squares)
ID_FILES = 400
NAME_FILES = 400
ROOT_SIDE = 4_096_000   # the Hilbert square (2^20 cells of 4 m), from the data's south-west corner rounded down to 1 km
GRID_M = 40_000         # the idx/ squares: a bbox (at most 20 km) touches at most 4; 20 km squares made 6,663 files
MAX_READ = 1400         # parcels a request may read: 3-10 ms CPU measured on Cloudflare (10 ms allowed) before answers were serialised once; 1,200 refused 44% of 400 m boxes (5 Dec)
MAX_CELL_BYTES = 1 << 20
PARCEL_ROWS = 20        # the parcel tool's rows (landquery.py's parcel: limit=20)
AREA_STATS_FILES = 32   # area_stats/<SA2 code % 32>.json (T-139): about 90 KB each
# The read budget's design (sim/chunk_sim.py): small boxes nearly always answered. Checked here on DENSITY_N boxes centred
# on parcels picked with a fixed seed, from the idx entries alone (as the Worker's refusal: the parcels of the cells a box
# meets). test_free.py's 21 random 100 m boxes, with this 2% limit, failed on any single refusal: about one run in five
# at the design's 1% (deploy of 5 Dec, "1 of 21 100 m boxes refused"), whatever the build.
DENSITY_N = 2000
DENSITY_SEED = 20261205
DENSITY_MAX = {50: 0.02, 200: 0.30}   # half the box side (m): most share of such boxes refused (400 m: 4-23%, 5 Dec)
DENSITY_HALVES = (50, 200, 500)


def name_file(appellation):
    return zlib.crc32(appellation.encode("utf-8")) % NAME_FILES   # the Worker uses the same CRC-32


def hilbert(x, y, order):
    """The Hilbert curve index of each integer point (x, y) in a 2^order square (vectorised)."""
    import numpy as np
    x, y, d, s = x.copy(), y.copy(), np.zeros(len(x), dtype=np.int64), 1 << (order - 1)
    while s > 0:
        rx, ry = ((x & s) > 0).astype(np.int64), ((y & s) > 0).astype(np.int64)
        d += s * s * ((3 * rx) ^ ry)
        m = ry == 0; flip = m & (rx == 1)
        x[flip] = s - 1 - x[flip]; y[flip] = s - 1 - y[flip]
        t = x[m].copy(); x[m] = y[m]; y[m] = t
        s >>= 1
    return d


def reads(index, x, y, half):
    """For boxes of side 2 * half centred on (x, y): the parcels the Worker would read for each, the sum of the parcel
    counts of the cells (index entries [key, parcels, xmin, ymin, xmax, ymax]) whose parcel box meets it, as its
    search() does (a cell meeting the box is in every idx square it meets, so in one the box touches)."""
    import numpy as np
    a = np.asarray([c[1:6] for c in index], dtype=float)
    n, cx0, cy0, cx1, cy1 = a.T
    x, y, out = np.asarray(x, float), np.asarray(y, float), []
    for i in range(0, len(x), 200):   # 200 boxes x 14,500 cells a step
        bx, by = x[i:i + 200, None], y[i:i + 200, None]
        meet = (cx1 >= bx - half) & (cx0 <= bx + half) & (cy1 >= by - half) & (cy0 <= by + half)
        out.append(meet @ n)
    return np.concatenate(out).astype(np.int64) if out else np.zeros(0, np.int64)


def density(index, uid, cx, cy, n=DENSITY_N, seed=DENSITY_SEED):
    """{half: share of boxes refused (over MAX_READ)} for n boxes per size, centred on parcels picked with seed from the
    parcels in unit_id order (so the same index gives the same boxes, whatever else the rows hold)."""
    import numpy as np
    order = np.argsort(np.asarray(uid), kind="stable")
    pick = order[np.random.default_rng(seed).choice(len(order), min(n, len(order)), replace=False)]
    x, y = np.asarray(cx, float)[pick], np.asarray(cy, float)[pick]
    return {h: float(np.mean(reads(index, x, y, h) > MAX_READ)) for h in DENSITY_HALVES}


def density_check(index, uid, cx, cy):
    """The line to print, and raise SystemExit when a box size is refused more often than DENSITY_MAX allows."""
    d = density(index, uid, cx, cy)
    line = "boxes over the read budget (%d parcel-centred boxes a size, seed %d): " % (min(DENSITY_N, len(uid)), DENSITY_SEED) + \
        ", ".join(f"{2 * h} m {d[h]:.1%}" for h in DENSITY_HALVES)
    over = [f"{2 * h} m boxes {d[h]:.1%} refused (over {m:.0%})" for h, m in DENSITY_MAX.items() if d[h] > m]
    if over: raise SystemExit(f"too dense for the free service's read budget ({MAX_READ} parcels): " + "; ".join(over) + "\n" + line)
    return line


def write_cell(path, cols, rows):
    """A cell as text: the column list (JSON) on the first line, then one parcel a line, "xmin ymin xmax ymax unit_id",
    a tab, and its row (JSON). The Worker reads the prefix and parses a row only when the parcel can match: 0.9 ms
    for 1,400 parcels where parsing every row took 4 ms (on the laptop; the free plan allows 10 ms, re-review 5 Dec)."""
    ix = {c: j for j, c in enumerate(cols)}
    b = [ix["bbox_xmin"], ix["bbox_ymin"], ix["bbox_xmax"], ix["bbox_ymax"]]
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(cols, separators=(",", ":"), ensure_ascii=False) + "\n")
        for r in rows:
            pre = " ".join(json.dumps(r[j], allow_nan=False) for j in b) + f" {int(r[ix['unit_id']])}"
            f.write(pre + "\t" + json.dumps(r, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n")


def main(results, out):
    lq = LandQuery(results, audience="public")
    cols = [c for c in dict.fromkeys(["unit_id", "appellation", "block_id", "geometry_source"] + lq.columns)
            if c in lq.all_columns]
    need = {"bbox_xmin", "bbox_ymin", "bbox_xmax", "bbox_ymax"} - set(cols)
    if need: raise SystemExit(f"the bbox columns must be served (a search finds nothing without them): {sorted(need)}")
    db = duckdb.connect(config=dict(memory_limit="2GB", threads=2))
    path = os.path.join(results, "units.parquet").replace("'", "''")
    sel = ", ".join(f'"{c}"' for c in cols)
    db.execute(f"CREATE TABLE u AS SELECT {sel}, (bbox_xmin + bbox_xmax) / 2 AS cx, (bbox_ymin + bbox_ymax) / 2 AS cy, "
               f"bbox_xmin AS x0, bbox_ymin AS y0, bbox_xmax AS x1, bbox_ymax AS y1 FROM read_parquet('{path}')")
    n_all = db.execute("SELECT count(*) FROM u").fetchone()[0]
    mnx, mny, mxx, mxy = db.execute("SELECT min(cx), min(cy), max(cx), max(cy) FROM u").fetchone()
    ox, oy = mnx // 1000 * 1000, mny // 1000 * 1000
    if mxx >= ox + ROOT_SIDE or mxy >= oy + ROOT_SIDE: raise SystemExit("parcels outside the root square: widen ROOT_SIDE")

    # Hilbert order of the box centres (4 m grid), then CELL_N parcels a cell: compact cells everywhere, dense or not
    import numpy as np
    uid, cx, cy = (np.asarray(v) for v in zip(*db.execute("SELECT unit_id, cx, cy FROM u").fetchall()))
    h = hilbert(((cx - ox) / 4).astype(np.int64), ((cy - oy) / 4).astype(np.int64), 20)
    order = np.lexsort((uid, h))
    keys = np.empty(len(uid), dtype=object)
    cells = []
    for c, i0 in enumerate(range(0, len(order), CELL_N)):
        key = f"h{c:05d}"; keys[order[i0:i0 + CELL_N]] = key; cells.append(key)
    import pandas as pd
    db.register("cellmap", pd.DataFrame({"uid": uid, "cell": keys.astype(str)}))
    db.execute("CREATE TABLE uc AS SELECT u.*, m.cell FROM u JOIN cellmap m ON u.unit_id = m.uid")
    db.unregister("cellmap"); db.execute("DROP TABLE u")

    for d in ("cells", "ids", "names"): os.makedirs(os.path.join(out, d), exist_ok=True)
    index, ids, names, seen = [], [{} for _ in range(ID_FILES)], [{} for _ in range(NAME_FILES)], 0

    def flush(key, rows, pb):
        nonlocal seen
        write_cell(os.path.join(out, "cells", key + ".txt"), cols, rows)
        index.append([key, len(rows), math.floor(pb[0]), math.floor(pb[1]), math.ceil(pb[2]), math.ceil(pb[3])])
        for r in rows:
            u_, app = int(r[0]), r[1]
            ids[u_ % ID_FILES][u_] = key
            if app: names[name_file(app)].setdefault(app, []).append((u_, key, len(rows)))
        seen += len(rows)

    cur = db.execute(f"SELECT {sel}, x0, y0, x1, y1, cell FROM uc ORDER BY cell, unit_id")
    key, rows, pb = None, [], None
    while True:
        batch = cur.fetchmany(50_000)
        if not batch: break
        for r in batch:
            if r[-1] != key:
                if key is not None: flush(key, rows, pb)
                key, rows, pb = r[-1], [], [r[-5], r[-4], r[-3], r[-2]]
            rows.append(list(r[:-5]))
            pb = [min(pb[0], r[-5]), min(pb[1], r[-4]), max(pb[2], r[-3]), max(pb[3], r[-2])]
    if key is not None: flush(key, rows, pb)
    if seen != n_all or len(index) != len(cells): raise SystemExit(f"cells hold {seen} parcels, the index {n_all}")
    for i, m in enumerate(ids):
        json.dump(m, open(os.path.join(out, "ids", f"{i}.json"), "w"), separators=(",", ":"))
    for i, m in enumerate(names):
        json.dump({a: {"n": len(v), "first": [list(x) for x in sorted(v)[:PARCEL_ROWS]]} for a, v in m.items()},
                  open(os.path.join(out, "names", f"{i}.json"), "w"), separators=(",", ":"), ensure_ascii=False)
    grid = {}
    for c in index:
        for gx in range(c[2] // GRID_M, c[4] // GRID_M + 1):
            for gy in range(c[3] // GRID_M, c[5] // GRID_M + 1):
                grid.setdefault((gx, gy), []).append(c)
    os.makedirs(os.path.join(out, "idx"), exist_ok=True)
    for (gx, gy), cs in grid.items():
        json.dump(cs, open(os.path.join(out, "idx", f"{gx}_{gy}.json"), "w"), separators=(",", ":"))
    db.execute("ALTER TABLE uc RENAME TO u")
    text_columns = [c for c in cols if lq.column_kinds[c] == "text"]
    column_kinds = {c: lq.column_kinds[c] for c in cols}   # the same rule as landquery.py's (its DESCRIBE)

    # what the Worker answers without reading cells: about, column descriptions, sources; provenance split by tile
    about = lq.about()
    col_meta = {c: lq.meta[c] for c in lq.columns}   # withheld columns: no description (it can reveal contents, T-52)
    srcs = {}
    for k, s_ in lq.sources.items():
        alias = {"lakes": "lakes_rivers", "rivers": "lakes_rivers"}
        pv = lq.prov.get(alias.get(k, k), {})
        srcs[k] = dict(dataset=s_.get("dataset"), url=pv.get("url") if pv else None, licence=s_.get("licence"),
                       licence_status=s_.get("licence_status"), fit=s_.get("fit"), has_prov=bool(pv))
    blocks = sorted({r[0] for r in db.execute("SELECT DISTINCT block_id FROM u").fetchall()})
    os.makedirs(os.path.join(out, "prov"), exist_ok=True)
    for b in blocks:
        pb = {}
        for k in srcs:
            pv = lq.prov.get({"lakes": "lakes_rivers", "rivers": "lakes_rivers"}.get(k, k), {})
            if pv: pb[k] = pv.get("by_block", {}).get(b)
        json.dump(pb, open(os.path.join(out, "prov", f"{b}.json"), "w"), separators=(",", ":"), default=str)
    from server_text import instructions
    import area_text   # the parcel answer's area summary (T-132): its wording, so the Worker has no copy of its own
    # T-139: each SA2's jobs and new dwellings (prepare_national.py's area_stats.json), cut into AREA_STATS_FILES files
    # by SA2 code, so a parcel answer parses one small file (the whole table is ~3 MB: too slow on the free plan)
    area_stats = None
    if lq.area_stats:
        os.makedirs(os.path.join(out, "area_stats"), exist_ok=True)
        parts = [{} for _ in range(AREA_STATS_FILES)]
        for code, rec in lq.area_stats["sa2"].items(): parts[int(code) % AREA_STATS_FILES][code] = rec
        for k, part in enumerate(parts):
            json.dump(part, open(os.path.join(out, "area_stats", f"{k}.json"), "w", encoding="utf-8"), separators=(",", ":"), ensure_ascii=False)
        area_stats = dict(credits=lq.area_stats["credits"], files=AREA_STATS_FILES)
    json.dump({"run": lq.run, "all_columns": lq.all_columns, "columns": lq.columns, "withheld": lq.withheld, "why": {c: lq._why(c) for c in lq.withheld},
               "about": about, "column_meta": col_meta, "sources": srcs, "instructions": instructions(lq), "area": area_text.meta(), "area_stats": area_stats,
               "parcels": n_all, "cells": len(index), "cell_n": CELL_N, "id_files": ID_FILES, "name_files": NAME_FILES,
               "grid_m": GRID_M, "max_read": MAX_READ, "not_filterable": sorted(NOT_FILTERABLE), "parcel_only": sorted(PARCEL_ONLY), "note_only": NOTE_ONLY,
               "text_columns": text_columns, "column_kinds": column_kinds},
              open(os.path.join(out, "meta.json"), "w"), indent=1, default=str, ensure_ascii=False)

    files = [os.path.join(dp, f) for dp, _, fs in os.walk(out) for f in fs]
    big = [f for f in files if os.path.getsize(f) > 24 * 2**20]
    if len(files) >= 19_500 or big: raise SystemExit(f"over the free plan's limits: {len(files)} files, too big: {big[:3]}")
    sizes = {c[0]: os.path.getsize(os.path.join(out, "cells", c[0] + ".txt")) for c in index}
    fat = [k for k, b in sizes.items() if b > MAX_CELL_BYTES]
    if fat: raise SystemExit(f"cells over {MAX_CELL_BYTES} bytes (too slow to read on the free plan): {fat[:5]}")
    print(density_check(index, uid, cx, cy))
    print(f"{n_all} parcels in {len(index)} cells; {len(files)} files ({len(grid)} index squares); largest cell "
          f"{max(sizes.values()) / 2**20:.2f} MiB")


if __name__ == "__main__":
    main(*sys.argv[1:3])
