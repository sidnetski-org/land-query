"""The area ladder (T-132): every parcel of the national index placed in Stats NZ's 2023 areas, and figures rolled up.

Ladder: parcel -> meshblock -> SA1 -> SA2 -> SA3 -> district (TA) -> region -> New Zealand. Each parcel is placed by
its representative point (rep_x, rep_y, NZTM2000) in one meshblock of Stats NZ's "Meshblock Higher Geographies 2023
(high definition)" layer (Datafinder 111225, CC BY 4.0; full extent, so the sea and islands are covered), which also
names the meshblock's SA1, SA2, SA3, district, region and urban/rural area. Places are named for people by the SA2
(roughly a suburb) and the urban/rural area (a town, or "Other rural ..."), with the commonest LINZ suburb and town of
the area's parcels beside them.

The first figure is the 2023 NZ Index of Deprivation (NZDep2023, University of Otago, CC BY 4.0), published per SA1
(decile 1 = least deprived, 10 = most) and per meshblock where the SA1 file is not used. Higher levels get the decile
spread of their parcels, never an averaged decile (deciles are ranks, not amounts).

Jobs and industry (Stats NZ business demography) and new dwellings consented per SA2, SA3, district, region and NZ are
pipeline/area_stats.py's (T-139): area_stats.parquet beside area_figures.parquet in the same out folder, keyed the same
way (level, code), from this ladder's meshblocks.parquet; it needs no index, so it is built once per Stats NZ release.

Usage:
  areas.py meshblocks GEOJSON OUT_DIR           # once: the Datafinder download -> OUT_DIR/meshblocks.parquet + .json
  areas.py build INDEX MESHBLOCK_DIR NZDEP OUT_DIR
      INDEX: the national index.parquet; NZDEP: NZDep2023 SA1 (or meshblock) table, .xlsx or .csv.
      Writes OUT_DIR/parcel_areas.parquet (one row per parcel), OUT_DIR/area_figures.parquet (one row per area at
      each level) and OUT_DIR/areas.json (sources, counts, how parcels were placed).
"""
import hashlib, json, os, re, sys
from collections import Counter
import numpy as np, pandas as pd
import shapely
from shapely.geometry import shape

MB_LAYER = dict(layer=111225, title="Meshblock Higher Geographies 2023 (high definition)",
                url="https://datafinder.stats.govt.nz/layer/111225/", licence="Stats NZ, CC BY 4.0")
NZDEP = dict(title="NZDep2023 Index of Deprivation", publisher="University of Otago, Department of Public Health",
             licence="CC BY 4.0",
             citation="Atkinson J, Salmond C, Crampton P, Viggers H, Lacey K (2026). NZDep2023 Index of Socioeconomic "
                      "Deprivation: User's Manual, 31 October 2024 updated 17 November 2026. University of Otago.")
NEAREST_M = 1000.0   # a point in no meshblock (none expected: the layer covers the sea) takes the nearest within this

# columns kept from the meshblock layer: (our name, Stats NZ field)
MB_FIELDS = [("mb2023", "MB2023_V1_00"), ("sa1_2023", "SA12023_V1_00"),
             ("sa2_2023", "SA22023_V1_00"), ("sa2_name", "SA22023_V1_00_NAME"),
             ("sa3_2023", "SA32023_V1_00"), ("sa3_name", "SA32023_V1_00_NAME"),
             ("ta2023", "TA2023_V1_00"), ("ta_name", "TA2023_V1_00_NAME"),
             ("regc2023", "REGC2023_V1_00"), ("region_name", "REGC2023_V1_00_NAME"),
             ("ur2023", "UR2023_V1_00"), ("urban_rural_name", "UR2023_V1_00_NAME"),
             ("iur2023_name", "IUR2023_V1_00_NAME"), ("ward_name", "WARD2023_V1_00_NAME"),
             ("landwater", "LANDWATER_NAME")]
