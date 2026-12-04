"""A national stand-in for the free query service's layout (service/free/build_cells.py): scope_standin.py's 2.47M parcels
with the real column schema, given a made-up New Zealand geography in place of its parcel boxes (scope_standin's lie on
one diagonal line, useless for cells and boxes). Districts are strung along a stylised North and South Island; each
has towns (a dense core, inner suburbs, suburbs, a fringe), lifestyle and farm parcels around them, and long thin road,
rail and river parcels whose boxes stretch the cells they fall in, as on the real index. Deterministic (fixed seeds).

usage: free_standin.py OUT_DIR [--geo-only] [--n N]
  OUT_DIR gets a prepared results folder (units.parquet, provenance.json, ...) build_cells.py reads; --geo-only rewrites
  the boxes of an existing OUT_DIR/units.parquet (from scope_standin.py) without making it again; --n N: N parcels
  (default scope_standin's 2,470,000; 500,000 keeps the old and new builds under 4 GB, REPORT.md).
geography(ta) is the made-up layout alone, for a district code per parcel (numpy arrays of boxes and points)."""
import os, subprocess, sys
import numpy as np

# NZTM2000 points along the islands' spine, south-west to north (Fiordland, Dunedin, Christchurch, Wellington, Taupō,
# Auckland, Northland): districts are placed along it with a sideways offset
SPINE = np.array([(1_200_000, 4_850_000), (1_406_000, 4_917_000), (1_570_000, 5_180_000), (1_660_000, 5_400_000),
                  (1_749_000, 5_428_000), (1_860_000, 5_620_000), (1_800_000, 5_800_000), (1_757_000, 5_920_000),
                  (1_630_000, 6_150_000)], dtype=float)
# a town's rings: share of its parcels, parcels a km2 (gross, roads and parks included)
RINGS = [(0.03, 2_500), (0.22, 1_100), (0.58, 700), (0.17, 250)]
URBAN, RURAL = 0.88, 0.11   # the rest (1%) roads, rail and rivers
# tuned so build_cells.density gives about the 5 Dec build's shares (100 m 0.2%, 400 m 7.8%, 1000 m 59.5%): 0.2%, 8.4%, 72.2%


def _along(t):
    """Points at fractions t of the spine's length."""
    seg = np.hypot(*np.diff(SPINE, axis=0).T); cum = np.concatenate([[0], np.cumsum(seg)]) / seg.sum()
    i = np.clip(np.searchsorted(cum, t) - 1, 0, len(seg) - 1)
    f = (t - cum[i]) / (cum[i + 1] - cum[i])
    return SPINE[i] + f[:, None] * (SPINE[i + 1] - SPINE[i])


