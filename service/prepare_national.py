"""Turn a national index (T-102) into results the query service reads:
  prepare_national.py INDEX_DIR OUT_DIR [AREAS_DIR [--areas-if-present]]

INDEX_DIR holds index.parquet, provenance.json and run.json from a national build or release. OUT_DIR gets:
- units.parquet: every column but the shape and title references, with parcel_id as unit_id, the 40 km tile the
  parcel was built in as block_id (named by its south-west corner) and the box around it (bbox_*), for area queries;
- provenance.json: for each source, its address and, per tile, when it was fetched and how many records it held;
  marked "dataset": "national" so the service uses the national catalogue;
- RUN.txt: which build this is.

AREAS_DIR (optional, T-132): pipeline/areas.py's output for this index (parcel_areas.parquet, areas.json), and
pipeline/area_stats.py's (area_stats.parquet, area_stats.json; T-139) when there: OUT_DIR/area_stats.json then holds
each SA2's jobs and new dwellings consented for the parcels' `area`, with `business` and `dwellings` provenance. Its
columns AREA_COLS (area_text.py) are joined by parcel id (empty for a parcel it lacks), and its sources become the
`meshblocks` and `nzdep` provenance entries, the same for every tile. The ladder's district and region (SCOPE_COLS,
T-136) are joined too when the area files have all four columns: a search and export scope, never a served column. Area files that name another build of the index
(areas.json's index_built and index_commit, from 4 Dec) are refused; how many of the index's parcels they lack is
printed and kept in the provenance (review, 4 Dec: stale files were joined silently). AREAS_DIR must hold both
parcel_areas.parquet and areas.json. With --areas-if-present (the free service's publish, the host's start), a folder
holding neither is skipped with a warning and the service answers without area columns; one of the two alone, or files
areas.json does not describe or that name another build of the index, still stop the preparation (T-132, 5 Dec).

--tsunami DIR, --liquefaction DIR (optional, T-134), --conservation DIR (optional, T-139, pipeline/conservation.py's
folder: parcel_conservation.parquet, build.json, lands.json; national, so its file must hold every parcel of the index),
--tracks DIR (optional, T-139, pipeline/tracks.py's folder: parcel_tracks.parquet, build.json, tracks.json; national
the same way): pipeline/tsunami.py's and pipeline/liquefaction.py's folders
(parcel_tsunami.parquet or parcel_liquefaction.parquet, build.json, and zones.json or areas.json). Their columns
(HAZARD_COLS) are joined by parcel id like the area columns, and each becomes a provenance entry (`tsunami`,
`liquefaction`) naming every council source with its licence, credit and fetch date, per tile for the tiles it covers.
With --tsunami-if-present / --liquefaction-if-present a folder holding none of the three is skipped with a warning; a
set cut short, a parcel named twice, a parcel file build.json does not describe (rows, sha256), a build from other
fetches than zones.json/areas.json records, from another index build, or whose parcels are not exactly the index's
parcels in the districts its sources cover, always stops the preparation (refused as stale: rebuild it).
"""
import json, os, sys
import numpy as np
import pandas as pd
import shapely
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from area_text import AREA_COLS, SCOPE_COLS   # SCOPE_COLS (T-136): the ladder's district and region, a scope only
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
from areas import check_files

TILE = 40_000

