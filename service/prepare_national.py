"""Turn a national index (T-102) into results the query service reads:
  prepare_national.py INDEX_DIR OUT_DIR [AREAS_DIR [--areas-if-present]]

INDEX_DIR holds index.parquet, provenance.json and run.json from a national build or release. OUT_DIR gets:
- units.parquet: every column but the shape and title references, with parcel_id as unit_id, the 40 km tile the
  parcel was built in as block_id (named by its south-west corner) and the box around it (bbox_*), for area queries;
- provenance.json: for each source, its address and, per tile, when it was fetched and how many records it held;
  marked "dataset": "national" so the service uses the national catalogue;
- RUN.txt: which build this is.

AREAS_DIR (optional, T-132): pipeline/areas.py's output for this index (parcel_areas.parquet, areas.json). Its
columns AREA_COLS (area_text.py) are joined by parcel id (empty for a parcel it lacks), and its sources become the
`meshblocks` and `nzdep` provenance entries, the same for every tile. Area files that name another build of the index
(areas.json's index_built and index_commit, from 4 Dec) are refused; how many of the index's parcels they lack is
printed and kept in the provenance (review, 4 Dec: stale files were joined silently). AREAS_DIR must hold both
parcel_areas.parquet and areas.json. With --areas-if-present (the free service's publish, the host's start), a folder
holding neither is skipped with a warning and the service answers without area columns; one of the two alone, or files
areas.json does not describe or that name another build of the index, still stop the preparation (T-132, 5 Dec).
"""
import json, os, sys
import numpy as np
import pandas as pd
import shapely
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from area_text import AREA_COLS
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
from areas import check_files

TILE = 40_000


def tile_keys(x0s, y0s):
    return [f"{int(x)}_{int(y)}" for x, y in zip(x0s, y0s)]


NEEDED = ("parcel_areas.parquet", "areas.json")   # what prepare reads from AREAS_DIR


def area_files(areas_dir, if_present=False):
    """AREAS_DIR to join, or None. Both files there: the folder (prepare then checks they describe each other and this
    index). Neither (or no folder): None with a warning if if_present, else stop. Only one: stop (a set cut short)."""
    if not areas_dir: return None
    have = [n for n in NEEDED if os.path.isfile(os.path.join(areas_dir, n))]
    if len(have) == len(NEEDED): return areas_dir
    if not have and if_present:
        print(f"warning: no area files in {areas_dir} (parcel_areas.parquet, areas.json): preparing without the area "
              "columns, so parcels have no `area`", file=sys.stderr)
        return None
    missing = [n for n in NEEDED if n not in have]
    sys.exit(f"{areas_dir}: the area files are incomplete, {', '.join(missing)} missing: rebuild them (pipeline/areas.py)")


def read_areas(areas_dir):
    """(parcel_id-indexed DataFrame of AREA_COLS, areas.json) from pipeline/areas.py's output."""
    import pyarrow.parquet as pq
    f = os.path.join(areas_dir, "parcel_areas.parquet")
    have = set(pq.read_schema(f).names)   # built without the NZDep file: no decile column, so every decile is empty
    pa = pd.read_parquet(f, columns=["parcel_id"] + [c for c in AREA_COLS if c in have])
    if pa.parcel_id.duplicated().any(): sys.exit("parcel_areas.parquet: a parcel appears twice")
    meta = json.load(open(os.path.join(areas_dir, "areas.json")))
    bad = check_files(areas_dir, meta)
    if bad: sys.exit(bad)
    for c in AREA_COLS:
        pa[c] = (pa[c] if c in pa else pd.Series(pd.NA, index=pa.index)).astype("Int64" if c == "nzdep_decile" else "string")
    return pa.set_index("parcel_id"), meta


def check_areas_build(meta, prov):
    """Stop when areas.json names a different build of the index than provenance.json (built, commit). Older area files
    name none: they pass, and the count of parcels they lack (printed, and in the provenance) is the only check."""
    for k in ("built", "commit"):
        a, i = meta.get(f"index_{k}"), prov.get(k)
        if a is not None and i is not None and a != i:
            sys.exit(f"the area files were built from the index {k} {a}, this index is {k} {i}: rebuild them (pipeline/areas.py)")


def area_sources(meta, blocks):
    """The `meshblocks` and `nzdep` provenance entries from areas.json: one file each, the same for every tile."""
    out = {}
    mb = meta.get("meshblocks") or {}
    out["meshblocks"] = dict(url=mb.get("url"), licence=mb.get("licence"),
                             by_block={b: {f: mb.get(f) for f in ("fetched", "sha256", "count") if mb.get(f) is not None} for b in blocks})
    nz = meta.get("nzdep")
    if nz:
        out["nzdep"] = dict(url=None, licence=f"{nz.get('publisher')}, {nz.get('licence')}", citation=nz.get("citation"),
                            by_block={b: {f: nz.get(f) for f in ("file", "level", "areas") if nz.get(f) is not None} for b in blocks})
    return out


