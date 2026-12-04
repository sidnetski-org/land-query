"""DOC tracks near each parcel (T-139, the tracks half of "conservation land and tracks"), from DOC's Tracks layer
(DOC_Tracks_Open_Data, CC BY 4.0). Never the older DOC_Tracks_EAM item, titled "Deprecated Dataset".

Built like conservation.py: fetch the layer monthly (keep_last.py keeps last month's where a read fails, is malformed or
shrinks under half), then place every parcel of the national index in a join file of its own.

DOC's SubObjectType, read as a class (legend order: DOC's grading, easiest first, then cycle tracks):
  Short Walk Short walk; Short Walk (disabled) "Short walk, easy access (wheelchair)" (DOC's term for its wheelchair-
  accessible short walks: its web category says "Easy access (wheelchair)"; never "closed" or "disabled"); Walking Track
  Walking track; Great Walk Great Walk; Easy Tramping Track Easy tramping track; Tramping Track Tramping track; Route
  Route; Cycle Track Cycle track (9 in Dec 2026: Old Coach Road sections and a mountain bike track, visitor tracks).
  Only tracks whose DOC USER_STATUS is OPEN (SYSTEM_STATUS not INAC) are placed; CLSD, REMD, INIT or none: left out,
  counted (not_open). OPEN is DOC's asset record, not a promise the track is open today.
  Pavement is left out and counted: 10 paved paths at DOC visitor centres and villages ("School Path", "DOC Admin Path",
  "YHA Path"), footpaths rather than visitor tracks; naming one a parcel's nearest DOC track would mislead.
  An empty SubObjectType (4 records in Dec 2026, also without a name) takes the type DOC's SubObjectTypeKey names (each
  of the 4 has one: TRAVI-WATR, -ESTR, -TRTR); a record with neither is left out and counted. Any other type, key or
  ObjectType (not "Track Visitor") makes the read malformed: last month's is kept.
There is no open/closed field: GISStatusStr ("To be Actioned") is an asset-workflow value. Nothing here says a track is
open; the words are "DOC's asset record, not track status: check doc.govt.nz before going".

Per parcel (every parcel of the index; the layer covers the whole country):
  track_type     class of the nearest DOC track; "None within 5 km" past the cap. Several at the same distance (or
                 several at the parcel): the first in CLASSES order, then DOC's OBJECTID
  track_dist_m   metres in a straight line from the parcel's boundary to that track's line, never a walking distance: 0
                 where a track crosses the parcel or passes within TOUCH m of its boundary (DOC's lines are drawn at
                 track scale, read generalised to 1 m); empty over CAP
  track_name     DOC's name of that track (TechObjectName: an asset name, often abbreviated, e.g. "Tk"); empty if none
  track_note     the query services' words: the track(s), DOC's type and asset id, the distance; the layer's edit date,
                 when it was acquired (fetched) and that it may now be out of date, the credit and the caveat
  track_note_map the map's side panel only: "Name (class), N m", or at the parcel up to MAP_MOST tracks "Name (class),
                 at the parcel" and "and N more"; past CAP empty (the class says it). The fixed sentences (dates, "may
                 now be out of date", credit, caveat) go once on the page (page_note, from build.json's record)

Usage:
  tracks.py fetch OUT_DIR          # the layer -> OUT_DIR/tracks.parquet + OUT_DIR/tracks.json; a read that fails, is
                                   # malformed or shrinks under half keeps OUT_DIR's previous tracks, marked stale
  tracks.py build INDEX OUT_DIR    # INDEX: the national index.parquet -> OUT_DIR/parcel_tracks.parquet + build.json
"""
import json, os, sys, time
import numpy as np, pandas as pd, shapely
from shapely import STRtree
from shapely.geometry import shape
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from conservation import nz_date, write_json, CAP, NONE

