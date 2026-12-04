"""Tsunami evacuation zones per parcel (T-134): design in docs/proposals/2026-12-04-tsunami-zones.md.

Regions that publish their zones under an open licence (CC BY on the dataset; council survey of 4 Dec). Zones follow
NEMA's scheme: Red (shore and most likely), Orange, Yellow (largest, rarest); Christchurch publishes one Blue zone.
Per parcel of a covered district:
  tsunami_zone      the most severe zone covering at least 10% of the parcel (or 1,000 m2 of it), or "Outside" (the
                    region maps zones and none covers that much); parcels of districts with no open zones are not in the file (empty on the map)
  tsunami_zone_pct  share of the parcel inside any zone
  tsunami_zone_note the region's zones and source, for the side panel
Only the parcel's own district's source counts.

Usage:
  tsunami.py fetch OUT_DIR             # the zones -> OUT_DIR/zones.parquet + OUT_DIR/zones.json (sources, licences, counts);
                                       # a source that fails or shrinks keeps OUT_DIR's previous zones, marked stale (keep_last.py)
  tsunami.py build INDEX OUT_DIR       # INDEX: the national index.parquet -> OUT_DIR/parcel_tsunami.parquet
"""
import json, os, sys, time
import numpy as np, pandas as pd, shapely
from shapely import STRtree
from shapely.geometry import shape

ORDER = ["Red", "Orange", "Yellow", "Blue"]   # most severe first; Blue (Christchurch) is a one-zone scheme of its own
NONE = "Outside"
MIN_SHARE, MIN_AREA = 0.10, 1000.0   # a zone names the parcel when it covers 10% of it, or 1,000 m2 of a large one


def first_word(v):
    return str(v or "").strip().split(" ")[0].capitalize() or None


# Held back (4 Dec): Taranaki (CC BY 4.0) also has 19 "Purple 10 m" zones that the layer does not explain; Hawke's Bay's
# open layer has no zone field and says "Historic"; Tararua's zones are "1" and "2", meaning not stated. Left out on
# licence: Greater Wellington (conflicting statements), Northland (non-commercial), Bay of Plenty and Waikato (BY-ND).
SOURCES = [
    dict(region="Wairarapa", districts=["Masterton District", "Carterton District", "South Wairarapa District"],
         url="https://gis.mstn.govt.nz/arcgis/rest/services/EmergencyManagementAndHazards/TsunamiEvacuationZones/MapServer/0",
         field="Col_code", licence="CC BY 3.0 NZ (the Wairarapa territorial authorities)", note="Wairarapa tsunami evacuation zones (Wairarapa councils)"),
    dict(region="Marlborough", districts=["Marlborough District"],
         url="https://gis.marlborough.govt.nz/server/rest/services/OpenData/OpenData1/MapServer/16",
         field="EvacuationZone", licence="CC BY 4.0 (Marlborough District Council)", note="Marlborough tsunami evacuation zones (Marlborough District Council; orange and yellow only)"),
    dict(region="Nelson Tasman", districts=["Nelson City", "Tasman District"],
         url="https://topofthesouthmaps.co.nz/arcgis/rest/services/DataHazards/MapServer/0",
         field="EvacuationZones", licence="CC BY 4.0 (Nelson City and Tasman District Councils)", note="Nelson Tasman tsunami evacuation zones (Top of the South Maps)"),
    dict(region="Christchurch", districts=["Christchurch City"],
         url="https://gis.ccc.govt.nz/server/rest/services/OpenData/WaterCharacteristic/FeatureServer/43",
         field="ZoneType", where="ZoneType = 'Blue'", licence="CC BY 4.0 (Christchurch City Council Open Data)",
         note="Christchurch tsunami evacuation zone (one Blue zone: land a 2,500-year tsunami could reach, GNS 2018)"),
]


def read_source(s):
    """One source's areas from its server: [(zone, geometry)]. Raises where the layer is not areas or holds a zone value
    outside ORDER (malformed)."""
    import arcgis, hazards
    gt = arcgis._get(s["url"], {"f": "json"}, 60).get("geometryType")
    if gt != "esriGeometryPolygon": raise RuntimeError(f"{s['url']} is a {gt} layer, not areas")
    got = []
    for f in arcgis.query_all(s["url"], dict(where=s.get("where", "1=1"), outFields="*", outSR=2193, maxAllowableOffset=1), page_size=100):
        if not f.get("geometry"): continue
        props = f.get("properties") or {}
        z = first_word(props.get(s["field"]))
        if z not in ORDER: raise RuntimeError(f"zone value {props.get(s['field'])!r} is not one of {ORDER}")
        low = {k.lower(): v for k, v in props.items()}
        g = hazards.polygonal(shape(f["geometry"]), low.get("shape__area") or low.get("shape_area") or low.get("shape.area"))
        if g is not None: got.append((z, g))
    return got


