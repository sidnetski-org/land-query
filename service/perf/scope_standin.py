"""A 2.47M-parcel stand-in of the service's national results, with the real column schema (from the test fixture
prepared with areas, ladder and all four join files), synthetic values; districts and regions sized like NZ's.
usage: scope_standin.py OUT_DIR ORDER(tile|random) [N] (N parcels, default 2,470,000)"""
import json, os, shutil, sys, contextlib, io
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import duckdb, numpy as np, pandas as pd
import test_service as T
out, order = sys.argv[1], sys.argv[2]
N = int(sys.argv[3]) if len(sys.argv) > 3 else 2_470_000
with contextlib.redirect_stdout(io.StringIO()):
    src = T.ladder_fixture(dict(tsunami=lambda d: T.hazard_dirs(d)[0], liquefaction=lambda d: T.hazard_dirs(d)[1],
                                conservation=T.conservation_dir, tracks=T.tracks_dir))
os.makedirs(out, exist_ok=True)
for f in os.listdir(src):
    if f != "units.parquet": shutil.copy(os.path.join(src, f), out)
db = duckdb.connect(config=dict(threads=4, memory_limit="2GB"))
schema = db.execute(f"DESCRIBE SELECT * FROM read_parquet('{src}/units.parquet')").fetchall()
rng = np.random.default_rng(7)
# 67 districts, Zipf-like sizes with the largest about 22% (Auckland's share); 16 regions
w = 1 / np.arange(1, 68) ** 1.15; w[0] *= 2.2; w /= w.sum()
dist = rng.choice(67, N, p=w)
reg = dist % 16
tile = dist * 7 + rng.integers(0, 7, N)              # each district in ~7 tiles of its own, as the build's 40 km tiles
blocks = np.array([f"{1000000 + 40000 * (t % 30)}_{4700000 + 40000 * (t // 30)}" for t in range(67 * 7)])
ids = rng.permutation(N) + 1_000_000
df = pd.DataFrame(dict(unit_id=ids, block_id=blocks[tile], _dist=dist, _reg=reg, _tile=tile))
df = df.sort_values(["_tile", "unit_id"] if order == "tile" else ["unit_id"]).reset_index(drop=True)
if order == "random": df = df.sample(frac=1, random_state=3).reset_index(drop=True)
db.register("base", df)
note = "x" * 300
sel = []
for name, typ, *_ in schema:
    if name == "unit_id": sel.append("unit_id::BIGINT AS unit_id")
    elif name == "block_id": sel.append("block_id")
    elif name == "ta2023": sel.append("lpad(_dist::VARCHAR, 3, '0') AS ta2023")
    elif name == "ta_name": sel.append("'Test District ' || lpad(_dist::VARCHAR, 3, '0') AS ta_name")
    elif name == "regc2023": sel.append("lpad(_reg::VARCHAR, 2, '0') AS regc2023")
    elif name == "region_name": sel.append("'Test Region ' || lpad(_reg::VARCHAR, 2, '0') AS region_name")
    elif name == "territorial_authority": sel.append("'Test District ' || lpad(_dist::VARCHAR, 3, '0') AS territorial_authority")
    elif name == "appellation": sel.append("'Lot ' || (unit_id % 97) || ' DP ' || (unit_id // 97) AS appellation")
    elif name == "zone_class": sel.append("CASE WHEN unit_id % 5 = 4 THEN NULL ELSE ['residential','rural','business','industrial','open space'][1 + unit_id % 5] END AS zone_class")
    elif name == "area_m2": sel.append("(200 + (hash(unit_id) % 5000))::DOUBLE AS area_m2")
    elif name == "slope_mean_deg": sel.append("((hash(unit_id) % 300) / 10.0)::DOUBLE AS slope_mean_deg")
    elif name == "liq_class": sel.append("CASE WHEN unit_id % 7 = 0 THEN 'Possible' WHEN unit_id % 7 = 1 THEN 'Unlikely' END AS liq_class")
    elif name == "tsunami_zone": sel.append("CASE WHEN unit_id % 11 = 0 THEN 'Red' WHEN unit_id % 11 = 1 THEN 'Outside' END AS tsunami_zone")
    elif name.endswith("_note"): sel.append(f"'{note}' AS \"{name}\"")
    elif name.startswith("bbox_") or name.startswith("rep_"): sel.append(f"(_tile * 1000 + unit_id % 1000)::DOUBLE AS \"{name}\"")
    elif typ == "VARCHAR": sel.append(f"'v' || (unit_id % 13) AS \"{name}\"")
    elif typ == "BOOLEAN": sel.append(f"(unit_id % 2 = 0) AS \"{name}\"")
    elif typ in ("BIGINT", "INTEGER"): sel.append(f"(unit_id % 50)::{typ} AS \"{name}\"")
    else: sel.append(f"((hash(unit_id) % 1000) / 10.0)::{typ} AS \"{name}\"")
db.execute(f"COPY (SELECT {', '.join(sel)} FROM base) TO '{out}/units.parquet' (FORMAT PARQUET, COMPRESSION zstd, ROW_GROUP_SIZE 100000)")
# provenance: every block of the stand-in, with the fixture's block entry
prov = json.load(open(os.path.join(out, "provenance.json")))
for k, v in prov.items():
    if isinstance(v, dict) and isinstance(v.get("by_block"), dict) and "0_0" in v["by_block"]:
        v["by_block"] = {b: v["by_block"]["0_0"] for b in blocks}
json.dump(prov, open(os.path.join(out, "provenance.json"), "w"))
print(out, os.path.getsize(f"{out}/units.parquet") // 2**20, "MB;", len(schema), "columns; largest district share",
      round(np.bincount(dist).max() / N, 3))
