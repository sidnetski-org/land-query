"""The free service's files before and after packing (build_cells.py), on the same prepared results: file counts, the
largest file and cell, and for every query the Worker's answer (byte for byte) and what it read, run in node with each
layout's own index.js (service/free/worker_node.py).

usage: free_layout.py RESULTS OLD_BUILD OLD_INDEX_JS NEW_BUILD NEW_INDEX_JS [N_BOXES]
  OLD_BUILD and NEW_BUILD: build_cells.py's output for RESULTS from the two commits (REPORT.md has the commands).
Boxes: build_cells.density's picks (N_BOXES, default DENSITY_N, parcel-centred boxes a size, its seed) at 100, 400
and 1000 m, each searched as test_free.py does (area_m2, 500 rows), plus test_free's other query shapes on a sample.
Exit 1 on any answer that differs."""
import json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "free")); sys.path.insert(0, os.path.join(HERE, ".."))
import build_cells, worker_node


def tree(d):
    fs = [os.path.join(dp, f) for dp, _, names in os.walk(d) for f in names]
    by = {}
    for f in fs: k = os.path.relpath(f, d).split(os.sep)[0]; by[k] = by.get(k, 0) + 1
    big = max(fs, key=os.path.getsize)
    return len(fs), by, os.path.relpath(big, d), os.path.getsize(big)


def picks(results, n):
    import duckdb
    db = duckdb.connect(config=dict(threads=2, memory_limit="1GB"))
    p = os.path.join(results, "units.parquet").replace("'", "''")
    uid, cx, cy = (np.asarray(v) for v in zip(*db.execute(
        f"SELECT unit_id, (bbox_xmin + bbox_xmax) / 2, (bbox_ymin + bbox_ymax) / 2 FROM read_parquet('{p}')").fetchall()))
    order = np.argsort(uid, kind="stable")
    pick = order[np.random.default_rng(build_cells.DENSITY_SEED).choice(len(order), min(n, len(order)), replace=False)]
    ids = [int(r[0]) for r in db.execute(f"SELECT unit_id FROM read_parquet('{p}') ORDER BY hash(unit_id, 7), unit_id LIMIT 400").fetchall()]
    apps = [r[0] for r in db.execute(f"SELECT appellation FROM read_parquet('{p}') WHERE appellation IS NOT NULL "
                                     "ORDER BY hash(unit_id, 7), unit_id LIMIT 100").fetchall()]
    return cx[pick], cy[pick], ids, apps


def queries(x, y, ids, apps):
    """(label, size or None, tool, args) for every query: each box a size searched as test_free; the other shapes on a sample."""
    q = [("about", None, "about", {}), ("columns", None, "columns", {}), ("columns zone", None, "columns", {"contains": "zone"}),
         ("parcel missing", None, "parcel", {"unit_id": 1}), ("parcel bad", None, "parcel", {"unit_id": 1.5})]
    q += [(f"parcel {u}", None, "parcel", {"unit_id": u}) for u in ids]
    q += [(f"appellation {a}", None, "parcel", {"appellation": a}) for a in apps]
    for h in build_cells.DENSITY_HALVES:
        for i, (cx, cy) in enumerate(zip(x, y)):
            box = [float(cx) - h, float(cy) - h, float(cx) + h, float(cy) + h]
            q.append((f"search {box}", 2 * h, "search", {"bbox": box, "columns": ["area_m2"], "limit": 500}))
            if i % 10 == 0:   # test_free's other shapes, on every tenth box
                q += [(f"search {box} where", None, "search", {"bbox": box, "where": [{"column": "area_m2", "op": ">", "value": 2000.0}]}),
                      (f"search {box} null", None, "search", {"bbox": box, "where": [{"column": "zone_class", "op": "is_null"}]}),
                      (f"search {box} all", None, "search", {"bbox": box, "columns": [], "limit": 500}),
                      (f"search {box} offset", None, "search", {"bbox": box, "offset": 20, "limit": 30}),
                      (f"search {box} decile", None, "search", {"bbox": box, "where": [{"column": "nzdep_decile", "op": "=", "value": 9}]})]
    for far in ([2e20, 0, 2e20, 0], [-1e9, -1e9, -1e9, -1e9], [-20000, -20000, 0, 0], [1760000, 5440000, 1760000, 5440000]):
        q.append((f"far {far}", None, "search", {"bbox": far}))
    return q


def stats(v):
    v = np.asarray(v, float)
    return dict(mean=round(float(v.mean()), 1), p50=float(np.percentile(v, 50)), p95=float(np.percentile(v, 95)), max=float(v.max())) if len(v) else {}


def main(results, old, old_js, new, new_js, n=build_cells.DENSITY_N):
    report = {}
    for k, d in (("old", old), ("new", new)):
        c, by, big, size = tree(d)
        report[k + "_files"] = dict(files=c, by_folder=by, largest=big, largest_mib=round(size / 2**20, 3))
    x, y, ids, apps = picks(results, int(n))
    q = queries(x, y, ids, apps)
    a = worker_node.answers(old_js, old, [[t, args] for _, _, t, args in q])
    b = worker_node.answers(new_js, new, [[t, args] for _, _, t, args in q])
    diff = [lab for (lab, *_), ra, rb in zip(q, a, b) if ra["out"] != rb["out"]]
    internal = [lab for (lab, *_), ra, rb in zip(q, a, b) if '"internal"' in ra["out"][:12] or '"internal"' in rb["out"][:12]]
    report["queries"], report["differences"], report["internal_errors"] = len(q), len(diff), len(internal)
    report["first_differences"] = diff[:10]
    boxes = {}
    for size in (100, 400, 1000):
        sel = [(ra, rb) for (_, s, *_), ra, rb in zip(q, a, b) if s == size]
        ok = [(ra, rb) for ra, rb in sel if '"error"' not in ra["out"][:9]]
        boxes[f"{size} m"] = dict(
            boxes=len(sel), refused=len(sel) - len(ok), refused_share=round(1 - len(ok) / len(sel), 4),
            all_boxes=dict(old_files=stats([r["files"] for r, _ in sel]), new_files=stats([r["files"] for _, r in sel]),
                           old_bytes=stats([r["bytes"] for r, _ in sel]), new_bytes=stats([r["bytes"] for _, r in sel]),
                           new_decoded=stats([r["decoded"] for _, r in sel])),
            answered=dict(old_files=stats([r["files"] for r, _ in ok]), new_files=stats([r["files"] for _, r in ok]),
                          old_bytes=stats([r["bytes"] for r, _ in ok]), new_bytes=stats([r["bytes"] for _, r in ok]),
                          new_decoded=stats([r["decoded"] for _, r in ok]),
                          bytes_ratio=stats([rb["bytes"] / max(1, ra["bytes"]) for ra, rb in ok]),
                          by_folder={k: {f"{w}_{m}": round(float(np.mean([r[i]["by"].get(k, [0, 0])[j] for r in ok])), 1)
                                         for i, w in ((0, "old"), (1, "new")) for j, m in ((0, "files"), (1, "bytes"))}
                                     for k in ("idx", "cells", "prov")}))
    report["boxes"] = boxes
    par = [(ra, rb) for (lab, *_), ra, rb in zip(q, a, b) if lab.startswith(("parcel ", "appellation "))]
    report["parcel"] = dict(old_files=stats([r["files"] for r, _ in par]), new_files=stats([r["files"] for _, r in par]),
                            old_bytes=stats([r["bytes"] for r, _ in par]), new_bytes=stats([r["bytes"] for _, r in par]))
    print(json.dumps(report, indent=1))
    return 1 if diff or internal else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:7]))
