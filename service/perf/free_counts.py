"""The free service's file count and reads per box at national scale, worked out from the parcels' boxes alone (no cell
written: a full build of 2.47M stand-in parcels peaked at 3.4 GB before it was stopped, over the 4 GB this machine's
work may use). Uses build_cells.py's own cell order, cell size, idx squares and pack sizes, so the counts are what a
build would write; the old layout (one file a cell, square and block) beside it.

usage: free_counts.py RESULTS [N_BOXES]
Prints JSON: parcels, cells, files old and new by folder (area_stats counted as a build with them: 32 files either way),
the density shares (the same for both: the refusal reads the same idx entries), and for build_cells.density's boxes at
100, 400 and 1000 m the files a search reads (idx and cells) and the parcels whose rows it fetches (old: the cells' own;
new: every cell of each pack fetched) and parses (both: the cells met)."""
import json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "free"))
import build_cells as B


def layout(results):
    import duckdb
    db = duckdb.connect(config=dict(threads=2, memory_limit="1GB"))
    p = os.path.join(results, "units.parquet").replace("'", "''")
    a = db.execute(f"SELECT unit_id, bbox_xmin, bbox_ymin, bbox_xmax, bbox_ymax, block_id FROM read_parquet('{p}')").fetchnumpy()
    uid = np.asarray(a["unit_id"]); x0, y0, x1, y1 = (np.asarray(a[k], float) for k in ("bbox_xmin", "bbox_ymin", "bbox_xmax", "bbox_ymax"))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ox, oy = cx.min() // 1000 * 1000, cy.min() // 1000 * 1000
    order = B.cell_order(uid, cx, cy, ox, oy)
    starts = np.arange(0, len(order), B.CELL_N)
    n = np.diff(np.append(starts, len(order)))
    mins = [np.minimum.reduceat(v[order], starts) for v in (x0, y0)]
    maxs = [np.maximum.reduceat(v[order], starts) for v in (x1, y1)]
    index = [[f"h{c:05d}", int(n[c]), math.floor(mins[0][c]), math.floor(mins[1][c]), math.ceil(maxs[0][c]), math.ceil(maxs[1][c])]
             for c in range(len(starts))]
    blocks = sorted(set(np.asarray(a["block_id"]).astype(str).tolist()))
    return uid, cx, cy, index, blocks


def main(results, n_boxes=B.DENSITY_N):
    uid, cx, cy, index, blocks = layout(results)
    grid = B.squares(index)
    idx_packs = {B.idx_pack(gx, gy) for gx, gy in grid}
    cell_packs = {B.cell_pack(c[0]) for c in index}
    prov_packs = {B.prov_pack(b) for b in blocks}
    fixed = B.ID_FILES + B.NAME_FILES + B.AREA_STATS_FILES + 1   # ids, names, area_stats, meta.json: as they were
    old = dict(cells=len(index), idx=len(grid), prov=len(blocks), other=fixed)
    new = dict(cells=len(cell_packs), idx=len(idx_packs), prov=len(prov_packs), other=fixed)
    out = dict(parcels=len(uid), cells=len(index), files_old=dict(old, total=sum(old.values())), files_new=dict(new, total=sum(new.values())),
               density=B.density_check(index, uid, cx, cy))
    # reads per box
    order = np.argsort(uid, kind="stable")
    pick = order[np.random.default_rng(B.DENSITY_SEED).choice(len(order), min(int(n_boxes), len(order)), replace=False)]
    bx, by = cx[pick], cy[pick]
    e = np.asarray([c[1:6] for c in index], float); num = np.arange(len(index)); pk = num // B.CELL_PACK
    pack_n = np.bincount(pk, weights=e[:, 0])
    G, K = B.GRID_M, B.IDX_BLOCK
    boxes = {}
    for h in B.DENSITY_HALVES:
        rows = []
        for x, y in zip(bx, by):
            m = np.flatnonzero((e[:, 3] >= x - h) & (e[:, 1] <= x + h) & (e[:, 4] >= y - h) & (e[:, 2] <= y + h))
            sq = [(gx, gy) for gx in range(int((x - h) // G), int((x + h) // G) + 1) for gy in range(int((y - h) // G), int((y + h) // G) + 1)]
            sq_old = sum((s in grid) for s in sq); sq_new = len({B.idx_pack(*s) for s in sq if s in grid})
            parsed = int(e[m, 0].sum()); refused = parsed > B.MAX_READ
            ps = np.unique(pk[m])
            rows.append((refused, sq_old + (0 if refused else len(m)), sq_new + (0 if refused else len(ps)),
                         0 if refused else parsed, 0 if refused else int(pack_n[ps].sum())))
        r = np.asarray(rows, float); ok = r[r[:, 0] == 0]
        st = lambda v: dict(mean=round(float(v.mean()), 2), p95=float(np.percentile(v, 95)), max=float(v.max())) if len(v) else {}
        boxes[f"{2 * h} m"] = dict(refused=round(float(r[:, 0].mean()), 4), answered=len(ok),
                                   files_old=st(ok[:, 1]), files_new=st(ok[:, 2]),
                                   parcels_parsed=st(ok[:, 3]), parcels_fetched_old=st(ok[:, 3]), parcels_fetched_new=st(ok[:, 4]),
                                   fetched_ratio_mean=round(float((ok[:, 4] / np.maximum(ok[:, 3], 1)).mean()), 2) if len(ok) else None)
    out["boxes"] = boxes
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