LEVELS = [("meshblock", "mb2023", None), ("sa1", "sa1_2023", None), ("sa2", "sa2_2023", "sa2_name"),
          ("sa3", "sa3_2023", "sa3_name"), ("district", "ta2023", "ta_name"),
          ("region", "regc2023", "region_name"), ("nz", None, None)]


def meshblocks(geojson, out):
    """The Datafinder GeoJSON -> meshblocks.parquet (MB_FIELDS + wkb) and meshblocks.json (provenance)."""
    feats = json.load(open(geojson))["features"]
    rows = []
    for f in feats:
        p = f["properties"]
        g = shape(f["geometry"]) if f.get("geometry") else None
        rows.append({**{k: p.get(s) for k, s in MB_FIELDS}, "wkb": shapely.to_wkb(g) if g is not None else None})
    os.makedirs(out, exist_ok=True)
    pd.DataFrame(rows).to_parquet(os.path.join(out, "meshblocks.parquet"), index=False)
    h = hashlib.sha256()
    with open(geojson, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""): h.update(b)
    meta = dict(MB_LAYER, count=len(rows), sha256=h.hexdigest(),
                fetched=pd.Timestamp(os.path.getmtime(geojson), unit="s", tz="UTC").isoformat())
    json.dump(meta, open(os.path.join(out, "meshblocks.json"), "w"), indent=1)
    print(f"{len(rows)} meshblocks -> {out}")


def place(xs, ys, geoms):
    """(index into geoms or -1, how) for each point: "inside" the meshblock holding it, "nearest" within NEAREST_M,
    else unplaced. A point on a shared edge is in both: it takes the lowest index, so the answer is stable. A parcel
    without a point (empty or non-finite rep_x, rep_y) is unplaced: GEOS cannot measure from it (review, 4 Dec)."""
    xs, ys = np.asarray(xs, dtype=float), np.asarray(ys, dtype=float)
    ok = np.isfinite(xs) & np.isfinite(ys)
    pts = shapely.points(np.where(ok, xs, 0.0), np.where(ok, ys, 0.0))
    pts[~ok] = None
    tree = shapely.STRtree(geoms)
    pi, gi = tree.query(pts, predicate="intersects")
    out = np.full(len(pts), -1, dtype=np.int64)
    order = np.lexsort((gi, pi))                     # by point, then by geometry index
    pi, gi = pi[order], gi[order]
    first = np.ones(len(pi), dtype=bool); first[1:] = pi[1:] != pi[:-1]
    out[pi[first]] = gi[first]
    how = np.where(out >= 0, "inside", None).astype(object)
    miss = np.flatnonzero((out < 0) & ok)
    if len(miss):
        mi, mg = tree.query_nearest(pts[miss], max_distance=NEAREST_M, all_matches=False)
        out[miss[mi]] = mg
        how[miss[mi]] = "nearest"
    return out, how


def read_nzdep(path):
    """NZDep2023 table -> (level, DataFrame[code, nzdep_decile, nzdep_score]); level "sa1" or "meshblock".
    Finds the columns by name so the Otago file's exact headings do not matter."""
    low = path.lower()
    df = (pd.read_csv(path, dtype=str, sep="\t" if low.endswith(".txt") else ",") if low.endswith((".csv", ".txt"))
          else pd.read_excel(path, dtype=str))
    cols = {c: re.sub(r"[^a-z0-9]", "", str(c).lower()) for c in df.columns}
    # the meshblock file also names each meshblock's SA1, so look for the meshblock code first
    code = next((c for c, n in cols.items() if n.startswith("mb2023")), None)
    level = "meshblock"
    if code is None:
        code = next((c for c, n in cols.items() if n.startswith("sa12023")), None); level = "sa1"
    dec = next((c for c, n in cols.items() if n in ("nzdep2023", "nzdep2023decile", "nzdepdecile")), None)
    score = next((c for c, n in cols.items() if "score" in n), None)
    if code is None or dec is None: raise RuntimeError(f"NZDep table: no area code or decile column among {list(df.columns)}")
    out = pd.DataFrame(dict(code=df[code].str.strip().str.lstrip("0"),
                            nzdep_decile=pd.to_numeric(df[dec], errors="coerce").astype("Int64"),
                            nzdep_score=pd.to_numeric(df[score], errors="coerce") if score else np.nan))
    out = out[out.nzdep_decile.between(1, 10)]
    if out.code.duplicated().any(): raise RuntimeError("NZDep table: an area appears twice")
    return level, out


