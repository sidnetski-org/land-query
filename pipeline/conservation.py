"""Public conservation land near each parcel (T-139), from DOC's Public Conservation Land layer (CC BY 4.0).

Built like tsunami.py and liquefaction.py: fetch the layer monthly (keep_last.py keeps last month's where a read fails,
is malformed or shrinks under half), then place every parcel of the national index in a join file.

DOC's Type, read as a national class (an unknown Type makes the read malformed: last month's is kept):
  NATIONAL_PARK National park, CONSERVATION_AREA Conservation area, RESERVE Reserve, MARGINAL_STRIP Marginal strip,
  WILDLIFE_AREA Wildlife area.
Records: one whose End_Date has passed (at the fetch) is dropped and counted. One whose Start_Date is still to come is
kept (DOC lists it as public conservation land now) and its note says "in DOC's record from" that date.

Per parcel (every parcel of the index; the layer covers the whole country):
  cons_type     class of the nearest public conservation land; "None within 5 km" past the cap. Where several lands
                touch the parcel: the one covering most of it; where none covers any of it (they only touch), a marginal
                strip first (public access along the water), then CLASSES order
  cons_dist_m   metres from the parcel's boundary to that land: 0 where they touch or overlap (within TOUCH m: DOC's
                outlines are read generalised to 1 m and do not sit exactly on LINZ's boundaries); empty over CAP
  cons_name     DOC's Name of that land
  cons_pct      share of the parcel that is public conservation land (any record; slivers under 1 m wide, boundary
                noise, do not count); 0 where none
  cons_strip_m  metres to the nearest marginal strip (0: touches one), empty over CAP; a search condition, unlike the note
  cons_note     the land(s): DOC's Name, Type, legislation and section (and purpose), every land touching the parcel
                (marginal strips said so), the distance; the layer's edit date and fetch date, the credit and
                "indicative boundaries; check with DOC and the title"
  cons_note_map the map's side panel only (the query services keep cons_note): the same land(s), short. Touching: up to
                MAP_MOST lands as "Name (class), share" or "Name (class), touches", "and N more", then "Touches a
                marginal strip (Name): public access along the water"; nearest within CAP: "Name (class), N m"; past
                CAP: empty (the class says it). The fixed sentences (DOC's edit and fetch dates, the credit, the caveat,
                what a marginal strip is) go once on the page (page_note, from build.json's record), not per parcel:
                1.7 GB of side-panel data would grow by about 0.9 GB with the full note (5 Dec)

Usage:
  conservation.py fetch OUT_DIR          # the layer -> OUT_DIR/lands.parquet + OUT_DIR/lands.json; a read that fails,
                                         # is malformed or shrinks under half keeps OUT_DIR's previous lands, marked stale
  conservation.py build INDEX OUT_DIR    # INDEX: the national index.parquet -> OUT_DIR/parcel_conservation.parquet
"""
import datetime, json, os, sys, time
import numpy as np, pandas as pd, shapely
from shapely import STRtree
from shapely.geometry import shape

# DOC's Type -> the national class; the order is the map's legend order
TYPES = {"NATIONAL_PARK": "National park", "CONSERVATION_AREA": "Conservation area", "RESERVE": "Reserve",
         "MARGINAL_STRIP": "Marginal strip", "WILDLIFE_AREA": "Wildlife area"}
CLASSES = list(TYPES.values())
STRIP = "Marginal strip"
NONE = "None within 5 km"
CAP = 5000.0       # metres: farther than this, no land is named (cons_dist_m empty, cons_type NONE)
TOUCH = 1.0        # metres: a parcel this close counts as touching (distance 0)
SLIVER = 0.5       # metres: overlap pieces thinner than 2 x SLIVER are boundary noise, not land in the parcel
MAX_VERTICES = 256  # DOC's outlines are cut into pieces of at most this many points, so a nearest search near a national
                    # park does not walk its whole outline (Fiordland has 77,000 points)
