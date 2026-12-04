"""Liquefaction vulnerability per parcel (T-134), from the councils that publish an assessment under an open licence.

Built like tsunami.py (fetch the council layers, keep last month's where a read fails, place parcels as a join file).
Councils assess liquefaction to the MBIE/MfE (2017) guidance "Planning and engineering guidance for potentially
liquefaction-prone land". One national class list, as the councils use the guidance's categories:
  Level A and B (desktop / calibrated desktop): "Liquefaction damage is possible", "Liquefaction damage is unlikely",
      refined by some councils to "Very low liquefaction vulnerability" (e.g. shallow rock);
  Level B and above: liquefaction vulnerability grades Very low, Low, Medium, High (Christchurch's layer);
  Auckland's calibrated (Level B) layer names its categories in short: "Possible", "Unlikely", "Low", "Very Low",
      read as the classes above, and "Undetermined" (the guidance's category for land where the vulnerability could
      not be determined): its own class, never Unlikely and never Outside, the least severe in a tie.
The council's own label is kept in liq_note. Water polygons are not a class: they are skipped (and counted), but are
inside the council's study area.

Per parcel of a covered district:
  liq_class  the class covering most of the parcel, where it covers at least 10% of it (or 1,000 m2; classes side by
             side that pass together are named by the largest); else "Outside" where the council's study area (every
             polygon of its layer, water too) covers that much of the parcel; else empty: not assessed. An unassessed
             parcel is never "Unlikely" or "Very low".
  liq_pct    share of the parcel in liq_class (for Outside: in any class)
  liq_note   council, assessment level and date (a source with a level per polygon: the level(s) of the polygons covering
             the parcel), the council's label(s) and shares, the credit, and "council-scale
             screening, not site-specific; not a substitute for a geotechnical investigation"
Parcels of districts with no open assessment are not in the file (empty on the map). Only the parcel's own district's
source counts.

Usage:
  liquefaction.py fetch OUT_DIR           # the council layers -> OUT_DIR/areas.parquet + OUT_DIR/areas.json; a source
                                          # that fails, reads empty or shrinks under half keeps OUT_DIR's previous
                                          # areas, marked stale (keep_last.py)
  liquefaction.py build INDEX OUT_DIR     # INDEX: the national index.parquet -> OUT_DIR/parcel_liquefaction.parquet
"""
import datetime, json, os, re, sys, time
import numpy as np, pandas as pd, shapely
from shapely import STRtree
from shapely.geometry import shape

# the national classes, most severe first (the order breaks a tie between two classes covering a parcel equally, and is
# the map's legend order). "Possible" (Level A/B) may hold any grade from Low to High, so it sits between them.
# "Undetermined" (MBIE/MfE 2017: the category could not be determined) says nothing either way: last, so it never
# names a parcel over a class that does say something, and it is never read as Unlikely.
ORDER = ["High", "Medium", "Possible", "Low", "Unlikely", "Very low", "Undetermined"]
NONE = "Outside"
SKIP = ["Water"]   # polygons of the study area that are not a class: skipped, counted
MIN_SHARE, MIN_AREA = 0.10, 1000.0   # as tsunami.py: a class names the parcel over 10% of it, or 1,000 m2 of a large one
CAVEAT = "Council-scale screening, not site-specific; not a substitute for a geotechnical investigation"


def national_class(label):
    """The national class (or a SKIP name) for a council's label, or None where the label is not one we know."""
    t = re.sub(r"\s+", " ", str(label or "")).strip().lower()
    if not t: return None
    if t == "water": return "Water"
    if t == "undetermined": return "Undetermined"
    # Level A/B categories; Auckland writes them in one word ("Possible", "Unlikely")
    if t == "possible" or "damage is possible" in t: return "Possible"
    if t == "unlikely" or "damage is unlikely" in t: return "Unlikely"
    # vulnerability grades (Level B and above; Tasman's refined "Very Low Liquefaction Vulnerability")
    m = re.fullmatch(r"(very low|low|medium|high)( liquefaction)?( vulnerability| susceptibility)?( category)?", t)
    if m: return m.group(1).capitalize()
    return None