# T-134: the hazard join files, each from its pipeline step's folder (site/publish_full.sh builds them for the map)
HAZARDS = {
    "tsunami": dict(file="parcel_tsunami.parquet", record="zones.json", builder="pipeline/tsunami.py", label="tsunami zone",
                    cols={"tsunami_zone": "string", "tsunami_zone_pct": "double", "tsunami_zone_note": "string"}),
    "liquefaction": dict(file="parcel_liquefaction.parquet", record="areas.json", builder="pipeline/liquefaction.py", label="liquefaction",
                         cols={"liq_class": "string", "liq_pct": "double", "liq_note": "string"}),
    # T-139: DOC's public conservation land, joined the same way; one national source (no districts): every parcel of
    # the index must be in the file
    "conservation": dict(file="parcel_conservation.parquet", record="lands.json", builder="pipeline/conservation.py", label="conservation land",
                         national=True,
                         cols={"cons_type": "string", "cons_dist_m": "double", "cons_name": "string", "cons_pct": "double",
                               "cons_strip_m": "double", "cons_note": "string"}),
    # T-139: DOC's tracks, national the same way (pipeline/tracks.py's folder: parcel_tracks.parquet, build.json,
    # tracks.json); the map's short track_note_map is not served
    "tracks": dict(file="parcel_tracks.parquet", record="tracks.json", builder="pipeline/tracks.py", label="DOC tracks",
                   national=True,
                   cols={"track_type": "string", "track_dist_m": "double", "track_name": "string", "track_note": "string"}),
}
HAZARD_COLS = [c for h in HAZARDS.values() for c in h["cols"]]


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
    # the district and region codes and names (T-136 scope): all four or none (area files from before them: no scope)
    scope = SCOPE_COLS if set(SCOPE_COLS) <= have else []
    pa = pd.read_parquet(f, columns=["parcel_id"] + [c for c in AREA_COLS if c in have] + scope)
    if pa.parcel_id.duplicated().any(): sys.exit("parcel_areas.parquet: a parcel appears twice")
    meta = json.load(open(os.path.join(areas_dir, "areas.json")))
    bad = check_files(areas_dir, meta)
    if bad: sys.exit(bad)
    for c in AREA_COLS:
        pa[c] = (pa[c] if c in pa else pd.Series(pd.NA, index=pa.index)).astype("Int64" if c == "nzdep_decile" else "string")
    for c in scope: pa[c] = pa[c].astype("string")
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


def read_area_stats(areas_dir):
    """T-139: (DataFrame, area_stats.json) from pipeline/area_stats.py's files in AREAS_DIR, or None when there are
    none (a warning: parcels' `area` then has no jobs or new dwellings). Files area_stats.json does not describe stop."""
    if not areas_dir or not os.path.isfile(os.path.join(areas_dir, "area_stats.json")):
        if areas_dir: print(f"warning: no area_stats.json in {areas_dir}: parcels' area has no jobs or new dwellings "
                            "(pipeline/area_stats.py build)", file=sys.stderr)
        return None
    import area_stats
    try: return area_stats.load(areas_dir)
    except (OSError, RuntimeError) as e: sys.exit(str(e))


def write_area_stats(st, out, blocks):
    """OUT/area_stats.json, the SA2 table the query services read (area_text.area_summary), and the `business` and
    `dwellings` provenance entries (one file each, the same for every tile). None: an old OUT/area_stats.json goes."""
    f = os.path.join(out, "area_stats.json")
    if st is None:
        if os.path.exists(f): os.remove(f)
        return {}
    import area_stats
    df, meta = st
    tmp = f + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh: json.dump(area_stats.sa2_table(df, meta), fh, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, f)
    out_ = {}
    for k, period in (("business", f"February {meta['business']['year']} (and {meta['business']['prev_year']})"),
                      ("dwellings", f"{meta['dwellings']['dw_period']} (and {meta['dwellings']['dw_prev_period']})")):
        m = meta[k]
        rec = {x: m.get(x) for x in ("file", "sha256", "fetched") if m.get(x) is not None}
        out_[k] = dict(url=m.get("source"), licence=m.get("licence"), dataset=m.get("title"), period=period,
                       credit=meta["credits"][k], by_block={b: rec for b in blocks})
    return out_