CHUNK = 200_000    # parcels read and placed at a time (memory)
CAVEAT = "Indicative boundaries; check with DOC and the title"
MAP_MOST = 3       # lands named in the map's short note (the rest: "and N more")
STRIP_SHORT = "public access along the water"   # the map's short marginal-strip line; the page says what one is
LICENCE_TEXT = "Creative Commons Attribution 4.0 International"   # in the layer's description, checked at each fetch
STRIP_TEXT = ("land along a river, lake or the sea kept for conservation and public access (Conservation Act 1987, "
              "Part 4A)")
SOURCE = dict(source="Department of Conservation",
              url="https://services1.arcgis.com/3JjYDyG3oajxU6HO/ArcGIS/rest/services/DOC_Public_Conservation_Land/FeatureServer/0",
              licence="CC BY 4.0 (Department of Conservation)",
              credit="Contains DOC Public Conservation Land data from the Department of Conservation, licensed CC BY 4.0",
              note="DOC Public Conservation Land")
FIELDS = ["NaPALIS_ID", "Type", "Name", "Legislation", "Section", "Start_Date", "End_Date"]


def nz_date(ms):
    """An ArcGIS date (ms since 1970, UTC) as the New Zealand calendar date."""
    from zoneinfo import ZoneInfo
    return datetime.datetime.fromtimestamp(ms / 1000, ZoneInfo("Pacific/Auckland")).date().isoformat()


def ms_of(iso):
    """An ISO UTC time (provenance.utc_now) as ms since 1970."""
    return datetime.datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1000


def features_to_lands(feats, now):
    """GeoJSON features of the layer -> (lands, counts). lands: [dict(id, cls, doc_type, name, act, section, purpose,
    start, geom)]; counts: ended (dropped), not_yet (kept, start to come), empty (no shape). Raises on an unknown Type or
    a missing field (a malformed or changed layer)."""
    import hazards
    now_ms = ms_of(now); lands = []; counts = dict(ended=0, not_yet=0, empty=0)
    for f in feats:
        p = f.get("properties") or {}
        for k in FIELDS:
            if k not in p: raise RuntimeError(f"field {k!r} not in the layer (fields: {sorted(p)})")
        t = p["Type"]
        if t not in TYPES: raise RuntimeError(f"DOC Type {t!r} is not one of {sorted(TYPES)}")
        if p["End_Date"] is not None and p["End_Date"] < now_ms: counts["ended"] += 1; continue
        g = hazards.polygonal(shape(f["geometry"]), p.get("Shape__Area")) if f.get("geometry") else None
        if g is None: counts["empty"] += 1; continue
        start = p["Start_Date"]
        if start is not None and start > now_ms: counts["not_yet"] += 1
        lands.append(dict(id=p["NaPALIS_ID"], cls=TYPES[t], doc_type=t, name=str(p["Name"] or "").strip() or None,
                          act=p["Legislation"], section=p["Section"],
                          purpose=p.get("Local_Purpose") or p.get("Government_Purpose"),
                          start=nz_date(start) if start is not None and start > now_ms else None, geom=g))
    return lands, counts


def read_source(s, now):
    """The layer from DOC's server (paged ArcGIS query, outSR 2193, generalised to 1 m): (lands, counts, edited)."""
    import arcgis
    info = arcgis._get(s["url"], {"f": "json"}, 60)
    if info.get("geometryType") != "esriGeometryPolygon": raise RuntimeError(f"{s['url']} is a {info.get('geometryType')} layer, not areas")
    if LICENCE_TEXT not in (info.get("description") or ""): raise RuntimeError("the layer's description no longer states CC BY 4.0")
    feats = arcgis.query_all(s["url"], dict(where="1=1", outFields="*", outSR=2193, maxAllowableOffset=1), page_size=200)
    lands, counts = features_to_lands(feats, now)
    edited = (info.get("editingInfo") or {}).get("lastEditDate") or (info.get("editingInfo") or {}).get("dataLastEditDate")
    return lands, counts, nz_date(edited) if edited else None


COLS = ["id", "cls", "doc_type", "name", "act", "section", "purpose", "start"]


def previous(out):
    """Last month's lands and record from OUT; empty where there are none."""
    lp, jp = os.path.join(out, "lands.parquet"), os.path.join(out, "lands.json")
    if not (os.path.exists(lp) and os.path.exists(jp)): return [], {}
    meta = json.load(open(jp)); a = pd.read_parquet(lp)
    check_files(a, meta)
    return lands_of(a), meta


