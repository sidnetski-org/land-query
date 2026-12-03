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
  tsunami.py fetch OUT_DIR             # the zones -> OUT_DIR/zones.parquet + OUT_DIR/zones.json (sources, licences, counts)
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


def fetch(out, sources=SOURCES):
    """Every source's zone areas to OUT/zones.parquet (region, zone, wkb) and OUT/zones.json. A source that cannot be
    read, is not an area layer, yields no areas or has a zone value outside ORDER fails and is left out (its districts
    are then empty, never Outside)."""
    import arcgis, hazards
    from provenance import utc_now
    rows = dict(region=[], zone=[], wkb=[]); meta = {}
    for s in sources:
        t0 = time.time(); n = 0; got = dict(region=[], zone=[], wkb=[])
        try:
            gt = arcgis._get(s["url"], {"f": "json"}, 60).get("geometryType")
            if gt != "esriGeometryPolygon": raise RuntimeError(f"{s['url']} is a {gt} layer, not areas")
            for f in arcgis.query_all(s["url"], dict(where=s.get("where", "1=1"), outFields="*", outSR=2193, maxAllowableOffset=1), page_size=100):
                if not f.get("geometry"): continue
                props = f.get("properties") or {}
                z = first_word(props.get(s["field"]))
                if z not in ORDER: raise RuntimeError(f"zone value {props.get(s['field'])!r} is not one of {ORDER}")
                low = {k.lower(): v for k, v in props.items()}
                g = hazards.polygonal(shape(f["geometry"]), low.get("shape__area") or low.get("shape_area") or low.get("shape.area"))
                if g is None: continue
                got["region"].append(s["region"]); got["zone"].append(z); got["wkb"].append(shapely.to_wkb(g)); n += 1
            if n == 0: raise RuntimeError("no areas read")
        except Exception as e:
            meta[s["region"]] = dict(s, failed=str(e)[:300], fetched=utc_now()); print(s["region"], "FAILED:", str(e)[:200], flush=True); continue
        for k in rows: rows[k] += got[k]
        meta[s["region"]] = dict(s, fetched=utc_now(), areas=n, zones=sorted(set(got["zone"]), key=ORDER.index), seconds=round(time.time() - t0))
        print(s["region"], n, "areas", meta[s["region"]]["zones"], flush=True)
    if not rows["zone"]: raise RuntimeError("no tsunami zones could be read")
    os.makedirs(out, exist_ok=True)
    pd.DataFrame(rows).to_parquet(os.path.join(out, "zones.parquet"), compression="zstd")
    json.dump(meta, open(os.path.join(out, "zones.json"), "w"), indent=1)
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


def build(index, out):
    import duckdb
    from national_index import overlap
    meta = json.load(open(os.path.join(out, "zones.json")))
    z = pd.read_parquet(os.path.join(out, "zones.parquet"))
    zones = list(zip(shapely.from_wkb(z["wkb"].to_numpy()), z["region"], z["zone"]))
    dists = sorted({d for m in meta.values() if not m.get("failed") for d in m["districts"]})
    q = duckdb.sql(f"SELECT parcel_id, territorial_authority, geometry_wkb FROM '{index}' WHERE territorial_authority IN ({', '.join(repr(d) for d in dists)}) ORDER BY parcel_id").df()
    geoms = shapely.from_wkb(np.array([bytes(b) for b in q["geometry_wkb"]], dtype=object))
    t0 = time.time(); res = parcel_zones(geoms, q["territorial_authority"].tolist(), zones, meta, overlap)
    note = {d: f'{m["note"]}, fetched {m["fetched"][:10]}; {m["licence"]}. A zone names the parcel when it covers 10% of it (or 1,000 m2); '
               "Outside can still mean a small part lies in a zone (see the share)" for m in meta.values() if not m.get("failed") for d in m["districts"]}
    df = pd.DataFrame(dict(parcel_id=q["parcel_id"], tsunami_zone=[r[0] for r in res], tsunami_zone_pct=[r[1] for r in res],
                           tsunami_zone_note=[note[d] for d in q["territorial_authority"]]))
    df.to_parquet(os.path.join(out, "parcel_tsunami.parquet"), compression="zstd")
    counts = {r: {"parcels": int((m := q["territorial_authority"].isin(meta[r]["districts"])).sum()),
                  **{zn: int((df["tsunami_zone"][m] == zn).sum()) for zn in ORDER + [NONE]},
                  "half_or_more": int((df["tsunami_zone_pct"][m] >= 50).sum())} for r in meta if not meta[r].get("failed")}
    json.dump(dict(counts=counts, seconds=round(time.time() - t0)), open(os.path.join(out, "build.json"), "w"), indent=1)
    print(json.dumps(counts, indent=1)); return df


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if sys.argv[1] == "fetch": fetch(sys.argv[2])
    elif sys.argv[1] == "build": build(sys.argv[2], sys.argv[3])
    else: sys.exit(__doc__)