# DOC's SubObjectType -> class; the order is the legend's (and the tie order)
TYPES = {"Short Walk": "Short walk", "Short Walk (disabled)": "Short walk, easy access (wheelchair)",
         "Walking Track": "Walking track", "Great Walk": "Great Walk", "Easy Tramping Track": "Easy tramping track",
         "Tramping Track": "Tramping track", "Route": "Route", "Cycle Track": "Cycle track"}
CLASSES = list(TYPES.values())
LEFT_OUT = {"Pavement"}   # paved paths at visitor centres and villages: counted, not placed
# DOC's SubObjectTypeKey -> SubObjectType, for a record whose SubObjectType is empty (as the layer pairs them)
KEYS = {"TRAVI-SHWA": "Short Walk", "TRAVI-SHWD": "Short Walk (disabled)", "TRAVI-WATR": "Walking Track",
        "TRAVI-GRWA": "Great Walk", "TRAVI-ESTR": "Easy Tramping Track", "TRAVI-TRTR": "Tramping Track",
        "TRAVI-ROUT": "Route", "TRAVI-CYCL": "Cycle Track", "TRAVI-PAVE": "Pavement"}
OBJECT_TYPES = {"Track Visitor", None}
# DOC's record status, in the CharName/CharValue pairs (found by name, never by position): only a track whose
# USER_STATUS is OPEN, and whose SYSTEM_STATUS is not INAC (inactive), is placed. CLSD, REMD, INIT and any other value,
# or none, are left out and counted (chief of staff, 5 Dec: naming a closed or removed track as a parcel's nearest would
# mislead). OPEN is DOC's asset record, not a promise the track is open today: the caveat stays.
PLACED_STATUS = "OPEN"


def status_of(p, name):
    """The value DOC pairs with CharName<i> == name, or None."""
    for i in range(1, 21):
        if p.get(f"CharName{i}") == name: return p.get(f"CharValue{i}")
    return None
TOUCH = 3.0        # metres: a track this close to the parcel's boundary is at the parcel (distance 0)
MAX_VERTICES = 256  # long track lines are cut into runs of at most this many points for the nearest search
CHUNK = 200_000    # parcels read and placed at a time (memory)
MAP_MOST = 3       # tracks named in the map's short note at the parcel (the rest: "and N more")
CAVEAT = "DOC's asset record, not track status: check doc.govt.nz before going"
PAGE_EXTRA = ("Distances are straight lines to DOC's mapped track line, not walking distances; track names are DOC's "
              "asset names, often abbreviated")
LICENCE_TEXT = "Creative Commons Attribution 4.0 International"   # in the item's licenseInfo, checked at each fetch
ITEM = "https://www.arcgis.com/sharing/rest/content/items/8de802e1239c4906947c3b4b8a98c1e3"
SOURCE = dict(source="Department of Conservation",
              url="https://services1.arcgis.com/3JjYDyG3oajxU6HO/arcgis/rest/services/DOC_Tracks_Open_Data/FeatureServer/0",
              item=ITEM,
              licence="CC BY 4.0 (Department of Conservation)",
              credit="Contains DOC Tracks data from the Department of Conservation, licensed CC BY 4.0",
              note="DOC Tracks")
FIELDS = ["OBJECTID", "TechObjectName", "FlocID", "ObjectType", "SubObjectType", "SubObjectTypeKey"]
COLS = ["oid", "cls", "doc_type", "name", "floc"]