def lands_of(a):
    nul = lambda v: None if v is None or (isinstance(v, float) and v != v) else v
    gs = shapely.from_wkb(a["wkb"].to_numpy())
    return [dict({c: nul(v) for c, v in zip(COLS, r)}, geom=g) for r, g in zip(a[COLS].itertuples(index=False), gs)]


def check_files(a, meta):
    """lands.parquet and lands.json must come from the same fetch: their counts agree."""
    want = {k: m["areas"] for k, m in meta.items() if not m.get("failed")}
    have = {k: len(a) for k in want} if len(a) else {}
    if have != want: raise RuntimeError(f"lands.parquet ({len(a)} lands) and lands.json ({want}) are not from the same fetch")


def write_json(obj, path):
    with open(path, "w") as f: json.dump(obj, f, indent=1)


def fetch(out, source=SOURCE, read=read_source, now=None):
    """The layer to OUT/lands.parquet and OUT/lands.json ({source: record}). A read that fails, is not an area layer,
    no longer states CC BY 4.0, yields no lands, has an unknown Type, or has shrunk under half of last month's
    (keep_last.SHRINK, count or area) keeps last month's from OUT, recorded as stale (since when, why), so each note
    says "as of" its date; with none to keep it fails and nothing is written. Both files are replaced together."""
    import keep_last
    from provenance import utc_now
    now = now or utc_now()
    old, prev_meta = previous(out)
    k = source["source"]; t0 = time.time()
    try:
        lands, counts, edited = read(source, now)
        why = keep_last.shrunk([x["geom"] for x in lands], [x["geom"] for x in old])
        if why: raise RuntimeError(why)
    except Exception as e:
        rec = keep_last.kept(source, prev_meta.get(k), e, now, "areas") if old else None
        if rec is None: raise RuntimeError(f"no public conservation land could be read: {str(e)[:300]}")
        lands, meta = old, {k: rec}
        print(k, "KEPT last month's", len(old), "lands:", str(e)[:200], flush=True)
    else:
        meta = {k: dict(source, fetched=now, edited=edited, areas=len(lands),
                        classes={c: sum(1 for x in lands if x["cls"] == c) for c in CLASSES}, **counts,
                        seconds=round(time.time() - t0))}
        print(k, len(lands), "lands", meta[k]["classes"], counts, flush=True)
    df = pd.DataFrame({c: [x[c] for x in lands] for c in COLS})
    df["wkb"] = [shapely.to_wkb(x["geom"]) for x in lands]
    os.makedirs(out, exist_ok=True)
    keep_last.replace_together([
        (os.path.join(out, "lands.parquet"), lambda p: df.to_parquet(p, compression="zstd")),
        (os.path.join(out, "lands.json"), lambda p: write_json(meta, p))])
    return meta


# ---- placing parcels ----

def pieces(geoms, max_vertices=MAX_VERTICES):
    """Each outline cut into pieces of at most max_vertices points (halving its box along the longer side):
    (piece geometries, the land each came from). The pieces of a land cover it exactly, so distances and overlaps
    are the same as to the whole."""
    out, owner = [], []
    def cut(g, i):
        if g.is_empty: return
        if shapely.get_num_coordinates(g) <= max_vertices: out.append(g); owner.append(i); return
        x0, y0, x1, y1 = g.bounds
        halves = ([(x0, y0, (x0 + x1) / 2, y1), ((x0 + x1) / 2, y0, x1, y1)] if x1 - x0 >= y1 - y0
                  else [(x0, y0, x1, (y0 + y1) / 2), (x0, (y0 + y1) / 2, x1, y1)])
        for b in halves:
            h = shapely.clip_by_rect(g, *b)
            if not h.is_valid: h = shapely.make_valid(h)
            h = shapely.union_all([q for q in shapely.get_parts(h) if q.geom_type in ("Polygon", "MultiPolygon")])
            cut(h, i)
    for i, g in enumerate(geoms): cut(g, i)
    return np.array(out, dtype=object), np.array(owner, dtype=np.int64)