def hazard_files(kind, folder, if_present=False):
    """FOLDER to join for this hazard (tsunami, liquefaction), or None: as area_files, over the parcel file, build.json
    and the fetch's record (zones.json or areas.json)."""
    if not folder: return None
    h = HAZARDS[kind]; need = (h["file"], "build.json", h["record"])
    have = [n for n in need if os.path.isfile(os.path.join(folder, n))]
    if len(have) == len(need): return folder
    if not have and if_present:
        print(f"warning: no {kind} files in {folder} ({', '.join(need)}): preparing without the {kind} columns "
              f"({', '.join(h['cols'])})", file=sys.stderr)
        return None
    missing = [n for n in need if n not in have]
    sys.exit(f"{folder}: the {kind} files are incomplete, {', '.join(missing)} missing: rebuild them ({h['builder']} build INDEX {folder})")


def read_hazard(kind, folder, prov, index_ta):
    """(parcel_id-indexed DataFrame of the hazard's columns, {district: source name}, the record, build.json), after
    every check that the parcel file is this index's and its fetch's (stops with why otherwise). index_ta: the index's
    parcel_id and territorial_authority columns (a pyarrow Table: Arrow strings, not 3 million Python ones)."""
    import pyarrow as pa, pyarrow.compute as pc
    from hashlib import sha256
    h = HAZARDS[kind]; f = os.path.join(folder, h["file"])
    redo = f"rebuild it ({h['builder']} build INDEX {folder})"
    rec = json.load(open(os.path.join(folder, h["record"])))
    b = json.load(open(os.path.join(folder, "build.json")))
    df = pd.read_parquet(f)
    lacks = [c for c in ["parcel_id"] + list(h["cols"]) if c not in df.columns]
    if lacks: sys.exit(f"{f} lacks {lacks}: {redo}")
    if df.parcel_id.duplicated().any(): sys.exit(f"{f}: {int(df.parcel_id.duplicated().sum()):,} parcel ids appear more than once: {redo}")
    # build.json describes this file: written together (keep_last.replace_together), so a mismatch is a copy or a hand edit
    if b.get("sha256"):
        hs = sha256()
        with open(f, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""): hs.update(chunk)
        if hs.hexdigest() != b["sha256"]: sys.exit(f"{f} is not the file build.json describes: {redo}")
    want_n = b.get("parcels", sum(c.get("parcels", 0) for c in (b.get("counts") or {}).values()))
    if want_n != len(df): sys.exit(f"{f} holds {len(df):,} parcels, build.json says {want_n:,}: {redo}")
    # ... and was placed with the fetch the record describes now: a refetch since (a new zones.json) makes it stale
    live = {k: m for k, m in rec.items() if isinstance(m, dict) and not m.get("failed")}
    used = b.get("sources") if b.get("sources") is not None else {k: None for k in (b.get("counts") or {})}
    if set(used) != set(live) or any(v is not None and v != live[k].get("fetched") for k, v in used.items()):
        sys.exit(f"{f} was placed with other fetches ({json.dumps(used, sort_keys=True)}) than {h['record']} records now "
                 f"({json.dumps({k: m.get('fetched') for k, m in live.items()}, sort_keys=True)}): {redo}")
    # ... on this build of the index
    for k in ("built", "commit"):
        a, i = b.get(f"index_{k}"), prov.get(k)
        if a is not None and i is not None and a != i:
            sys.exit(f"{f} was placed on the index {k} {a}, this index is {k} {i}: {redo}")
    # ... and holds exactly the index's parcels in the districts its sources cover (an older build.json names no index:
    # this is then the check, and it catches a file of another index whatever build.json says)
    if h.get("national"):   # one source for the whole country (T-139): every parcel of the index, each from it
        (only,) = live or [None]
        if only is None: sys.exit(f"{folder}/{h['record']} records no source read: {redo}")
        district = NationalSource(only)
        want = set(index_ta.column("parcel_id").to_pylist()); where = "the index"
    else:
        district = {d: k for k, m in live.items() for d in m.get("districts") or []}
        inside = pc.is_in(index_ta.column("territorial_authority"), value_set=pa.array(sorted(district), pa.string()))
        want = set(pc.filter(index_ta.column("parcel_id"), pc.fill_null(inside, False)).to_pylist())
        where = f"the index's parcels in {', '.join(sorted(district))}"
    have = set(df.parcel_id.tolist())
    if want != have:
        sys.exit(f"{f} is not this index's: {len(have - want):,} of its parcels are not {where}, "
                 f"and {len(want - have):,} of those are not in it: {redo}")
    for c, t in h["cols"].items():
        df[c] = df[c].astype("string" if t == "string" else "Float64")
    return df.set_index("parcel_id")[list(h["cols"])], district, live, b