# Every source here states CC BY 4.0 on its dataset. enabled=False: registered, not fetched.
# The assessment level: one for the whole layer (level), or per polygon (level_field, its values named by levels; a value
# outside levels makes the source malformed, as an unknown label does).
# keep: {field: [values]}, the polygons taken (sent to the server as the query's where clause, and checked again on
# each feature read, so a server that ignores the clause changes nothing); the others are dropped.
SOURCES = [
    dict(council="Tasman District Council", districts=["Tasman District"], enabled=True,
         url="https://gispublic.tasman.govt.nz/server/rest/services/OpenData/OpenData_Environment_Hazards/MapServer/8",
         field="LiquefactionCategory", date_field="Date", level="Level A (basic desktop) assessment",
         licence="CC BY 4.0 (Tasman District Council)",
         credit="Contains data from Tasman District Council, licensed under CC BY 4.0",
         note="Tasman District Council, Liquefaction Vulnerability Assessment (Level A, Tasman Regional Liquefaction Assessment 2021)"),
    # Auckland (enabled 5 Dec, T-134): the layer's record states CC BY 4.0, and Auckland Council's open-data user licence
    # says all its data is CC BY 4.0 unless stated; its restriction on on-supply covers only data the council acquired
    # from third parties under licence, and sensitive or draft data (read by the chief of staff, 5 Dec; research note,
    # end). This layer is the council's own. (Auckland's zoning licence question, T-35, is separate and still open.)
    # The layer as read 5 Dec: 1,172 polygons; Vulnerability "Low", "Very Low", "Possible", "Unlikely", "Undetermined";
    # LiquefactionAssessmentLevel "B"; RecordStatus "Current" (only Current polygons are taken); no date field.
    # A wrong field or an unknown label stops this source only (it fails, or keeps last month's), never the others.
    dict(council="Auckland Council", districts=["Auckland"], enabled=True,
         url="https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/Liquefaction_Vulnerability_Calibrated_Assessment/FeatureServer/0",
         field="Vulnerability", date_field=None, level=None, level_field="LiquefactionAssessmentLevel",
         levels={"A": "Level A (basic desktop) assessment", "B": "Level B (calibrated desktop) assessment",
                 "C": "Level C (detailed area-wide) assessment"},
         keep={"RecordStatus": ["Current"]},
         licence="CC BY 4.0 (Auckland Council)",
         credit="Contains data from Auckland Council, licensed under CC BY 4.0",
         note="Auckland Council, Liquefaction Vulnerability Calibrated Assessment"),
    # Christchurch: geospatial open data is CC BY 4.0 unless stated (as for its tsunami zone in tsunami.py). One layer of
    # Level A, B and C areas (Tonkin & Taylor, 2019); the level is each polygon's Detail.
    dict(council="Christchurch City Council", districts=["Christchurch City"], enabled=True,
         url="https://gis.ccc.govt.nz/server/rest/services/OpenData/LandCharacteristic/FeatureServer/36",
         field="Liq_Cat", date_field="Study_Date", level=None, level_field="Detail",
         levels={"LEVEL_A": "Level A (basic desktop) assessment", "LEVEL_B": "Level B (calibrated desktop) assessment",
                 "LEVEL_C": "Level C (detailed area-wide) assessment"},
         licence="CC BY 4.0 (Christchurch City Council Open Data)",
         credit="Contains data from Christchurch City Council, licensed under CC BY 4.0",
         note="Christchurch City Council, Liquefaction Vulnerability (Tonkin & Taylor, Christchurch liquefaction vulnerability assessment 2019)"),
]


def nz_date(ms):
    """An ArcGIS date (ms since 1970, UTC) as the New Zealand calendar date."""
    from zoneinfo import ZoneInfo
    return datetime.datetime.fromtimestamp(ms / 1000, ZoneInfo("Pacific/Auckland")).date().isoformat()