def solid(p):
    """Area of p without the pieces thinner than 2 x SLIVER (boundary noise between DOC's and LINZ's outlines)."""
    if p.is_empty: return 0.0
    return float(sum(q.area for q in shapely.get_parts(p) if q.area > 0 and not q.buffer(-SLIVER, quad_segs=2).is_empty))


class Lands:
    """The lands as pieces in two trees (all, and marginal strips alone), for placing parcels."""
    def __init__(self, lands):
        self.lands = lands
        self.geom, self.owner = pieces([x["geom"] for x in lands])
        self.tree = STRtree(self.geom)
        strip = np.array([lands[i]["cls"] == STRIP for i in self.owner], dtype=bool)
        self.s_geom, self.s_owner = self.geom[strip], self.owner[strip]
        self.s_tree = STRtree(self.s_geom) if len(self.s_geom) else None
        self.rank = {c: n for n, c in enumerate([STRIP] + [c for c in CLASSES if c != STRIP])}   # touching-only order


def nearest(tree, owner, geoms, todo):
    """{parcel index: (distance, [land indices at that distance])} for parcels todo not touching, within CAP."""
    got = {}
    if tree is None or not len(todo): return got
    (pi, qi), dist = tree.query_nearest(geoms[todo], max_distance=CAP, return_distance=True, all_matches=True)
    for a, b, d in zip(pi.tolist(), qi.tolist(), dist.tolist()):
        i = int(todo[a]); l = int(owner[b])
        if i not in got or d < got[i][0] - 1e-9: got[i] = (d, [l])
        elif abs(d - got[i][0]) <= 1e-9 and l not in got[i][1]: got[i][1].append(l)
    return got


def place(geoms, L, overlap):
    """Per parcel: dict(dist, land, pct, strip, touching={land: share}, near=[lands at that distance]) or dict(dist=None)
    beyond CAP. geoms: parcel geometries (numpy array); L: Lands."""
    geoms = np.asarray(geoms, dtype=object)
    ok = np.array([g is not None and not g.is_empty and g.area > 0 for g in geoms], dtype=bool)
    idx = np.flatnonzero(ok)
    res = [dict(dist=None, land=None, pct=None, strip=None, touching={}, near=[]) for _ in geoms]
    # touching (within TOUCH m): overlaps per land, the share of the parcel in any land
    touch = {}
    if len(idx):
        pi, qi = L.tree.query(geoms[idx], predicate="dwithin", distance=TOUCH)
        for a, b in zip(pi.tolist(), qi.tolist()): touch.setdefault(int(idx[a]), []).append(int(b))
    for i, qs in touch.items():
        g = geoms[i]; by_land = {}; parts = []
        for q in qs:
            p = overlap(g, L.geom[q])
            l = int(L.owner[q]); by_land.setdefault(l, [])
            if not p.is_empty and p.area > 0: by_land[l].append(p); parts.append(p)
        share = {l: (solid(shapely.union_all(ps)) if len(ps) > 1 else solid(ps[0])) if ps else 0.0 for l, ps in by_land.items()}
        a = solid(shapely.union_all(parts)) if len(parts) > 1 else solid(parts[0]) if parts else 0.0
        best = max(share, key=lambda l: (share[l], -L.rank[L.lands[l]["cls"]], -l))
        if share[best] <= 0: best = min(share, key=lambda l: (L.rank[L.lands[l]["cls"]], l))
        res[i].update(dist=0.0, land=best, pct=round(min(100.0, 100.0 * a / g.area), 1),
                      touching={l: round(min(100.0, 100.0 * s / g.area), 1) for l, s in share.items()})
    rest = np.array([i for i in idx if i not in touch], dtype=np.int64)
    for i, (d, ls) in nearest(L.tree, L.owner, geoms, rest).items():
        ls = sorted(ls, key=lambda l: (L.rank[L.lands[l]["cls"]], l))
        res[i].update(dist=float(max(1.0, round(d))), land=ls[0], pct=0.0, near=ls)
    for i in rest.tolist():
        if res[i]["dist"] is None: res[i]["pct"] = 0.0
    # the nearest marginal strip: touching ones first, the rest by distance
    s_touch = set()
    if L.s_tree is not None and len(idx):
        pi, _ = L.s_tree.query(geoms[idx], predicate="dwithin", distance=TOUCH)
        s_touch = {int(idx[a]) for a in pi.tolist()}
    for i in s_touch: res[i]["strip"] = 0.0
    s_rest = np.array([i for i in idx if i not in s_touch], dtype=np.int64)
    for i, (d, _) in nearest(L.s_tree, L.s_owner, geoms, s_rest).items(): res[i]["strip"] = float(max(1.0, round(d)))
    return res