def geography(dist, seed=11):
    """For district numbers dist (one a parcel, 0 the largest), boxes (x0, y0, x1, y1) and points (rep_x, rep_y)."""
    rng = np.random.default_rng(seed)
    dist = np.asarray(dist); n = len(dist); D = int(dist.max()) + 1
    centre = _along(rng.uniform(0.02, 0.98, D)) + rng.normal(0, 30_000, (D, 2))
    centre[0] = (1_757_000, 5_920_000)   # the largest district where Auckland is
    x0, y0, x1, y1 = (np.zeros(n) for _ in range(4))
    kind = rng.choice(3, n, p=[URBAN, RURAL, max(0.0, 1 - URBAN - RURAL)])
    for d in range(D):
        ix = np.flatnonzero(dist == d)
        if not len(ix): continue
        k = kind[ix]; c = centre[d]
        # towns: the main one 60% of the district's town parcels, the rest Zipf-like over 2 to 9 more
        m = 2 + int(rng.integers(0, 8)); w = 1 / np.arange(1, m + 1) ** 1.3; w = np.concatenate([[1.5 * w.sum()], w]); w /= w.sum()
        towns = c + np.concatenate([[[0, 0]], rng.normal(0, 30_000, (m, 2))])
        u = ix[k == 0]; t = rng.choice(len(w), len(u), p=w)
        reach = np.zeros(len(w))   # each town's outer radius
        for j in range(len(w)):
            p = u[t == j]; nt = len(p)
            if not nt: continue
            ring = rng.choice(len(RINGS), nt, p=[s for s, _ in RINGS])
            areas = np.array([s * nt / rho for s, rho in RINGS]); r_out = np.sqrt(np.cumsum(areas) / np.pi) * 1000
            r_in = np.concatenate([[0], r_out[:-1]]); reach[j] = r_out[-1]
            r = np.sqrt(rng.uniform(r_in[ring] ** 2, r_out[ring] ** 2)); a = rng.uniform(0, 2 * np.pi, nt)
            side = np.sqrt(1e6 / np.array([rho for _, rho in RINGS])[ring]) * rng.uniform(0.55, 0.95, nt)
            asp = np.exp(rng.normal(0, 0.35, nt))
            px, py = towns[j, 0] + r * np.cos(a), towns[j, 1] + r * np.sin(a)
            x0[p], x1[p] = px - side * asp / 2, px + side * asp / 2
            y0[p], y1[p] = py - side / asp / 2, py + side / asp / 2
        # lifestyle and farm parcels: 1 to 300 ha, 6 to 80 km from the district's centre
        q = ix[k == 1]; nq = len(q)
        # and at least 1.5 km outside every town of the district (farms are not in towns: drawn again where they fell in)
        px, py = np.zeros(nq), np.zeros(nq); todo = np.arange(nq)
        for _ in range(30):
            r = np.sqrt(rng.uniform(6_000 ** 2, 80_000 ** 2, len(todo))); a = rng.uniform(0, 2 * np.pi, len(todo))
            px[todo], py[todo] = c[0] + r * np.cos(a), c[1] + r * np.sin(a)
            gap = np.min(np.hypot(px[todo, None] - towns[None, :, 0], py[todo, None] - towns[None, :, 1]) - reach[None, :], axis=1)
            todo = todo[gap < 1_500]
            if not len(todo): break
        side = np.sqrt(np.exp(rng.uniform(np.log(1e4), np.log(3e6), nq))) * rng.uniform(0.7, 1.3, nq)
        x0[q], x1[q], y0[q], y1[q] = px - side / 2, px + side / 2, py - side / 2, py + side / 2
        # roads, rail, rivers: 40 m to 3 km long (median 100 m), 20 m wide, at any angle (a diagonal one has a square box); most in towns
        s = ix[k == 2]; ns = len(s)
        near = rng.random(ns) < 0.7
        base = np.where(near[:, None], towns[rng.choice(len(w), ns, p=w)] + rng.normal(0, 2_500, (ns, 2)),
                        c + rng.normal(0, 25_000, (ns, 2)))
        L = np.exp(rng.normal(np.log(100), 0.7, ns)).clip(40, 3_000); th = rng.uniform(0, np.pi, ns)
        hx, hy = np.abs(L * np.cos(th)) / 2 + 10, np.abs(L * np.sin(th)) / 2 + 10
        x0[s], x1[s], y0[s], y1[s] = base[:, 0] - hx, base[:, 0] + hx, base[:, 1] - hy, base[:, 1] + hy
    x0, y0, x1, y1 = (np.round(v, 1) for v in (x0, y0, x1, y1))
    return x0, y0, x1, y1, np.round((x0 + x1) / 2, 1), np.round((y0 + y1) / 2, 1)


def rewrite(out):
    """Give OUT/units.parquet (scope_standin.py's) the made-up geography; districts from its ta2023 code."""
    import duckdb, pandas as pd
    p = os.path.join(out, "units.parquet")
    db = duckdb.connect(config=dict(threads=4, memory_limit="2GB"))
    ids, ta = (np.asarray(v) for v in zip(*db.execute(f"SELECT unit_id, ta2023 FROM read_parquet('{p}') ORDER BY unit_id").fetchall()))
    x0, y0, x1, y1, rx, ry = geography(ta.astype(int))
    db.register("g", pd.DataFrame(dict(gid=ids, gx0=x0, gy0=y0, gx1=x1, gy1=y1, grx=rx, gry=ry)))
    cols = [r[0] for r in db.execute(f"DESCRIBE SELECT * FROM read_parquet('{p}')").fetchall()]
    swap = dict(bbox_xmin="gx0", bbox_ymin="gy0", bbox_xmax="gx1", bbox_ymax="gy1", rep_x="grx", rep_y="gry")
    sel = ", ".join(f'{swap[c]} AS "{c}"' if c in swap else f'u."{c}"' for c in cols)
    db.execute(f"COPY (SELECT {sel} FROM read_parquet('{p}') u JOIN g ON u.unit_id = g.gid ORDER BY u.unit_id) TO '{p}.new' "
               "(FORMAT PARQUET, COMPRESSION zstd, ROW_GROUP_SIZE 100000)")
    os.replace(p + ".new", p)


if __name__ == "__main__":
    out = sys.argv[1]
    if "--geo-only" not in sys.argv:
        n = sys.argv[sys.argv.index("--n") + 1:][:1] if "--n" in sys.argv else []
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "scope_standin.py"), out, "tile"] + n, check=True)
    rewrite(out)
    print("geography written:", out)