def previous(out):
    """Last month's zones and records from OUT (empty where there are none, or they do not agree with each other)."""
    zp, jp = os.path.join(out, "zones.parquet"), os.path.join(out, "zones.json")
    if not (os.path.exists(zp) and os.path.exists(jp)): return {}, {}
    meta = json.load(open(jp)); z = pd.read_parquet(zp)
    by = {r: list(zip(g["zone"], shapely.from_wkb(g["wkb"].to_numpy()))) for r, g in z.groupby("region")}
    check_files(z, meta)
    return by, meta


def check_files(z, meta):
    """zones.parquet and zones.json must come from the same fetch: each region's area count agrees."""
    have = z["region"].value_counts().to_dict()
    want = {r: m["areas"] for r, m in meta.items() if not m.get("failed")}
    if have != want: raise RuntimeError(f"zones.parquet ({have}) and zones.json ({want}) are not from the same fetch")


def write_json(obj, path):
    with open(path, "w") as f: json.dump(obj, f, indent=1)


def fetch(out, sources=SOURCES, read=read_source, now=None):
    """Every source's zone areas to OUT/zones.parquet (region, zone, wkb) and OUT/zones.json. A source that cannot be
    read, is not an area layer, yields no areas, has a zone value outside ORDER, or has shrunk under half of last
    month's areas (keep_last.SHRINK) keeps last month's areas from OUT, recorded as stale (since when, why) so the
    map says "as of" their date; with none to keep it fails and is left out (its districts are then empty, never
    Outside). Both files are replaced together, only once every source is settled."""
    import keep_last
    from provenance import utc_now
    now = now or utc_now()
    prev, prev_meta = previous(out)
    rows = dict(region=[], zone=[], wkb=[]); meta = {}
    for s in sources:
        t0 = time.time(); r = s["region"]; old = prev.get(r, [])
        try:
            got = read(s)
            why = keep_last.shrunk([g for _, g in got], [g for _, g in old])
            if why: raise RuntimeError(why)
        except Exception as e:
            rec = keep_last.kept(s, prev_meta.get(r), e, now, "areas") if old else None
            if rec is None:
                meta[r] = dict(s, failed=str(e)[:300], fetched=now); print(r, "FAILED:", str(e)[:200], flush=True); continue
            got, meta[r] = old, rec
            print(r, "KEPT last month's", len(old), "areas:", str(e)[:200], flush=True)
        else:
            meta[r] = dict(s, fetched=now, areas=len(got), zones=sorted({z for z, _ in got}, key=ORDER.index), seconds=round(time.time() - t0))
            print(r, len(got), "areas", meta[r]["zones"], flush=True)
        for z, g in got:
            rows["region"].append(r); rows["zone"].append(z); rows["wkb"].append(shapely.to_wkb(g))
    if not rows["zone"]: raise RuntimeError("no tsunami zones could be read")
    os.makedirs(out, exist_ok=True)
    keep_last.replace_together([
        (os.path.join(out, "zones.parquet"), lambda p: pd.DataFrame(rows).to_parquet(p, compression="zstd")),
        (os.path.join(out, "zones.json"), lambda p: write_json(meta, p))])
    return meta