def prepare(index_dir, out, areas_dir=None, batch=200_000):
    """Write OUT/units.parquet a batch at a time, so the whole country fits in about half a gigabyte of memory (read
    whole, it took 5.3 GB: service review, 16 Nov)."""
    import pyarrow as pa, pyarrow.parquet as pq
    prov = json.load(open(os.path.join(index_dir, "provenance.json")))
    # each parcel's tile: the one holding its representative point, as in the build
    tiles = np.array([t["tile"][:2] for t in prov["tiles"]])
    ox, oy = tiles[:, 0].min() % TILE, tiles[:, 1].min() % TILE
    known = set(tile_keys(tiles[:, 0], tiles[:, 1]))
    src = pq.ParquetFile(os.path.join(index_dir, "index.parquet"))
    keep = [c for c in src.schema_arrow.names if c not in ("titles", "title_types", "geometry_wkb")]   # never served (T-106)
    areas, areas_meta = read_areas(areas_dir) if areas_dir else (None, None)
    if areas_meta is not None: check_areas_build(areas_meta, prov)
    lacking = 0
    os.makedirs(out, exist_ok=True)
    writer, n = None, 0
    for b in src.iter_batches(batch_size=batch, columns=keep + ["geometry_wkb"]):
        bounds = shapely.bounds(shapely.from_wkb(b.column("geometry_wkb").to_numpy(zero_copy_only=False)))
        rx, ry = b.column("rep_x").to_numpy(zero_copy_only=False), b.column("rep_y").to_numpy(zero_copy_only=False)
        block = tile_keys(np.floor((rx - ox) / TILE) * TILE + ox, np.floor((ry - oy) / TILE) * TILE + oy)
        stray = set(block) - known
        if stray: sys.exit(f"parcels in tiles the build does not list: {sorted(stray)[:5]}")
        cols = {("unit_id" if c == "parcel_id" else c): b.column(c) for c in keep}
        names = list(cols)
        names.insert(1, "block_id")
        cols["block_id"] = pa.array(block, pa.string())
        for k, name in enumerate(("bbox_xmin", "bbox_ymin", "bbox_xmax", "bbox_ymax")):
            cols[name] = pa.array(bounds[:, k], pa.float64()); names.append(name)
        if areas is not None:   # each parcel's area columns, by its id; empty where the area files lack it
            ids = b.column("parcel_id").to_numpy(zero_copy_only=False)
            lacking += int((~pd.Index(ids).isin(areas.index)).sum())
            got = areas.reindex(ids)
            for c in AREA_COLS:
                if c in cols: sys.exit(f"the index already has {c}: prepare it without AREAS_DIR")
                v = got[c].astype(object).where(got[c].notna(), None).tolist()   # plain values, None for empty
                cols[c] = pa.array(v, pa.int64() if c == "nzdep_decile" else pa.string()); names.append(c)
        t = pa.table({c: cols[c] for c in names})
        if writer is None:
            schema = pa.schema([f.with_type(pa.string()) if pa.types.is_null(f.type) else f for f in t.schema])   # a column empty in the first batch
            writer = pq.ParquetWriter(os.path.join(out, "units.parquet"), schema, compression="zstd")
        writer.write_table(t.cast(writer.schema), row_group_size=100_000); n += t.num_rows
    writer.close()
    sources = {}
    for t in prov["tiles"]:
        key = tile_keys([t["tile"][0]], [t["tile"][1]])[0]
        for k, v in t.items():
            if isinstance(v, list) and v and all(isinstance(x, dict) and "collection" in x for x in v):   # elevation: surveys
                s = sources.setdefault(k, dict(url=None, licence=v[0].get("licence"), by_block={}))
                s["by_block"][key] = [dict(dataset=x.get("title"), collection=x.get("collection"), files=len(x.get("items") or []),
                                           fetched=x.get("fetched")) for x in v]
            if k == "lakes_rivers" and isinstance(v, int):   # a count only: Topo50 lakes and LINZ river areas in the window
                s = sources.setdefault(k, dict(url=None, licence="LINZ, CC BY 4.0", by_block={}))
                s["by_block"][key] = dict(features=v)
            if not isinstance(v, dict): continue
            s = sources.setdefault(k, dict(url=v.get("url"), same_as=v.get("same_as"), licence=v.get("licence"), by_block={}))
            s["by_block"][key] = {f: v.get(f) for f in ("fetched", "features", "sha256", "file") if v.get(f) is not None}
    if areas_meta is not None:
        sources.update(area_sources(areas_meta, sorted(known)))
        sources["meshblocks"]["index"] = dict(built=areas_meta.get("index_built"), commit=areas_meta.get("index_commit"),
                                              parcels_lacking=lacking)
        if lacking: print(f"warning: {lacking:,} of the index's {n:,} parcels are not in the area files: their area columns are empty")
    sources["dataset"] = "national"
    sources["build"] = dict(built=prov.get("built"), commit=prov.get("commit"))
    json.dump(sources, open(os.path.join(out, "provenance.json"), "w"))
    run = json.load(open(os.path.join(index_dir, "run.json"))) if os.path.exists(os.path.join(index_dir, "run.json")) else {}
    open(os.path.join(out, "RUN.txt"), "w").write(
        f"National index built {prov.get('built')} from commit {prov.get('commit')}: {n:,} parcels in {len(known)} tiles"
        + (f" ({run.get('shares')} shares)" if run.get("shares") else "") + "\n")
    print(f"{n:,} parcels, {len(sources) - 2} sources -> {out}")


def main(argv):
    if_present = "--areas-if-present" in argv
    args = [a for a in argv if a != "--areas-if-present"]
    if len(args) not in (2, 3) or (if_present and len(args) != 3): sys.exit(__doc__)
    prepare(args[0], args[1], area_files(args[2] if len(args) == 3 else None, if_present))


if __name__ == "__main__":
    main(sys.argv[1:])