def parcel_areas(index, mb, nzdep=None):
    """One row per parcel: parcel_id, the meshblock's ladder columns, placed_by, nzdep_decile, nzdep_score.
    A parcel id twice in the index is refused: the roll-up joins by id, so each copy would be counted once per copy
    (review, 4 Dec), and the query service refuses such area files anyway."""
    dup = index["parcel_id"][index["parcel_id"].duplicated()]
    if len(dup): raise RuntimeError(f"index: {len(dup)} parcel ids appear more than once, for example {dup.unique()[:5].tolist()}")
    # a point on a shared edge takes the lowest index: order by code first, so the answer does not depend on the order
    # the meshblock file was fetched in (T-132 review finding 13)
    mb = mb.sort_values("mb2023", kind="stable").reset_index(drop=True)
    geoms = shapely.from_wkb(mb["wkb"].values)
    k, how = place(index["rep_x"].values, index["rep_y"].values, geoms)
    cols = [c for c, _ in MB_FIELDS]
    got = mb[cols].reset_index(drop=True)
    rows = got.reindex(np.where(k >= 0, k, len(got))).reset_index(drop=True)   # unplaced -> a row of NaN
    rows.insert(0, "parcel_id", index["parcel_id"].values)
    rows["placed_by"] = how
    if nzdep is not None:
        level, t = nzdep
        key = rows["sa1_2023" if level == "sa1" else "mb2023"].astype("string").str.lstrip("0")
        m = key.map(t.set_index("code")["nzdep_decile"]); s = key.map(t.set_index("code")["nzdep_score"])
        rows["nzdep_decile"] = m.astype("Int64"); rows["nzdep_score"] = s.astype(float)
        rows["nzdep_level"] = level
    return rows


def _modes(df, key, col):
    """The commonest non-empty value of col in each key group (ties: the first by name), vectorised."""
    sub = df.loc[df[key].notna() & df[col].notna() & (df[col].astype(str) != ""), [key, col]]
    t = sub.groupby([key, col], observed=True).size().reset_index(name="_n")
    t = t.sort_values([key, "_n", col], ascending=[True, False, True]).drop_duplicates(key)
    return t.set_index(key)[col]


def area_figures(index, pa):
    """One row per area at each level (LEVELS), rolled up from its parcels: counts, land, buildings, addresses,
    the commonest LINZ suburb and town, and the NZDep decile spread (share of parcels in deciles 1-3, 4-7, 8-10)."""
    df = pa.merge(index[["parcel_id", "area_m2", "building_count", "building_m2", "address_count",
                         "suburb_locality", "town_city"]], on="parcel_id", how="left")
    df["nz"] = np.where(df["mb2023"].notna(), "NZ", None)   # unplaced parcels are in no area
    df["_addressed"] = (df.address_count > 0).astype(int)
    has_dep = "nzdep_decile" in df
    if has_dep:
        d = df.nzdep_decile.astype("Float64")
        for lo, hi in ((1, 3), (4, 7), (8, 10)):
            df[f"_b{lo}"] = np.where(d.isna(), np.nan, d.between(lo, hi).astype(float))
        df["_dep"] = d
    out = []
    for level, code, name in LEVELS:
        key = code or "nz"
        sub = df[df[key].notna()]
        g = sub.groupby(key, sort=True)
        f = pd.DataFrame(dict(
            parcels=g.size(), parcel_m2=g.area_m2.sum(), median_parcel_m2=g.area_m2.median(),
            buildings=g.building_count.sum(min_count=1), building_m2=g.building_m2.sum(min_count=1),
            addresses=g.address_count.sum(), addressed_parcels=g._addressed.sum()))
        f["suburb"] = _modes(sub, key, "suburb_locality"); f["town"] = _modes(sub, key, "town_city")
        f["urban_rural"] = _modes(sub, key, "urban_rural_name")
        if has_dep:
            f["nzdep_parcels"] = g._dep.count()
            for lo, hi in ((1, 3), (4, 7), (8, 10)):
                f[f"nzdep_{lo}_{hi}_pct"] = (100 * g[f"_b{lo}"].mean()).round(1)
            if level in ("meshblock", "sa1"):
                f["nzdep_decile"] = g._dep.first().astype("Int64")   # one value per meshblock and SA1
        f["name"] = _modes(sub, key, name) if name else ("New Zealand" if level == "nz" else None)
        f = f.reset_index().rename(columns={key: "code"})
        f.insert(0, "level", level)
        out.append(f)
    res = pd.concat(out, ignore_index=True)
    res["code"] = res["code"].astype(str)
    return res