def parcel_zones(parcels, districts, zones, meta, overlap):
    """[(zone, pct)] per parcel; (None, None) where its district has no open zones. zones: [(geometry, region, zone)]."""
    covered = {d: r for r, m in meta.items() if not m.get("failed") for d in m["districts"]}
    tree = STRtree([g for g, _, _ in zones]) if zones else None
    out = []
    for g, own in zip(parcels, districts):
        region = covered.get(own)
        if region is None or g is None or g.is_empty: out.append((None, None)); continue   # no open zones, or no shape to place
        by_zone = {}
        if tree is not None and g is not None and g.area > 0:
            for i in tree.query(g):
                zg, r, z = zones[int(i)]
                if r != region: continue
                p = overlap(g, zg)
                if p.area > 0: by_zone.setdefault(z, []).append(p)
        union = lambda ps: shapely.union_all(ps).area if len(ps) > 1 else ps[0].area
        # a zone counts only over at least MIN_SHARE of the parcel or MIN_AREA of it: an edge that only grazes the
        # parcel (zones are mapped coarsely and read at 1 m; 1,990 of 54,929 touching parcels were under 1% inside, 4 Dec)
        # does not name it; the share below still counts every piece
        least = min(MIN_SHARE * g.area, MIN_AREA) if g is not None else 0.0
        share = {z: union(ps) for z, ps in by_zone.items()}
        counted = [z for z, s in share.items() if s >= least]
        pieces = [p for ps in by_zone.values() for p in ps]
        a = union(pieces) if pieces else 0.0
        if not counted and pieces and a >= least:   # side-by-side bands: 7% Red and 6% Orange is in a zone, named by the largest
            counted = [max(share, key=lambda z: (share[z], -ORDER.index(z)))]
        worst = min(counted, key=ORDER.index) if counted else None
        out.append((worst or NONE, round(min(100.0, 100.0 * a / g.area), 1) if g is not None and g.area > 0 else None))
    return out


def note_text(m):
    """The side panel's words for a region's zones: source, date, licence; for zones kept from an earlier month, as of when."""
    import keep_last
    stale = keep_last.as_of_text(m)
    when = stale if stale else f'fetched {m["fetched"][:10]}'
    return (f'{m["note"]}, {when}; {m["licence"]}. A zone names the parcel when it covers 10% of it (or 1,000 m2); '
            "Outside can still mean a small part lies in a zone (see the share)")


def build(index, out):
    import duckdb, keep_last
    from national_index import overlap
    meta = json.load(open(os.path.join(out, "zones.json")))
    z = pd.read_parquet(os.path.join(out, "zones.parquet"))
    check_files(z, meta)   # never build from a zones file and a record of different fetches
    zones = list(zip(shapely.from_wkb(z["wkb"].to_numpy()), z["region"], z["zone"]))
    dists = sorted({d for m in meta.values() if not m.get("failed") for d in m["districts"]})
    q = duckdb.sql(f"SELECT parcel_id, territorial_authority, geometry_wkb FROM '{index}' WHERE territorial_authority IN ({', '.join(repr(d) for d in dists)}) ORDER BY parcel_id").df()
    geoms = shapely.from_wkb(np.array([bytes(b) for b in q["geometry_wkb"]], dtype=object))
    t0 = time.time(); res = parcel_zones(geoms, q["territorial_authority"].tolist(), zones, meta, overlap)
    note = {d: note_text(m) for m in meta.values() if not m.get("failed") for d in m["districts"]}
    df = pd.DataFrame(dict(parcel_id=q["parcel_id"], tsunami_zone=[r[0] for r in res], tsunami_zone_pct=[r[1] for r in res],
                           tsunami_zone_note=[note[d] for d in q["territorial_authority"]]))
    counts = {r: {"parcels": int((m := q["territorial_authority"].isin(meta[r]["districts"])).sum()),
                  **{zn: int((df["tsunami_zone"][m] == zn).sum()) for zn in ORDER + [NONE]},
                  "half_or_more": int((df["tsunami_zone_pct"][m] >= 50).sum())} for r in meta if not meta[r].get("failed")}
    stale = {r: dict(as_of=m["fetched"][:10], **m["stale"]) for r, m in meta.items() if m.get("stale")}
    # the publish reads parcel_tsunami.parquet: replaced whole, never seen half-written
    keep_last.replace_together([
        (os.path.join(out, "parcel_tsunami.parquet"), lambda p: df.to_parquet(p, compression="zstd")),
        (os.path.join(out, "build.json"), lambda p: write_json(dict(counts=counts, stale=stale, seconds=round(time.time() - t0),
            **keep_last.placed_record(index, os.path.join(out, "parcel_tsunami.parquet.tmp"), meta, len(df))), p))])
    print(json.dumps(counts, indent=1))
    if stale: print("STALE (kept from an earlier month):", json.dumps(stale, indent=1))
    return df


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if sys.argv[1] == "fetch": fetch(sys.argv[2])
    elif sys.argv[1] == "build": build(sys.argv[2], sys.argv[3])
    else: sys.exit(__doc__)