def features_to_tracks(feats):
    """GeoJSON features of the layer -> (tracks, counts). tracks: [dict(oid, cls, doc_type, name, floc, geom)] sorted
    by OBJECTID; counts: left_out (Pavement), type_from_key (empty SubObjectType, typed by its key), untyped (neither,
    left out), empty (no line). Raises on an unknown type, key or ObjectType, a missing field or a shape that is not
    a line (a malformed or changed layer)."""
    tracks = []; counts = dict(left_out=0, type_from_key=0, untyped=0, empty=0, not_open=0)
    for f in feats:
        p = f.get("properties") or {}
        for k in FIELDS:
            if k not in p: raise RuntimeError(f"field {k!r} not in the layer (fields: {sorted(p)})")
        if p["ObjectType"] not in OBJECT_TYPES: raise RuntimeError(f"DOC ObjectType {p['ObjectType']!r} is not a visitor track")
        t, key = p["SubObjectType"], p["SubObjectTypeKey"]
        if key is not None and key not in KEYS: raise RuntimeError(f"DOC SubObjectTypeKey {key!r} is not one of {sorted(KEYS)}")
        if t is None:
            if key is None: counts["untyped"] += 1; continue
            t = KEYS[key]; counts["type_from_key"] += 1
        if t not in TYPES and t not in LEFT_OUT: raise RuntimeError(f"DOC SubObjectType {t!r} is not one of {sorted(TYPES) + sorted(LEFT_OUT)}")
        if t in LEFT_OUT: counts["left_out"] += 1; continue
        if status_of(p, "USER_STATUS") != PLACED_STATUS or status_of(p, "SYSTEM_STATUS") == "INAC":
            counts["not_open"] += 1; continue
        g = shape(f["geometry"]) if f.get("geometry") else None
        if g is not None and g.geom_type not in ("LineString", "MultiLineString"):
            raise RuntimeError(f"a {g.geom_type} in a track layer (OBJECTID {p['OBJECTID']})")
        if g is None or g.is_empty or g.length <= 0: counts["empty"] += 1; continue
        tracks.append(dict(oid=int(p["OBJECTID"]), cls=TYPES[t], doc_type=t, name=str(p["TechObjectName"] or "").strip() or None,
                           floc=p["FlocID"], geom=g))
    tracks.sort(key=lambda x: x["oid"])
    return tracks, counts


def read_source(s, now, get=None, query_all=None):
    """The layer from DOC's server (paged ArcGIS query, outSR 2193, generalised to 1 m): (tracks, counts, edited).
    The licence is read from the item's record (licenseInfo), where DOC states it; the layer must be lines."""
    import arcgis
    get = get or arcgis._get; query_all = query_all or arcgis.query_all
    info = get(s["url"], {"f": "json"}, 60)
    if info.get("geometryType") != "esriGeometryPolyline": raise RuntimeError(f"{s['url']} is a {info.get('geometryType')} layer, not lines")
    item = get(s["item"], {"f": "json"}, 60)
    if "deprecated" in str(item.get("title") or "").lower(): raise RuntimeError(f"the item is titled {item.get('title')!r}")
    if LICENCE_TEXT not in (item.get("licenseInfo") or ""): raise RuntimeError("the item's licenseInfo no longer states CC BY 4.0")
    feats = query_all(s["url"], dict(where="1=1", outFields="*", outSR=2193, maxAllowableOffset=1), page_size=1000)
    tracks, counts = features_to_tracks(feats)
    e = info.get("editingInfo") or {}
    edited = e.get("lastEditDate") or e.get("dataLastEditDate")
    return tracks, counts, nz_date(edited) if edited else None


def shrunk(new, old):
    """Why a new read is not trusted against last month's (keep_last.SHRINK by count, or by total length), or None."""
    import keep_last
    why = keep_last.shrunk([x["geom"] for x in new], [x["geom"] for x in old])
    if why: return why.replace("areas", "tracks")
    a, b = sum(x["geom"].length for x in new), sum(x["geom"].length for x in old)
    if b > 0 and a < keep_last.SHRINK * b:
        return f"shrunk to {a / 1000:,.0f} km of track from {b / 1000:,.0f} km last time (under {keep_last.SHRINK:.0%})"
    return None


def previous(out):
    """Last month's tracks and record from OUT; empty where there are none."""
    tp, jp = os.path.join(out, "tracks.parquet"), os.path.join(out, "tracks.json")
    if not (os.path.exists(tp) and os.path.exists(jp)): return [], {}
    meta = json.load(open(jp)); a = pd.read_parquet(tp)
    check_files(a, meta)
    return tracks_of(a), meta