def features_to_areas(feats, s):
    """GeoJSON features of a source -> ([(class, label, geometry)], [dates]); a source with a level_field gives
    (class, label, geometry, level) with the polygon's level named. Raises on a label or level outside the scheme or a
    missing class or level field (a malformed or misconfigured source)."""
    import hazards
    got, dates = [], []
    keep = s.get("keep") or {}
    for f in feats:
        props = f.get("properties") or {}
        for k in (s["field"], s.get("level_field"), *keep):
            if k and k not in props: raise RuntimeError(f"field {k!r} not in the layer (fields: {sorted(props)})")
        if any(props[k] not in vs for k, vs in keep.items()): continue   # e.g. Auckland's polygons not "Current"
        if not f.get("geometry"): continue
        label = props.get(s["field"]); c = national_class(label)
        if c is None: raise RuntimeError(f"liquefaction label {label!r} is not one of the known categories")
        low = {k.lower(): v for k, v in props.items()}
        g = hazards.polygonal(shape(f["geometry"]), low.get("shape__area") or low.get("shape_area") or low.get("shape.area"))
        if g is None: continue
        if s.get("level_field"):
            lv = props.get(s["level_field"])
            if lv not in s["levels"]: raise RuntimeError(f"assessment level {lv!r} is not one of {sorted(s['levels'])}")
            got.append((c, str(label).strip(), g, s["levels"][lv]))
        else: got.append((c, str(label).strip(), g))
        if s.get("date_field") and props.get(s["date_field"]) is not None: dates.append(nz_date(props[s["date_field"]]))
    return got, dates


def where_clause(s):
    """The query's where clause: a source's keep ({field: [values]}) as SQL, else every polygon."""
    q = lambda v: "'" + str(v).replace("'", "''") + "'"
    return " AND ".join(f"{k} IN ({', '.join(q(v) for v in vs)})" for k, vs in (s.get("keep") or {}).items()) or "1=1"


def read_source(s):
    """One source's areas from its server (paged ArcGIS query, outSR 2193, GeoJSON): ([(class, label, geometry)], dates)."""
    import arcgis
    gt = arcgis._get(s["url"], {"f": "json"}, 60).get("geometryType")
    if gt != "esriGeometryPolygon": raise RuntimeError(f"{s['url']} is a {gt} layer, not areas")
    feats = arcgis.query_all(s["url"], dict(where=where_clause(s), outFields="*", outSR=2193, maxAllowableOffset=1), page_size=100)
    return features_to_areas(feats, s)


def previous(out):
    """Last month's areas ({council: [(class, label, geometry[, level])]}) and records from OUT; empty where there are
    none. A file from before per-polygon levels (no level column) reads as levels not given."""
    ap, jp = os.path.join(out, "areas.parquet"), os.path.join(out, "areas.json")
    if not (os.path.exists(ap) and os.path.exists(jp)): return {}, {}
    meta = json.load(open(jp)); a = pd.read_parquet(ap)
    check_files(a, meta)
    by = {c: [area_tuple(k, lb, geom, lv) for k, lb, geom, lv in
              zip(g["cls"], g["label"], shapely.from_wkb(g["wkb"].to_numpy()), levels_of(g))] for c, g in a.groupby("council")}
    return by, meta


def levels_of(a):
    """The level column of an areas frame (None where a row has none, or the file predates the column)."""
    return [None if v is None or v != v else v for v in a["level"]] if "level" in a.columns else [None] * len(a)


def area_tuple(k, lb, g, lv):
    return (k, lb, g, lv) if lv else (k, lb, g)


def check_files(a, meta):
    """areas.parquet and areas.json must come from the same fetch: each council's polygon count agrees."""
    have = a["council"].value_counts().to_dict()
    want = {c: m["areas"] for c, m in meta.items() if not m.get("failed")}
    if have != want: raise RuntimeError(f"areas.parquet ({have}) and areas.json ({want}) are not from the same fetch")


def write_json(obj, path):
    with open(path, "w") as f: json.dump(obj, f, indent=1)


