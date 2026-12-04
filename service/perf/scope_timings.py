"""Times district/region scoped search and export on a prepared results folder. usage: scope_timings.py RESULTS (a prepared national results folder, real or scope_standin.py's)"""
import os, resource, statistics, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from landquery import LandQuery, QueryError
import export as ex
res = sys.argv[1]
t = time.perf_counter(); q = LandQuery(res, "public"); init = time.perf_counter() - t
t = time.perf_counter(); lad = q.ladder(); first = time.perf_counter() - t
n = {c: q._run('SELECT count(*) FROM units WHERE ta2023 = ?', [c])[0][0] for c in lad["district"]}
big, small = max(n, key=n.get), min(n, key=n.get)
rn = {c: q._run('SELECT count(*) FROM units WHERE regc2023 = ?', [c])[0][0] for c in lad["region"]}
rbig = max(rn, key=rn.get)
print(f"init {init:.2f} s; ladder read (first scoped call only) {first:.2f} s; {len(lad['district'])} districts, {len(lad['region'])} regions")
print(f"largest district {big}: {n[big]:,} parcels; smallest {small}: {n[small]:,}; largest region {rbig}: {rn[rbig]:,}")
W = [dict(column="zone_class", op="=", value="residential"), dict(column="area_m2", op=">=", value=800),
     dict(column="liq_class", op="!=", value="Possible")]
COLS = ["address", "territorial_authority", "zone", "zone_class", "area_m2", "slope_mean_deg", "flood_area_pct",
        "tsunami_zone", "liq_class", "cons_dist_m"]
cases = [
    ("search district small, name, 3 conditions", lambda: q.search(district=lad["district"][small], where=W, columns=COLS, limit=500)),
    ("search district largest, code, 3 conditions", lambda: q.search(district=big, where=W, columns=COLS, limit=500)),
    ("search district largest, no conditions, all columns", lambda: q.search(district=big)),
    ("search district largest, offset 100,000", lambda: q.search(district=big, columns=COLS, limit=500, offset=100_000)),
    ("search region largest, 3 conditions", lambda: q.search(region=rbig, where=W, columns=COLS, limit=500)),
    ("unknown district (refused with close matches)", lambda: q.search(district="Test Distrct 01")),
    ("export district small, 10 columns, 3 conditions", lambda: ex.export(q, COLS, W, district=small)),
    ("export district largest, 10 columns, 3 conditions (5,000 rows)", lambda: ex.export(q, COLS, W, district=big)),
    ("export region largest, 10 columns + 4 notes, 1 condition", lambda: ex.export(q, COLS + ["tsunami_zone_note", "liq_note", "cons_note", "track_note"], W[:1], region=rbig)),
    ("export district largest, 21 columns (1,000 rows)", lambda: ex.export(q, q.columns[:21], None, district=big)),
]
for label, f in cases:
    ts = []
    for _ in range(5):
        t = time.perf_counter()
        try: r = f()
        except QueryError as e: r = {"error": str(e)}
        ts.append(time.perf_counter() - t)
    extra = (f"total {r['total']:,}, rows {r.get('count', len(r.get('rows', [])))}" + (f", csv {len(r['csv'].encode()) / 1e6:.2f} MB" if "csv" in r else "")) if "total" in r else r["error"][:90]
    print(f"{label}: first {ts[0]:.3f} s, median {statistics.median(ts):.3f} s, max {max(ts):.3f} s | {extra}")
print(f"peak RSS {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20:.2f} GB")