def tracks_of(a):
    nul = lambda v: None if v is None or (isinstance(v, float) and v != v) else v
    gs = shapely.from_wkb(a["wkb"].to_numpy())
    return [dict({c: nul(v) for c, v in zip(COLS, r)}, geom=g) for r, g in zip(a[COLS].itertuples(index=False), gs)]


def check_files(a, meta):
    """tracks.parquet and tracks.json must come from the same fetch: their counts agree."""
    want = {k: m["tracks"] for k, m in meta.items() if not m.get("failed")}
    have = {k: len(a) for k in want} if len(a) else {}
    if have != want: raise RuntimeError(f"tracks.parquet ({len(a)} tracks) and tracks.json ({want}) are not from the same fetch")


def fetch(out, source=SOURCE, read=read_source, now=None):
    """The layer to OUT/tracks.parquet and OUT/tracks.json ({source: record}). A read that fails, is not a line layer,
    no longer states CC BY 4.0 in the item, yields no tracks, has an unknown type, or has shrunk under half of last
    month's (count or length) keeps last month's from OUT, recorded as stale (since when, why), so the page and each
    note say "as of" its date; with none to keep it fails and nothing is written. Both files are replaced together."""
    import keep_last
    from provenance import utc_now
    now = now or utc_now()
    old, prev_meta = previous(out)
    k = source["source"]; t0 = time.time()
    try:
        tracks, counts, edited = read(source, now)
        why = shrunk(tracks, old)
        if why: raise RuntimeError(why)
    except Exception as e:
        rec = keep_last.kept(source, prev_meta.get(k), e, now, "tracks") if old else None
        if rec is None: raise RuntimeError(f"no DOC tracks could be read: {str(e)[:300]}")
        tracks, meta = old, {k: rec}
        print(k, "KEPT last month's", len(old), "tracks:", str(e)[:200], flush=True)
    else:
        meta = {k: dict(source, fetched=now, edited=edited, tracks=len(tracks),
                        km=round(sum(x["geom"].length for x in tracks) / 1000, 1),
                        classes={c: sum(1 for x in tracks if x["cls"] == c) for c in CLASSES}, **counts,
                        seconds=round(time.time() - t0))}
        print(k, len(tracks), "tracks", meta[k]["classes"], counts, flush=True)
    df = pd.DataFrame({c: [x[c] for x in tracks] for c in COLS})
    df["wkb"] = [shapely.to_wkb(x["geom"]) for x in tracks]
    os.makedirs(out, exist_ok=True)
    keep_last.replace_together([
        (os.path.join(out, "tracks.parquet"), lambda p: df.to_parquet(p, compression="zstd")),
        (os.path.join(out, "tracks.json"), lambda p: write_json(meta, p))])
    return meta


# ---- placing parcels ----

def pieces(geoms, max_vertices=MAX_VERTICES):
    """Each track's lines cut into runs of at most max_vertices points (consecutive runs share an end point, so the
    pieces cover the line exactly): (piece geometries, the track each came from)."""
    out, owner = [], []
    for i, g in enumerate(geoms):
        for part in shapely.get_parts(g):
            c = shapely.get_coordinates(part)
            if len(c) < 2: continue
            step = max_vertices - 1
            for s in range(0, len(c) - 1, step):
                out.append(shapely.linestrings(c[s:s + max_vertices])); owner.append(i)
    return np.array(out, dtype=object), np.array(owner, dtype=np.int64)


class Tracks:
    """The tracks as pieces in a tree, for placing parcels."""
    def __init__(self, tracks):
        self.tracks = tracks
        self.geom, self.owner = pieces([x["geom"] for x in tracks])
        self.tree = STRtree(self.geom)
        self.rank = {c: n for n, c in enumerate(CLASSES)}

    def order(self, ls):
        return sorted(set(ls), key=lambda t: (self.rank[self.tracks[t]["cls"]], self.tracks[t]["oid"]))