class NationalSource(dict):
    """{district: source} for a national join file (T-139): every district, the same source."""
    def __init__(self, source): super().__init__(); self.source = source
    def __missing__(self, d): return self.source


def hazard_source(kind, live, b, blocks):
    """The provenance entry of a hazard: every council source with its licence, credit and fetch date (and, for a source
    kept from an earlier month, as of when), and per tile the sources whose parcels lie in it."""
    each = {}
    for k, m in sorted(live.items()):
        e = dict(url=m.get("url"), licence=m.get("licence"), credit=m.get("credit") or f"{m.get('note')}; {m.get('licence')}",
                 fetched=m.get("fetched"), districts=m.get("districts"))
        if m.get("level"): e["level"] = m["level"]
        if m.get("stale"): e["as_of"] = (m.get("fetched") or "")[:10]; e["stale"] = m["stale"]
        each[k] = e
    return dict(url=None, licence="; ".join(f"{k}: {e['licence']}" for k, e in each.items()), sources=each,
                index=dict(built=b.get("index_built"), commit=b.get("index_commit"), parcels=b.get("parcels")),
                by_block={blk: [dict(source=k, **{f: each[k][f] for f in ("url", "licence", "credit", "fetched", "as_of") if each[k].get(f)})
                                for k in sorted(ks)] for blk, ks in sorted(blocks.items())})


