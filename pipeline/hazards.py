"""Flood and coastal hazard areas for the national index, from councils that map them under an open licence (T-128).

A council's hazard maps differ from another's (return periods, climate scenarios, modelled or mapped), so each source
below names exactly what its area is, and the index publishes, per parcel and kind (flood, coastal):
- `{kind}_area_pct`: the share of the parcel inside the area the council maps, 0 where the council maps it and the
  parcel lies outside; empty where the council publishes no such map openly (most of the country for now);
- `{kind}_area`: what that area is, in the council's terms (for example "Taupō District Plan: Flood Hazard Area, 1%
  annual exceedance probability").
Only areas in an operative or decisions-version plan, or a council's current hazard map, are used; where such an area
includes a climate-change or sea-level-rise allowance, the label says so. The shares measure where a council has drawn
its line, not risk, and are not comparable between councils.

`fetch_all(OUT)` downloads them once (OUT/hazards.parquet, OUT/hazards.json); `hazard_columns` gives the columns.
Usage: hazards.py OUT_DIR   (bulk.py calls fetch_all for the national build)
"""
import json, os, sys, time
import shapely
from shapely.geometry import shape
from shapely.strtree import STRtree

KINDS = ("flood", "coastal")
FNDC = "https://services5.arcgis.com/H4FlrMy6xTBd6Ywx/arcgis/rest/services/"
SOURCES = [
    # flood
    dict(district="Christchurch City", kind="flood", label="Christchurch District Plan: Flood Management Area (land prone to flooding, including the effect of rising sea levels)",
         urls=["https://gis.ccc.govt.nz/server/rest/services/OpenData/DistrictPlanB/FeatureServer/30"],
         where="RemovedByPlanChangeIdentifier IS NULL", licence="CC BY 4.0 (Christchurch City Council Open Data)"),
    dict(district="Taupo District", kind="flood", label="Taupō District Plan: Flood Hazard Area, 1% annual exceedance probability",
         urls=["https://services7.arcgis.com/S7DHOirgbYgdtrbR/arcgis/rest/services/Flood_Hazard_Area_1_percent_AEP_NPS_view/FeatureServer/0"],
         licence="CC BY 4.0; Taupō asks derived work to say: \"This work is a derivative of the Taupō District Plan\" and that it is not the authoritative source"),
    dict(district="Gisborne District", kind="flood", label="Tairāwhiti Resource Management Plan: flood hazard areas (F1 to F9)",
         urls=["https://services7.arcgis.com/8G10QCd84QpdcTJ9/arcgis/rest/services/plan_flood_hazard/FeatureServer/0"],
         licence="CC BY 4.0 (Gisborne District Council)"),
    dict(district="Waipa District", kind="flood", label="Waipā District Plan: Special Feature Area, Flood Hazard (flood extents from several studies)",
         urls=["https://services9.arcgis.com/OsxSXqmTWVTZQ9ie/arcgis/rest/services/WaipaDistrictPlan_SpecialFeature_Area_Flood/FeatureServer/0"],
         licence="CC BY 4.0"),
    # the decisions version (tidied and republished July 2026): the notified layer needed a repair that grew one area 5%
    dict(district="Far North District", kind="flood",
         label="Far North Proposed District Plan, decisions version: River Flood Hazard Zone, 1% annual exceedance probability (100 year) including climate change",
         urls=[FNDC + "PDPDecisions_Hazards_Rivers_FNDC_opendata/FeatureServer/1"], licence="CC BY 4.0"),
    # coastal
    dict(district="Gisborne District", kind="coastal", label="Tairāwhiti Resource Management Plan: Coastal Hazard Overlay (CH1 extreme to CH4 safety buffer)",
         urls=["https://services7.arcgis.com/8G10QCd84QpdcTJ9/arcgis/rest/services/plan_coastal_hazard/FeatureServer/0"],
         licence="CC BY 4.0 (Gisborne District Council)"),
    dict(district="Far North District", kind="coastal",
         label="Far North Proposed District Plan, decisions version: coastal flood zones 1 to 3 (2% annual exceedance probability in 50 years with 0.6 m sea level rise, to 1% in 100 years with rapid sea level rise)",
         # flood zones only: the erosion zones are published as lines, not areas
         urls=[FNDC + f"PDPDecisions_Hazards_CoastalFlood_FNDC_opendata/FeatureServer/{i}" for i in range(3)],
         licence="CC BY 4.0"),
    # layer 4, not 5: layer 5 holds the model's cells (the areas studied), which covered 82% of Nelson's parcels (19 Nov)
    dict(district="Nelson City", kind="coastal", label="Nelson coastal flooding, present day, 1% annual exceedance probability, areas connected to the sea (Tonkin & Taylor for Nelson City Council, finalised 2026)",
         urls=["https://services1.arcgis.com/Y4k7lyf2XTGeQC6V/arcgis/rest/services/Present_Day/FeatureServer/4"], where="connected = 1", licence="CC BY 4.0"),
]
# Not used, and why (Nov 2026): Christchurch's coastal layers hold future scenarios only (2065 to 2130); Hawke's Bay's
# coastal erosion is by probability and year to 2120; regional fault and liquefaction studies differ in kind from plan
# areas and wait for their own columns; Auckland's and Wellington City's licences wait for the councils (T-35).