def describe(x):
    """One land in DOC's words: its Name (class; DOC: Type, legislation section[, purpose])."""
    doc = ", ".join(v for v in [x["doc_type"], " ".join(v for v in [x["act"], x["section"]] if v), x["purpose"]] if v)
    s = f'{x["name"] or "unnamed"} ({x["cls"]}; DOC: {doc})'
    return s + (f' (in DOC\'s record from {x["start"]})' if x.get("start") else "")


def source_text(m):
    """DOC's layer, its edit date and when it was fetched (or "as of" for lands kept from an earlier month)."""
    import keep_last
    stale = keep_last.as_of_text(m)
    when = stale if stale else f'fetched {m["fetched"][:10]}'
    return f'{m["note"]} (layer last edited {m["edited"]}), {when}' if m.get("edited") else f'{m["note"]}, {when}'


def page_note(m):
    """The fixed sentences, once on the map's page (meta.json; the legend and the side panel's group): source and
    dates, credit, caveat and what a marginal strip is. m: the lands' record (build.json "lands", as lands.json held it
    when the parcels were placed)."""
    return f'{source_text(m)}. {m["credit"]}. {CAVEAT}. A marginal strip is {STRIP_TEXT}.'


def short(x):
    """One land for the map: Name (class), with DOC's start date where it is still to come."""
    return f'{x["name"] or "unnamed"} ({x["cls"]}' + (f', in DOC\'s record from {x["start"]})' if x.get("start") else ")")


def note_map(r, lands, most=MAP_MOST):
    """The map's side panel words for a parcel (see the module's cons_note_map); None past CAP or without a shape."""
    if r["dist"] is None: return None
    if r["dist"] == 0:
        t = sorted(r["touching"].items(), key=lambda kv: (-kv[1], kv[0] != r["land"], kv[0]))
        s = "; ".join(f'{short(lands[l])}, {p:g}%' if p > 0 else f'{short(lands[l])}, touches' for l, p in t[:most])
        if len(t) > most: s += f"; and {len(t) - most} more"
        strips = list(dict.fromkeys(lands[l]["name"] or "unnamed" for l, _ in t if lands[l]["cls"] == STRIP))
        if strips:
            s += (f'. Touches a marginal strip ({", ".join(strips[:most])}' + (f" and {len(strips) - most} more" if len(strips) > most else "")
                  + f"): {STRIP_SHORT}")
        return s
    return f'{short(lands[r["land"]])}, {r["dist"]:,.0f} m'


def note_text(r, lands, m, most=5):
    """The query services' words for a parcel: the land(s), DOC's record, edit and fetch date, credit and caveat."""
    src = source_text(m)
    if r["dist"] is None:
        s = f"No public conservation land within {CAP / 1000:g} km. "
    elif r["dist"] == 0:
        t = sorted(r["touching"].items(), key=lambda kv: (-kv[1], kv[0] != r["land"], kv[0]))
        shown = [f'{describe(lands[l])}, {p:g}% of the parcel' if p > 0 else f'{describe(lands[l])}, touches the boundary' for l, p in t[:most]]
        s = "Public conservation land at the parcel: " + "; ".join(shown) + (f"; and {len(t) - most} more" if len(t) > most else "") + ". "
        strips = [lands[l]["name"] or "unnamed" for l, _ in t if lands[l]["cls"] == STRIP]
        if strips: s += f'Touches a marginal strip ({", ".join(strips[:most])}): {STRIP_TEXT}. '
    else:
        s = f'Nearest public conservation land: {describe(lands[r["land"]])}, {r["dist"]:,.0f} m away. '
        if lands[r["land"]]["cls"] == STRIP: s += f"A marginal strip is {STRIP_TEXT}. "
    return s + f'{src}. {m["credit"]}. {CAVEAT}.'