def fetch(out, sources=SOURCES, read=read_source, now=None):
    """Every enabled source's polygons to OUT/areas.parquet (council, cls, label, wkb) and OUT/areas.json. A source that
    cannot be read, is not an area layer, yields no areas, has a label outside the scheme, or has shrunk under half of
    last month's (keep_last.SHRINK) keeps last month's from OUT, recorded as stale (since when, why), so its note says
    "as of" their date; with none to keep it fails and is left out (its districts are then empty, never Outside).
    Both files are replaced together, only once every source is settled."""
    import keep_last
    from provenance import utc_now
    now = now or utc_now()
    prev, prev_meta = previous(out)
    rows = dict(council=[], cls=[], label=[], wkb=[], level=[]); meta = {}
    for s in sources:
        if not s.get("enabled"): continue
        t0 = time.time(); c = s["council"]; old = prev.get(c, [])
        try:
            got, dates = read(s)
            why = keep_last.shrunk([x[2] for x in got], [x[2] for x in old])
            if why: raise RuntimeError(why)
        except Exception as e:
            rec = keep_last.kept(s, prev_meta.get(c), e, now, "areas") if old else None
            if rec is None:
                meta[c] = dict(s, failed=str(e)[:300], fetched=now); print(c, "FAILED:", str(e)[:200], flush=True); continue
            got, meta[c] = old, rec
            print(c, "KEPT last month's", len(old), "areas:", str(e)[:200], flush=True)
        else:
            counts = {k: sum(1 for x in got if x[0] == k) for k in ORDER + SKIP}
            lvs = {}
            for x in got:
                if len(x) > 3: lvs[x[3]] = lvs.get(x[3], 0) + 1
            meta[c] = dict(s, fetched=now, areas=len(got), classes={k: n for k, n in counts.items() if n and k in ORDER},
                           skipped={k: n for k, n in counts.items() if n and k in SKIP},
                           labels=sorted({x[1] for x in got}), **({"levels_found": dict(sorted(lvs.items()))} if lvs else {}),
                           assessed=[min(dates), max(dates)] if dates else None, seconds=round(time.time() - t0))
            print(c, len(got), "areas", meta[c]["classes"], "skipped", meta[c]["skipped"], flush=True)
        for k, lb, g, *lv in got:
            rows["council"].append(c); rows["cls"].append(k); rows["label"].append(lb); rows["wkb"].append(shapely.to_wkb(g))
            rows["level"].append(lv[0] if lv else None)
    if not rows["cls"]: raise RuntimeError("no liquefaction areas could be read")
    os.makedirs(out, exist_ok=True)
    keep_last.replace_together([
        (os.path.join(out, "areas.parquet"), lambda p: pd.DataFrame(rows).to_parquet(p, compression="zstd")),
        (os.path.join(out, "areas.json"), lambda p: write_json(meta, p))])
    return meta


def parcel_classes(parcels, districts, areas, meta, overlap):
    """Per parcel: (class, pct, {class: (pct, labels)}) or (None, None, {}) where its district has no open assessment or
    the study area does not cover it. areas: [(geometry, council, class, label[, level])]; where a polygon has a level,
    detail is {class: (pct, labels, levels)} with the levels of that class's polygons covering the parcel."""
    covered = {d: c for c, m in meta.items() if not m.get("failed") for d in m["districts"]}
    tree = STRtree([a[0] for a in areas]) if areas else None
    union = lambda ps: shapely.union_all(ps).area if len(ps) > 1 else ps[0].area
    out = []
    for g, own in zip(parcels, districts):
        council = covered.get(own)
        if council is None or g is None or g.is_empty or not g.area > 0: out.append((None, None, {})); continue
        by_cls, labels, levels, study = {}, {}, {}, []
        for i in (tree.query(g) if tree is not None else []):
            ag, c, k, lb, *lv = areas[int(i)]
            if c != council: continue
            p = overlap(g, ag)
            if p.area <= 0: continue
            study.append(p)
            if k in SKIP: continue
            by_cls.setdefault(k, []).append(p); labels.setdefault(k, set()).add(lb)
            if lv and lv[0]: levels.setdefault(k, set()).add(lv[0])
        least = min(MIN_SHARE * g.area, MIN_AREA)
        share = {k: union(ps) for k, ps in by_cls.items()}
        pct = lambda a: round(min(100.0, 100.0 * a / g.area), 1)
        detail = {k: (pct(a), sorted(labels[k])) + ((sorted(levels[k]),) if k in levels else ()) for k, a in share.items()}
        pieces = [p for ps in by_cls.values() for p in ps]
        in_any = union(pieces) if pieces else 0.0
        if share and (max(share.values()) >= least or in_any >= least):   # side by side: 6% and 6% name the larger
            best = max(share, key=lambda k: (share[k], -ORDER.index(k)))
            out.append((best, pct(share[best]), detail))
        elif study and union(study) >= least:
            out.append((NONE, pct(in_any), detail))
        else:
            out.append((None, None, {}))   # not assessed: the study area does not reach (enough of) the parcel
    return out