REPAIR_TOLERANCE = 0.02   # a repaired area may differ from the area the council states by this much (simplified to 1 m)


def polygonal(geom, stated_area=None):
    """The polygon part of a repaired shape, or None: repair can leave lines or points beside the polygons, and a merge of
    mixed kinds fails. Where the default repair fails, the structure method is tried, but its result is kept only if
    its area agrees with the area the council states for the feature: on one of Far North's notified flood zones it
    grew the area by 5%, giving parcels outside the zone 100% (hazard review, 21 Nov)."""
    try: g = shapely.make_valid(geom)
    except shapely.errors.GEOSException:
        g = shapely.make_valid(geom, method="structure", keep_collapsed=False)
        if not stated_area or abs(g.area - stated_area) > REPAIR_TOLERANCE * stated_area:
            raise ValueError(f"shape repaired to {g.area:,.0f} m2 against the stated {stated_area or 0:,.0f} m2: not used")
    polys = [p for p in shapely.get_parts(g) if p.geom_type in ("Polygon", "MultiPolygon")]
    while any(p.geom_type == "GeometryCollection" for p in shapely.get_parts(g)) and not polys:
        g = shapely.union_all([q for p in shapely.get_parts(g) for q in shapely.get_parts(p)]); polys = [p for p in shapely.get_parts(g) if p.geom_type in ("Polygon", "MultiPolygon")]
    if not polys: return None
    out = shapely.union_all(polys)
    return None if out.is_empty else out


def read_source(s):
    """One source's areas from its server, every address in turn: [geometry]. Raises where an address is not an area
    layer or yields no areas."""
    import arcgis
    got = []
    for u in s["urls"]:
        # every address must be a polygon layer that yields areas: Far North's erosion zones are lines and had
        # been dropped without notice (hazard review, 21 Nov)
        gt = arcgis._get(u, {"f": "json"}, 60).get("geometryType")
        if gt != "esriGeometryPolygon": raise RuntimeError(f"{u} is a {gt} layer, not areas")
        nu = 0
        # all fields (some layers' id field is not OBJECTID), simplified to 1 m (hazard areas are mapped far more
        # coarsely; Christchurch's came at 0.7 MB a polygon), 100 at a time
        for f in arcgis.query_all(u, dict(where=s.get("where", "1=1"), outFields="*", outSR=2193, maxAllowableOffset=1), workers=4, page_size=100):
            if not f.get("geometry"): continue
            props = {k.lower(): v for k, v in (f.get("properties") or {}).items()}
            g = polygonal(shape(f["geometry"]), props.get("shape__area") or props.get("shape_area"))
            if g is None: continue
            nu += 1; got.append(g)
        if nu == 0: raise RuntimeError(f"{u} yielded no areas")
    return got


def previous(prev):
    """Last month's areas by source key and their records, from the folder PREV (empty where there are none)."""
    hp, jp = os.path.join(prev or "", "hazards.parquet"), os.path.join(prev or "", "hazards.json")
    if not prev or not (os.path.exists(hp) and os.path.exists(jp)): return {}, {}
    import pyarrow.parquet as pq
    meta = json.load(open(jp)); t = pq.read_table(hp, columns=["district", "kind", "wkb"])
    by = {}
    for d, k, g in zip(t.column("district").to_pylist(), t.column("kind").to_pylist(), shapely.from_wkb(t.column("wkb").to_numpy(zero_copy_only=False))):
        by.setdefault(f"{d}|{k}", []).append(g)
    have = {k: len(v) for k, v in by.items()}; want = {k: m["features"] for k, m in meta.items() if not m.get("failed")}
    if have != want: raise RuntimeError(f"{hp} ({have}) and {jp} ({want}) are not from the same fetch")
    return by, meta


def previous_from():
    """Where last month's areas come from, for the build manifest: $LQ_HAZARDS_PREV_FROM as national.yml sets it (the
    earlier run whose hazards-prev artifact it took, or none and why), else the folder in $LQ_HAZARDS_PREV, else none
    (a first run keeps nothing)."""
    prev = os.environ.get("LQ_HAZARDS_PREV")
    return os.environ.get("LQ_HAZARDS_PREV_FROM") or (f"folder {prev}" if prev else "none (LQ_HAZARDS_PREV not set)")