def columns(res, lands, m):
    """The join file's columns (without parcel_id) for placed parcels."""
    return dict(cons_type=[lands[r["land"]]["cls"] if r["land"] is not None else (NONE if r["pct"] is not None else None) for r in res],
                cons_dist_m=[r["dist"] for r in res],
                cons_name=[lands[r["land"]]["name"] if r["land"] is not None else None for r in res],
                cons_pct=[r["pct"] for r in res],
                cons_strip_m=[r["strip"] for r in res],
                cons_note=[note_text(r, lands, m) if r["pct"] is not None else None for r in res],
                cons_note_map=[note_map(r, lands) if r["pct"] is not None else None for r in res])


def build(index, out, chunk=CHUNK):
    import duckdb, keep_last, resource
    from national_index import overlap
    meta = json.load(open(os.path.join(out, "lands.json")))
    a = pd.read_parquet(os.path.join(out, "lands.parquet"))
    check_files(a, meta)   # never build from a lands file and a record of different fetches
    (k, m), = [(k, m) for k, m in meta.items() if not m.get("failed")]
    lands = lands_of(a); del a
    t0 = time.time(); L = Lands(lands)
    print(f"{len(lands)} lands in {len(L.geom)} pieces ({time.time() - t0:.0f} s)", flush=True)
    con = duckdb.connect()
    # read in the file's order (sorting 2.5M outlines costs memory), sorted by parcel_id once placed
    reader = con.sql(f"SELECT parcel_id, geometry_wkb FROM '{index}'").to_arrow_reader(chunk)
    parts, n = [], 0
    for batch in reader:
        ids = batch.column("parcel_id").to_numpy()
        wkb = batch.column("geometry_wkb").to_pylist()
        geoms = shapely.from_wkb(np.array([bytes(b) if b is not None else None for b in wkb], dtype=object))
        res = place(geoms, L, overlap)
        parts.append(pd.DataFrame(dict(parcel_id=ids, **columns(res, lands, m))))
        n += len(ids); print(f"{n:,} parcels placed ({time.time() - t0:.0f} s)", flush=True)
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(dict(parcel_id=[], **columns([], lands, m)))
    df = df.sort_values("parcel_id", kind="stable").reset_index(drop=True)
    for c in ("cons_dist_m", "cons_pct", "cons_strip_m"): df[c] = df[c].astype("float64")
    counts = {k: dict(parcels=len(df), **{c: int((df["cons_type"] == c).sum()) for c in CLASSES + [NONE]},
                  touching=int((df["cons_dist_m"] == 0).sum()), half_or_more=int((df["cons_pct"] >= 50).sum()),
                  touching_strip=int((df["cons_strip_m"] == 0).sum()), no_shape=int(df["cons_type"].isna().sum()))}   # per source, as tsunami's
    stale = {k: dict(as_of=m["fetched"][:10], **m["stale"])} if m.get("stale") else {}
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024   # GB (Linux: kB)
    keep_last.replace_together([
        (os.path.join(out, "parcel_conservation.parquet"), lambda p: df.to_parquet(p, compression="zstd")),
        (os.path.join(out, "build.json"), lambda p: write_json(dict(counts=counts, stale=stale, lands=m, seconds=round(time.time() - t0),
            peak_gb=round(peak, 2), **keep_last.placed_record(index, os.path.join(out, "parcel_conservation.parquet.tmp"), meta, len(df))), p))])
    print(json.dumps(counts, indent=1), f"\n{time.time() - t0:.0f} s, peak {peak:.2f} GB")
    if stale: print("STALE (kept from an earlier month):", json.dumps(stale, indent=1))
    return df


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if sys.argv[1] == "fetch": fetch(sys.argv[2])
    elif sys.argv[1] == "build": build(sys.argv[2], sys.argv[3])
    else: sys.exit(__doc__)