def place(geoms, T):
    """Per parcel: dict(dist, track, at=[tracks at the parcel, in order]) or dict(dist=None) beyond CAP, and
    placed=False for a parcel without a shape. geoms: parcel geometries; T: Tracks."""
    geoms = np.asarray(geoms, dtype=object)
    ok = np.array([g is not None and not g.is_empty and g.area > 0 for g in geoms], dtype=bool)
    idx = np.flatnonzero(ok)
    res = [dict(placed=bool(o), dist=None, track=None, at=[]) for o in ok]
    if not len(idx): return res
    at = {}
    pi, qi = T.tree.query(geoms[idx], predicate="dwithin", distance=TOUCH)
    for a, b in zip(pi.tolist(), qi.tolist()): at.setdefault(int(idx[a]), []).append(int(T.owner[b]))
    for i, ls in at.items():
        ls = T.order(ls); res[i].update(dist=0.0, track=ls[0], at=ls)
    rest = np.array([i for i in idx.tolist() if i not in at], dtype=np.int64)
    if len(rest):
        (pi, qi), dist = T.tree.query_nearest(geoms[rest], max_distance=CAP, return_distance=True, all_matches=True)
        got = {}
        for a, b, d in zip(pi.tolist(), qi.tolist(), dist.tolist()):
            i = int(rest[a]); t = int(T.owner[b])
            if i not in got or d < got[i][0] - 1e-9: got[i] = (d, [t])
            elif abs(d - got[i][0]) <= 1e-9: got[i][1].append(t)
        for i, (d, ls) in got.items(): res[i].update(dist=float(round(d)), track=T.order(ls)[0])
    return res


def short(x):
    """One track for the map: Name (class)."""
    return f'{x["name"] or "unnamed"} ({x["cls"]})'


def describe(x):
    """One track in DOC's words: Name (class; DOC: SubObjectType, asset FlocID)."""
    doc = ", ".join(v for v in [x["doc_type"], f'asset {x["floc"]}' if x.get("floc") else None] if v)
    return f'{x["name"] or "unnamed"} ({x["cls"]}; DOC: {doc})'


def source_text(m):
    """DOC's layer, its edit date, when it was acquired (or "as of" for tracks kept from an earlier month), and that
    it may now be out of date (the licence asks for both)."""
    import keep_last
    stale = keep_last.as_of_text(m)
    when = stale if stale else f'acquired from DOC on {m["fetched"][:10]}'
    head = f'{m["note"]} (layer last edited {m["edited"]})' if m.get("edited") else m["note"]
    return f"{head}, {when}; it may now be out of date"


def page_note(m):
    """The fixed sentences, once on the map's page (meta.json group_notes): source, dates and "may now be out of date",
    credit, caveat, what the distance is. m: the tracks' record (build.json "tracks", as tracks.json held it when the
    parcels were placed)."""
    return f'{source_text(m)}. {m["credit"]}. {CAVEAT}. {PAGE_EXTRA}.'


def note_map(r, tracks, most=MAP_MOST):
    """The map's side panel words for a parcel (see the module's track_note_map); None past CAP or without a shape."""
    if r["dist"] is None: return None
    if r["dist"] == 0:
        s = "; ".join(f"{short(tracks[t])}, at the parcel" for t in r["at"][:most])
        return s + (f"; and {len(r['at']) - most} more" if len(r["at"]) > most else "")
    return f'{short(tracks[r["track"]])}, {r["dist"]:,.0f} m'