def prepare(index_dir, out, areas_dir=None, batch=200_000, hazards=None):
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
    stats = read_area_stats(areas_dir)   # T-139: checked before anything is written
    # the hazard join files (T-134): every check before anything is written
    haz = {}
    hazards = {k: v for k, v in (hazards or {}).items() if v}
    if hazards:
        index_ta = pq.read_table(os.path.join(index_dir, "index.parquet"), columns=["parcel_id", "territorial_authority"])
        for kind, folder in hazards.items():
            df, district, live, b = read_hazard(kind, folder, prov, index_ta)
            clash = [c for c in HAZARDS[kind]["cols"] if c in keep]
            if clash: sys.exit(f"the index already has {clash}: prepare it without --{kind}")
            haz[kind] = dict(df=df, district=district, live=live, build=b, blocks={})
        del index_ta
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
            for c in AREA_COLS + [c for c in SCOPE_COLS if c in areas.columns]:
                if c in cols: sys.exit(f"the index already has {c}: prepare it without AREAS_DIR")
                v = got[c].astype(object).where(got[c].notna(), None).tolist()   # plain values, None for empty
                cols[c] = pa.array(v, pa.int64() if c == "nzdep_decile" else pa.string()); names.append(c)
        if haz:
            ids = b.column("parcel_id").to_numpy(zero_copy_only=False)
            ta = b.column("territorial_authority").to_pylist()
            for kind, hz in haz.items():
                got = hz["df"].reindex(ids)
                for c, t in HAZARDS[kind]["cols"].items():
                    v = got[c].astype(object).where(got[c].notna(), None).tolist()
                    cols[c] = pa.array(v, pa.float64() if t == "double" else pa.string()); names.append(c)
                for blk, d, placed in zip(block, ta, got.index.isin(hz["df"].index)):   # the tiles each source reaches
                    if placed: hz["blocks"].setdefault(blk, set()).add(hz["district"][d])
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
            if k in ("zoning", "hazards") and v and all(isinstance(x, dict) for x in v.values()):
                # keyed by council (hazards: "District|kind"): keep each council's source, so an export or answer can
                # credit the councils its rows come from, with their own licence words (review 5 Dec: they were dropped)
                s = sources.setdefault(k, dict(url=None, licence="CC BY 4.0, stated on each council's dataset", by_block={}))
                s["by_block"][key] = [dict(source=x.get("district") or name.split("|")[0], **{f: x[f] for f in ("kind", "plan", "label", "licence", "fetched") if x.get(f)},
                                           url=x.get("url") or (x.get("urls") or [None])[0]) for name, x in sorted(v.items())]
                continue
            s = sources.setdefault(k, dict(url=v.get("url"), same_as=v.get("same_as"), licence=v.get("licence"), by_block={}))
            s["by_block"][key] = {f: v.get(f) for f in ("fetched", "features", "sha256", "file") if v.get(f) is not None}
    if areas_meta is not None:
        sources.update(area_sources(areas_meta, sorted(known)))
        sources["meshblocks"]["index"] = dict(built=areas_meta.get("index_built"), commit=areas_meta.get("index_commit"),
                                              parcels_lacking=lacking)
        if lacking: print(f"warning: {lacking:,} of the index's {n:,} parcels are not in the area files: their area columns are empty")
    sources.update(write_area_stats(stats, out, sorted(known)))
    if stats is not None: print(f"area stats: {len(stats[0][stats[0].level == 'sa2'])} SA2s (jobs February {stats[1]['business']['year']}, new dwellings {stats[1]['dwellings']['dw_period']})")
    for kind, hz in haz.items():
        sources[kind] = hazard_source(kind, hz["live"], hz["build"], hz["blocks"])
        print(f"{kind}: {len(hz['df']):,} parcels joined from {', '.join(sorted(hz['live']))}")
    sources["dataset"] = "national"
    sources["build"] = dict(built=prov.get("built"), commit=prov.get("commit"))
    json.dump(sources, open(os.path.join(out, "provenance.json"), "w"))
    run = json.load(open(os.path.join(index_dir, "run.json"))) if os.path.exists(os.path.join(index_dir, "run.json")) else {}
    open(os.path.join(out, "RUN.txt"), "w").write(
        f"National index built {prov.get('built')} from commit {prov.get('commit')}: {n:,} parcels in {len(known)} tiles"
        + (f" ({run.get('shares')} shares)" if run.get("shares") else "") + "\n")
    print(f"{n:,} parcels, {len(sources) - 2} sources -> {out}")


USAGE = ("prepare_national.py INDEX_DIR OUT_DIR [AREAS_DIR [--areas-if-present]] [--tsunami DIR [--tsunami-if-present]] "
         "[--liquefaction DIR [--liquefaction-if-present]] [--conservation DIR [--conservation-if-present]] "
         "[--tracks DIR [--tracks-if-present]]")


def main(argv):
    flags = {a for a in argv if a in ("--areas-if-present",) + tuple(f"--{k}-if-present" for k in HAZARDS)}
    rest, opts = [], {}
    it = iter(a for a in argv if a not in flags)
    for a in it:
        if a in tuple(f"--{k}" for k in HAZARDS):
            v = next(it, None)
            if v is None or v.startswith("--"): sys.exit(f"{a} needs a folder\n{USAGE}")
            opts[a[2:]] = v
        elif a.startswith("--"): sys.exit(f"unknown option {a}\n{USAGE}")
        else: rest.append(a)
    if len(rest) not in (2, 3) or ("--areas-if-present" in flags and len(rest) != 3): sys.exit(__doc__ + "\n" + USAGE)
    for k in HAZARDS:
        if f"--{k}-if-present" in flags and k not in opts: sys.exit(f"--{k}-if-present needs --{k} DIR\n{USAGE}")
    hazards = {k: hazard_files(k, opts.get(k), f"--{k}-if-present" in flags) for k in HAZARDS}
    prepare(rest[0], rest[1], area_files(rest[2] if len(rest) == 3 else None, "--areas-if-present" in flags), hazards=hazards)


if __name__ == "__main__":
    main(sys.argv[1:])
