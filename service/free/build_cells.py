"""Cut a prepared national index into small static files for the free query Worker (T-26,
docs/proposals/2026-12-03-free-query-service.md): build_cells.py RESULTS_DIR OUT_DIR.

RESULTS_DIR is prepare_national.py's output (units.parquet, provenance.json, RUN.txt). OUT_DIR gets:
- cells/<key>.json: parcels whose box centre falls in a quadtree cell, split until a cell holds at most CELL_MAX
  parcels (700: about 10,000 cells, each under ~700 KB, so the files fit the free plan's 20,000); {"cols": [...], "rows": [[...], ...]} with raw stored values (the Worker formats them as
  service/landquery.py's _value does), rows ordered by unit_id;
- idx/<gx>_<gy>.json: for each GRID_M square, [key, parcels, xmin, ymin, xmax, ymax] of every cell whose parcels' box
  (the box around its parcels' own boxes, whole metres outward) meets the square: a search reads the squares its bbox
  touches, then only the cells whose parcel box meets the bbox (one index of every cell took 14 ms to parse, over the
  free plan's 10 ms: free-service review 5 Dec, finding 1);
- ids/<n>.json: unit_id -> cell key, in ID_FILES files by unit_id % ID_FILES;
- names/<n>.json: appellation -> {"n": parcels with it, "first": [[unit_id, cell key, parcels in that cell], ...] for
  the lowest PARCEL_ROWS ids}, by a stable hash of the appellation (the parcel tool's 20 rows and exact total);
- meta.json: run, the area summary's wording (area_text.py), columns served (public audience only: withheld columns never leave the laptop), counts.
Checks: under 19,500 files, none over 24 MiB (the free plan's limits), no cell over MAX_CELL_BYTES (CPU), every parcel
in exactly one cell, the bbox columns served (a search needs them).
"""
import json, math, os, sys, zlib
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import duckdb
from landquery import LandQuery, NOT_FILTERABLE, PARCEL_ONLY
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CELL_MAX = 700
ID_FILES = 1000
NAME_FILES = 1000
ROOT_SIDE = 4_096_000   # the root square: this side, from the data's south-west corner rounded down to 1 km
GRID_M = 20_000         # the idx/ squares: a bbox (at most 20 km) touches at most 4
MAX_READ = 1500         # parcels a request may read: the Worker's CPU (about 4 ms a MB of cells on the laptop)
MAX_CELL_BYTES = 1 << 20
PARCEL_ROWS = 20        # the parcel tool's rows (landquery.py's parcel: limit=20)


def name_file(appellation):
    return zlib.crc32(appellation.encode("utf-8")) % NAME_FILES   # the Worker uses the same CRC-32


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
    ROOT = (ox, oy, ox + ROOT_SIDE, oy + ROOT_SIDE)

    # quadtree over the box centres, in memory (numpy): split any square holding more than CELL_MAX parcels
    import numpy as np
    uid, cx, cy = (np.asarray(v) for v in zip(*db.execute("SELECT unit_id, cx, cy FROM u").fetchall()))
    keys = np.empty(len(uid), dtype=object)
    cells, todo = [], [("r", ROOT, np.arange(len(uid)))]
    while todo:
        key, (x0, y0, x1, y1), ix = todo.pop()
        if len(ix) == 0: continue
        if len(ix) <= CELL_MAX or x1 - x0 <= 50:   # 50 m squares stop splitting (stacked unit titles share one centre)
            keys[ix] = key; cells.append((key, (x0, y0, x1, y1), len(ix))); continue
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        e, n_ = cx[ix] >= mx, cy[ix] >= my
        todo += [(key + "0", (x0, y0, mx, my), ix[~e & ~n_]), (key + "1", (mx, y0, x1, my), ix[e & ~n_]),
                 (key + "2", (x0, my, mx, y1), ix[~e & n_]), (key + "3", (mx, my, x1, y1), ix[e & n_])]
    import pandas as pd
    db.register("cellmap", pd.DataFrame({"uid": uid, "cell": keys.astype(str)}))
    db.execute("CREATE TABLE uc AS SELECT u.*, m.cell FROM u JOIN cellmap m ON u.unit_id = m.uid")
    db.unregister("cellmap"); db.execute("DROP TABLE u")

    for d in ("cells", "ids", "names"): os.makedirs(os.path.join(out, d), exist_ok=True)
    index, ids, names, seen = [], [{} for _ in range(ID_FILES)], [{} for _ in range(NAME_FILES)], 0

    def flush(key, rows, pb):
        nonlocal seen
        with open(os.path.join(out, "cells", key + ".json"), "w") as f:
            json.dump({"cols": cols, "rows": rows}, f, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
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
    text_columns = [r[0] for r in db.execute("DESCRIBE u").fetchall() if r[1] == "VARCHAR" and r[0] in cols]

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
    json.dump({"run": lq.run, "all_columns": lq.all_columns, "columns": lq.columns, "withheld": lq.withheld, "why": {c: lq._why(c) for c in lq.withheld},
               "about": about, "column_meta": col_meta, "sources": srcs, "instructions": instructions(lq), "area": area_text.meta(),
               "parcels": n_all, "cells": len(index), "cell_max": CELL_MAX, "id_files": ID_FILES, "name_files": NAME_FILES,
               "grid_m": GRID_M, "max_read": MAX_READ, "not_filterable": sorted(NOT_FILTERABLE), "parcel_only": sorted(PARCEL_ONLY),
               "text_columns": text_columns},
              open(os.path.join(out, "meta.json"), "w"), indent=1, default=str, ensure_ascii=False)

    files = [os.path.join(dp, f) for dp, _, fs in os.walk(out) for f in fs]
    big = [f for f in files if os.path.getsize(f) > 24 * 2**20]
    if len(files) >= 19_500 or big: raise SystemExit(f"over the free plan's limits: {len(files)} files, too big: {big[:3]}")
    sizes = {c[0]: os.path.getsize(os.path.join(out, "cells", c[0] + ".json")) for c in index}
    fat = [k for k, b in sizes.items() if b > MAX_CELL_BYTES]
    if fat: raise SystemExit(f"cells over {MAX_CELL_BYTES} bytes (too slow to read on the free plan): {fat[:5]}")
    print(f"{n_all} parcels in {len(index)} cells; {len(files)} files ({len(grid)} index squares); largest cell "
          f"{max(sizes.values()) / 2**20:.2f} MiB")


if __name__ == "__main__":
    main(*sys.argv[1:3])