def note_text(r, tracks, m, most=5):
    """The query services' words for a parcel: the track(s), DOC's record, the dates, credit and caveat."""
    if r["dist"] is None:
        s = f"No DOC track within {CAP / 1000:g} km (straight line). "
    elif r["dist"] == 0:
        s = (f"DOC track at the parcel (crossing it or within {TOUCH:g} m of its boundary): "
             + "; ".join(describe(tracks[t]) for t in r["at"][:most])
             + (f"; and {len(r['at']) - most} more" if len(r["at"]) > most else "") + ". ")
    else:
        s = f'Nearest DOC track: {describe(tracks[r["track"]])}, {r["dist"]:,.0f} m away in a straight line (not a walking distance). '
    return s + f'{source_text(m)}. {m["credit"]}. {CAVEAT}.'


def columns(res, tracks, m):
    """The join file's columns (without parcel_id) for placed parcels."""
    return dict(track_type=[tracks[r["track"]]["cls"] if r["track"] is not None else (NONE if r["placed"] else None) for r in res],
                track_dist_m=[r["dist"] for r in res],
                track_name=[tracks[r["track"]]["name"] if r["track"] is not None else None for r in res],
                track_note=[note_text(r, tracks, m) if r["placed"] else None for r in res],
                track_note_map=[note_map(r, tracks) if r["placed"] else None for r in res])


def build(index, out, chunk=CHUNK):
    import duckdb, keep_last, resource
    meta = json.load(open(os.path.join(out, "tracks.json")))
    a = pd.read_parquet(os.path.join(out, "tracks.parquet"))
    check_files(a, meta)   # never build from a tracks file and a record of different fetches
    (k, m), = [(k, m) for k, m in meta.items() if not m.get("failed")]
    tracks = tracks_of(a); del a
    t0 = time.time(); T = Tracks(tracks)
    print(f"{len(tracks)} tracks in {len(T.geom)} pieces ({time.time() - t0:.0f} s)", flush=True)
    con = duckdb.connect()
    reader = con.sql(f"SELECT parcel_id, geometry_wkb FROM '{index}'").to_arrow_reader(chunk)
    parts, n = [], 0
    for batch in reader:
        ids = batch.column("parcel_id").to_numpy()
        wkb = batch.column("geometry_wkb").to_pylist()
        geoms = shapely.from_wkb(np.array([bytes(b) if b is not None else None for b in wkb], dtype=object))
        parts.append(pd.DataFrame(dict(parcel_id=ids, **columns(place(geoms, T), tracks, m))))
        n += len(ids); print(f"{n:,} parcels placed ({time.time() - t0:.0f} s)", flush=True)
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(dict(parcel_id=[], **columns([], tracks, m)))
    df = df.sort_values("parcel_id", kind="stable").reset_index(drop=True)
    df["track_dist_m"] = df["track_dist_m"].astype("float64")
    counts = {k: dict(parcels=len(df), **{c: int((df["track_type"] == c).sum()) for c in CLASSES + [NONE]},
                      at_parcel=int((df["track_dist_m"] == 0).sum()), within_1km=int((df["track_dist_m"] <= 1000).sum()),
                      no_shape=int(df["track_type"].isna().sum()))}
    stale = {k: dict(as_of=m["fetched"][:10], **m["stale"])} if m.get("stale") else {}
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024 / 1024   # GB (Linux: kB)
    pf = os.path.join(out, "parcel_tracks.parquet")
    keep_last.replace_together([
        (pf, lambda p: df.to_parquet(p, compression="zstd")),
        (os.path.join(out, "build.json"), lambda p: write_json(dict(counts=counts, stale=stale, tracks=m, seconds=round(time.time() - t0),
            peak_gb=round(peak, 2), **keep_last.placed_record(index, pf + ".tmp", meta, len(df))), p))])
    print(json.dumps(counts, indent=1), f"\n{time.time() - t0:.0f} s, peak {peak:.2f} GB")
    if stale: print("STALE (kept from an earlier month):", json.dumps(stale, indent=1))
    return df


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "fetch": fetch(sys.argv[2])
    elif len(sys.argv) == 4 and sys.argv[1] == "build": build(sys.argv[2], sys.argv[3])
    else: sys.exit(__doc__)