def note_text(m, detail=None):
    """The side panel's words for a parcel: the council's assessment, its level (a source with a level per polygon: the
    levels of the polygons in the detail, else "assessment level not stated"), its date, the council's label(s) with
    shares, the credit and the caveat; for areas kept from an earlier month, as of when."""
    import keep_last
    stale = keep_last.as_of_text(m)
    when = stale if stale else f'fetched {m["fetched"][:10]}'
    a = m.get("assessed")
    dated = (f"dated {a[0]}" if a[0] == a[1] else f"dated {a[0]} to {a[1]}") if a else "date not stated"
    level = m.get("level")
    if not level:
        found = sorted({lv for v in (detail or {}).values() for lv in (v[2] if len(v) > 2 else [])})
        level = " and ".join(found) if found else "assessment level not stated"
    s = f'{m["note"]}, {level}, {dated}; {when}. '
    if detail:
        s += "Council's category: " + "; ".join(f'{", ".join(v[1])} ({v[0]:g}% of the parcel)'
                                                for _, v in sorted(detail.items(), key=lambda kv: -kv[1][0])) + ". "
    return s + f'{m["credit"]}. {CAVEAT}.'


def build(index, out):
    import duckdb, keep_last
    from national_index import overlap
    meta = json.load(open(os.path.join(out, "areas.json")))
    a = pd.read_parquet(os.path.join(out, "areas.parquet"))
    check_files(a, meta)   # never build from an areas file and a record of different fetches
    areas = list(zip(shapely.from_wkb(a["wkb"].to_numpy()), a["council"], a["cls"], a["label"], levels_of(a)))
    dists = sorted({d for m in meta.values() if not m.get("failed") for d in m["districts"]})
    q = duckdb.sql(f"SELECT parcel_id, territorial_authority, geometry_wkb FROM '{index}' WHERE territorial_authority IN ({', '.join(repr(d) for d in dists)}) ORDER BY parcel_id").df()
    geoms = shapely.from_wkb(np.array([bytes(b) for b in q["geometry_wkb"]], dtype=object))
    t0 = time.time(); res = parcel_classes(geoms, q["territorial_authority"].tolist(), areas, meta, overlap)
    by_d = {d: m for m in meta.values() if not m.get("failed") for d in m["districts"]}
    df = pd.DataFrame(dict(parcel_id=q["parcel_id"], liq_class=[r[0] for r in res], liq_pct=[r[1] for r in res],
                           liq_note=[note_text(by_d[d], r[2]) if r[0] else None for d, r in zip(q["territorial_authority"], res)]))
    counts = {c: {"parcels": int((m := q["territorial_authority"].isin(meta[c]["districts"])).sum()),
                  **{k: int((df["liq_class"][m] == k).sum()) for k in ORDER + [NONE]},
                  "not_assessed": int(df["liq_class"][m].isna().sum())} for c in meta if not meta[c].get("failed")}
    stale = {c: dict(as_of=m["fetched"][:10], **m["stale"]) for c, m in meta.items() if m.get("stale")}
    keep_last.replace_together([
        (os.path.join(out, "parcel_liquefaction.parquet"), lambda p: df.to_parquet(p, compression="zstd")),
        (os.path.join(out, "build.json"), lambda p: write_json(dict(counts=counts, stale=stale, seconds=round(time.time() - t0),
            **keep_last.placed_record(index, os.path.join(out, "parcel_liquefaction.parquet.tmp"), meta, len(df))), p))])
    print(json.dumps(counts, indent=1))
    if stale: print("STALE (kept from an earlier month):", json.dumps(stale, indent=1))
    return df


if __name__ == "__main__":
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if sys.argv[1] == "fetch": fetch(sys.argv[2])
    elif sys.argv[1] == "build": build(sys.argv[2], sys.argv[3])
    else: sys.exit(__doc__)