def fetch_all(out, sources=SOURCES, read=read_source, now=None, prev=None):
    """Download every source to OUT/hazards.parquet and describe them in OUT/hazards.json. A source that cannot be
    read, yields no areas or has shrunk under half of last month's areas (keep_last.SHRINK) keeps last month's areas
    from PREV (default: $LQ_HAZARDS_PREV, else OUT itself), recorded as stale (since when, why) so its label says "as
    of" their date; with none to keep it is recorded as failed and left out (its district's values are then empty,
    never 0). Both files are replaced together, only once every source is settled."""
    import keep_last, pyarrow as pa, pyarrow.parquet as pq
    from provenance import utc_now
    now = now or utc_now()
    old_by, old_meta = previous(prev or os.environ.get("LQ_HAZARDS_PREV") or out)
    rows = dict(district=[], kind=[], wkb=[], xmin=[], ymin=[], xmax=[], ymax=[]); meta = {}
    for s in sources:
        key = f'{s["district"]}|{s["kind"]}'; t0 = time.time(); old = old_by.get(key, [])
        desc = dict(district=s["district"], kind=s["kind"], label=s["label"], urls=s["urls"], where=s.get("where"), licence=s["licence"])
        try:
            got = read(s)
            why = keep_last.shrunk(got, old)
            if why: raise RuntimeError(why)
        except Exception as e:
            rec = keep_last.kept(desc, old_meta.get(key), e, now, "features") if old else None
            if rec is None:
                meta[key] = dict(desc, failed=str(e)[:300], fetched=now); print(key, "FAILED:", str(e)[:200], flush=True); continue
            got, meta[key] = old, rec
            print(key, "KEPT last month's", len(old), "areas:", str(e)[:200], flush=True)
        else:
            meta[key] = dict(desc, fetched=now, features=len(got), seconds=round(time.time() - t0))
            print(key, len(got), "areas", flush=True)
        for g in got:
            rows["district"].append(s["district"]); rows["kind"].append(s["kind"]); rows["wkb"].append(shapely.to_wkb(g))
            for k, v in zip(("xmin", "ymin", "xmax", "ymax"), g.bounds): rows[k].append(v)
    if not rows["kind"]: raise RuntimeError("no council hazard areas could be read")
    os.makedirs(out, exist_ok=True)
    keep_last.replace_together([
        (os.path.join(out, "hazards.parquet"), lambda p: pq.write_table(pa.table(dict(rows, wkb=pa.array(rows["wkb"], pa.binary()))), p, compression="zstd")),
        (os.path.join(out, "hazards.json"), lambda p: _write_json(meta, p))])
    return meta


def _write_json(obj, path):
    with open(path, "w") as f: json.dump(obj, f, indent=1)


def load(path, bbox=None):
    """[(geometry, district, kind)] from hazards.parquet, within bbox if given."""
    import pyarrow.dataset as ds
    f = None
    if bbox:
        x0, y0, x1, y1 = bbox
        f = (ds.field("xmin") <= x1) & (ds.field("xmax") >= x0) & (ds.field("ymin") <= y1) & (ds.field("ymax") >= y0)
    t = ds.dataset(path).to_table(filter=f)
    gs = shapely.from_wkb(t.column("wkb").to_numpy(zero_copy_only=False))
    return list(zip(gs, t.column("district").to_pylist(), t.column("kind").to_pylist()))


def hazard_columns(parcels, areas, meta, overlap, districts):
    """Per parcel: {kind}_area_pct and {kind}_area for each kind. Only the parcel's own council's areas count; pieces
    are merged so overlapping areas count once. Empty where its council maps no such area openly (or the map failed)."""
    tree = STRtree([g for g, _, _ in areas]) if areas else None
    import keep_last
    # an area kept from an earlier month (its source failed or shrank since) says so in its label: "as of" its date
    mapped = {(m["district"], m["kind"]): m["label"] + (f' ({keep_last.as_of_text(m)})' if m.get("stale") else "")
              for m in meta.values() if not m.get("failed")}
    out = []
    for (g, _, _), own in zip(parcels, districts):
        r = {}
        for kind in KINDS:
            label = mapped.get((own, kind))
            if label is None: r[f"{kind}_area_pct"] = r[f"{kind}_area"] = None; continue
            pieces = []
            if tree is not None and g.area > 0:
                for i in tree.query(g):
                    ag, d, k = areas[int(i)]
                    if d == own and k == kind:
                        p = overlap(g, ag)
                        if p.area > 0: pieces.append(p)
            a = (shapely.union_all(pieces).area if len(pieces) > 1 else pieces[0].area) if pieces else 0.0
            r[f"{kind}_area_pct"] = round(min(100.0, 100.0 * a / g.area), 1) if g.area > 0 else None
            r[f"{kind}_area"] = label
        out.append(r)
    return out


if __name__ == "__main__":
    fetch_all(sys.argv[1])