AREA_FILES = ("area_figures.parquet", "parcel_areas.parquet")


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def check_files(areas_dir, meta):
    """None if areas.json describes the parquet files beside it, else why not. The files and areas.json are each
    written whole but not as a set, so a run cut short can leave new parquet files beside an old areas.json (T-132
    review finding 16): areas.json names each file's sha256. Older areas.json files name none and pass."""
    for n, want in (meta.get("files") or {}).items():
        f = os.path.join(areas_dir, n)
        if os.path.exists(f) and file_sha256(f) != want:
            return f"{f} is not the file areas.json describes (a build cut short?): rebuild the area files (pipeline/areas.py)"
    return None


def build(index_path, mb_dir, nzdep_path, out):
    index = pd.read_parquet(index_path, columns=["parcel_id", "rep_x", "rep_y", "area_m2", "building_count",
                                                 "building_m2", "address_count", "suburb_locality", "town_city"])
    mb = pd.read_parquet(os.path.join(mb_dir, "meshblocks.parquet"))
    nz = read_nzdep(nzdep_path) if nzdep_path and nzdep_path != "-" else None
    pa = parcel_areas(index, mb, nz)
    af = area_figures(index, pa)
    # which build of the index these files describe, so the query service can refuse them beside another (review, 4 Dec)
    pf = os.path.join(os.path.dirname(os.path.abspath(index_path)), "provenance.json")
    iprov = json.load(open(pf)) if os.path.exists(pf) else {}
    os.makedirs(out, exist_ok=True)
    for df, name in ((af, "area_figures.parquet"), (pa, "parcel_areas.parquet")):   # whole files only: a cut-short write
        tmp = os.path.join(out, name + ".tmp")                                         # never looks newer than the index
        df.to_parquet(tmp, index=False); os.replace(tmp, os.path.join(out, name))
    meta = dict(task="T-132", files={n: file_sha256(os.path.join(out, n)) for n in AREA_FILES}, index=os.path.abspath(index_path), index_built=iprov.get("built"),
                index_commit=iprov.get("commit"), parcels=len(pa),
                placed=Counter(x for x in pa.placed_by.dropna()), unplaced=int(pa.placed_by.isna().sum()),
                meshblocks=json.load(open(os.path.join(mb_dir, "meshblocks.json"))),
                nzdep=dict(NZDEP, file=os.path.basename(nzdep_path), level=nz[0], areas=len(nz[1]),
                           parcels_with_decile=int(pa.nzdep_decile.notna().sum())) if nz else None,
                areas={lv: int((af.level == lv).sum()) for lv, _, _ in LEVELS})
    tmp = os.path.join(out, "areas.json.tmp")
    json.dump(meta, open(tmp, "w"), indent=1, default=int); os.replace(tmp, os.path.join(out, "areas.json"))
    print(json.dumps(meta, indent=1, default=int))


if __name__ == "__main__":
    if sys.argv[1:2] == ["meshblocks"]: meshblocks(*sys.argv[2:4])
    elif sys.argv[1:2] == ["build"]: build(*sys.argv[2:6])
    else: print(__doc__); sys.exit(2)
