"""Simulate how many parcels the free Worker must read per bbox under a grouping (review 5 Dec, finding 6)."""
import os, sys, numpy as np, duckdb
u = sys.argv[1]
b = duckdb.sql(f"select bbox_xmin, bbox_ymin, bbox_xmax, bbox_ymax from '{u}'").fetchnumpy()
x0, y0, x1, y1 = (np.asarray(b[k], dtype=float) for k in ("bbox_xmin", "bbox_ymin", "bbox_xmax", "bbox_ymax"))
cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
ext = np.maximum(x1 - x0, y1 - y0)

def hilbert(x, y, order=20):
    """Hilbert index of integer coords (vectorised)."""
    x = x.astype(np.int64).copy(); y = y.astype(np.int64).copy(); d = np.zeros_like(x); s = 1 << (order - 1)
    while s > 0:
        rx = ((x & s) > 0).astype(np.int64); ry = ((y & s) > 0).astype(np.int64)
        d += s * s * ((3 * rx) ^ ry)
        m = ry == 0
        flip = m & (rx == 1)
        x[flip] = s - 1 - x[flip]; y[flip] = s - 1 - y[flip]
        t = x[m].copy(); x[m] = y[m]; y[m] = t
        s >>= 1
    return d

def group(K, edges):
    hx = ((cx - cx.min()) / 4).astype(np.int64); hy = ((cy - cy.min()) / 4).astype(np.int64)   # 4 m grid, 2^20*4 = 4,194 km
    h = hilbert(hx, hy)
    cls = np.searchsorted(edges, ext)
    order = np.lexsort((h, cls))
    chunks = []
    for c in np.unique(cls):
        ix = order[cls[order] == c]
        k = K[c] if isinstance(K, (list, tuple)) else K
        for i in range(0, len(ix), k):
            j = ix[i:i + k]
            chunks.append((x0[j].min(), y0[j].min(), x1[j].max(), y1[j].max(), len(j)))
    return np.array(chunks)

rng = np.random.default_rng(1)
pick = rng.choice(len(cx), 400, replace=False)
if os.environ.get("CITY"):   # parcels within 1.5 km of city centres (Auckland, Wellington, Christchurch, Hamilton, Dunedin)
    near = np.zeros(len(cx), bool)
    for X, Y in [(1757000, 5920000), (1748700, 5428000), (1570800, 5180200), (1801000, 5815500), (1406500, 4917000)]:
        near |= (np.abs(cx - X) < 1500) & (np.abs(cy - Y) < 1500)
    pick = rng.choice(np.flatnonzero(near), 400, replace=False)
def evaluate(name, ch):
    out = []
    for half in (50, 150, 300, 1000):
        r = []
        for p in pick:
            qx0, qy0, qx1, qy1 = cx[p] - half, cy[p] - half, cx[p] + half, cy[p] + half
            m = (ch[:, 2] >= qx0) & (ch[:, 0] <= qx1) & (ch[:, 3] >= qy0) & (ch[:, 1] <= qy1)
            r.append(ch[m, 4].sum())
        r = np.array(r)
        out.append(f"{2*half}m: med {int(np.median(r))} p90 {int(np.percentile(r, 90))} ok<=1500 {np.mean(r <= 1500):.0%}")
    print(f"{name}: {len(ch)} chunks | " + " | ".join(out), flush=True)

import json, glob, os
cur = []
for f in glob.glob(os.path.expanduser("~/work/projects/lq-free/service/free/worker/public/idx/*.json")):
    cur += [tuple(c) for c in json.load(open(f))]
cur = np.array([c[2:] + (c[1],) for c in {c[0]: c for c in cur}.values()], dtype=float)
evaluate("current quadtree (700)", cur)
for K, edges in [(250, [1e18]), (180, [1e18]), (150, [1e18]), (120, [1e18])]:
    evaluate(f"K={K}", group(K, np.array(edges, dtype=float)))
