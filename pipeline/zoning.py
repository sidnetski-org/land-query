"""District plan zoning for the national index, from councils that publish it under an open licence (T-38).

The council survey (`council_survey.py`, docs/findings/2026-11-18-council-zoning-survey.md) lists the councils whose
zoning layer carries an open licence on the dataset. SOURCES below are those whose layer is current; each names the
plan it shows and its status. `fetch_all(OUT)` downloads them once (OUT/zoning.parquet: district, zone, wkb, bounds;
OUT/zoning.json: per source its address, plan, licence, fetch time and count), and `zone_columns` gives each parcel
the zone covering most of it, that zone's share of the parcel, a broad class, and the plan.

Usage: zoning.py OUT_DIR   (bulk.py calls fetch_all for the national build)
"""
import json, os, re, sys, time
import numpy as np, shapely
from shapely.geometry import shape
from shapely.strtree import STRtree

# Environment Canterbury's combined layer of the Canterbury councils' zones (T-133), used only for councils whose plan
# in force is the one it carries (checked 3 Dec 2026). Left out: Selwyn (newer plan in force), Timaru, Mackenzie and
# Kaikoura (unclear), Waimate (town zones only, 38% of its parcels); Christchurch and Waimakariri come from the
# councils' own layers (one source per district: the council's own wins over the compiled layer). Waitaki: policy areas are mixed in (Zone_Type 'POLICY AREA').
ECAN = "https://services1.arcgis.com/RNxkQaMWQcgbiF98/arcgis/rest/services/Canterbury_Operational_District_Plan_Zones_(View)/FeatureServer/0"
ECAN_LICENCE = "CC BY 4.0 (Environment Canterbury, Canterbury Operative District Plan Zones Overview, data.govt.nz; found 3 Dec 2026)"
# district (as the national build names it in territorial_authority, without macrons), layer, zone field, plan and its status, licence as stated
SOURCES = [
    dict(district="Christchurch City", url="https://gis.ccc.govt.nz/server/rest/services/OpenData/DistrictPlan/FeatureServer/78",
         field="Type", where="RemovedByPlanChangeIdentifier IS NULL", plan="Christchurch District Plan", licence="CC BY 4.0 (Christchurch City Council Open Data)"),
    dict(district="Far North District", url="https://maps.fndc.govt.nz/hosting/rest/services/PDP_Decisions/PDPDecisions_Zones_FNDC/MapServer/0",
         field="zone", plan="Far North Proposed District Plan, decisions version (subject to appeal)", licence="CC BY 4.0"),
    dict(district="New Plymouth District", url="https://services2.arcgis.com/JthOmqz8HxPqljUO/arcgis/rest/services/OpenData_Strategy_DistrictPlan_PartOperative/FeatureServer/51",
         field="Zone", plan="New Plymouth District Plan, part operative", licence="CC BY 4.0"),
    dict(district="Hastings District", url="https://services1.arcgis.com/8L3DQUzjrkgEmDpQ/arcgis/rest/services/OpenData_OperativeDistrictPlan_Zones/FeatureServer/39",
         field="Zone", code_field=("ReviewZone", r"^OS\d"),   # open space codes (OS2-17) named by their review zone
         plan="Hastings District Plan, operative", licence="CC BY 4.0 (Hastings District Council)"),
    dict(district="Marlborough District", url="https://gis.marlborough.govt.nz/server/rest/services/OpenData/OpenData5/MapServer/18",
         field="ZoningCodeLabel", plan="Proposed Marlborough Environment Plan, as amended by decisions", licence="CC BY 4.0"),
    dict(district="Gisborne District", url="https://services7.arcgis.com/8G10QCd84QpdcTJ9/arcgis/rest/services/plan_zones/FeatureServer/0",
         field="ZONE", plan="Tairāwhiti Resource Management Plan", licence="CC BY 4.0 (Gisborne District Council)"),
    dict(district="Western Bay of Plenty District", url="https://map.westernbay.govt.nz/arcgisext/rest/services/District_Plan_WFS/MapServer/66",
         field="CS_PAR_ZONE", plan="Western Bay of Plenty District Plan", licence="CC BY 4.0"),
    dict(district="Taupo District", url="https://services7.arcgis.com/S7DHOirgbYgdtrbR/arcgis/rest/services/Zone_NPS_view/FeatureServer/0",
         field="Zone", where="Status='Operative'", plan="Taupō District Plan, operative zones",
         licence='CC BY 4.0 (Taupō District Council; the council asks for: "This work is a derivative of the Taupō District Plan.", data.govt.nz, read 3 Dec 2026)'),
    dict(district="Waipa District", url="https://services9.arcgis.com/OsxSXqmTWVTZQ9ie/arcgis/rest/services/WaipaDistrictPlan_Zones/FeatureServer/0",
         field="Zone", where="Type IN ('Z', 'RP')", plan="Waipā District Plan", licence="CC BY 4.0"),   # RP: reserves the zones leave as holes
    dict(district="Manawatu District", url="https://services9.arcgis.com/CzWZ8m5FuciqBibe/arcgis/rest/services/District_Plan_Zones/FeatureServer/0",
         field="zone", plan="Manawatū District Plan", licence="CC BY 4.0"),
    dict(district="Tararua District", url="https://services-ap1.arcgis.com/ry1jWJjaLhqVCFK6/arcgis/rest/services/TRR_Planning/FeatureServer/0",
         field="Zoning", plan="Tararua District Plan", licence="CC BY 4.0 (Tararua District Council)"),
    dict(district="Upper Hutt City", url="https://maps.upperhutt.govt.nz/arcgis/rest/services/District_Plan_Zones/FeatureServer/0",
         field="Zone", plan="Upper Hutt District Plan", licence="CC BY 4.0 (Upper Hutt City Council)"),
    dict(district="South Waikato District", url="https://services9.arcgis.com/pQ2VGNXWHZ4WkdmW/arcgis/rest/services/Plan_Zones/FeatureServer/1",
         field="ZONE_DESC", plan="South Waikato District Plan",
         licence="CC BY 4.0; the service adds that its information may not be used for the purposes of any legal disputes"),
    dict(district="Tasman District", url="https://gispublic.tasman.govt.nz/server/rest/services/OpenData/OpenData_Planning_TRMPLand_Zones/MapServer/3",
         field="ZONES", plan="Tasman Resource Management Plan",
         licence="CC BY 4.0 (Tasman District Council; data.govt.nz and the council's GeoHub, found 3 Dec 2026, T-133)"),
    dict(district="Rotorua District", url="https://services6.arcgis.com/NIWVPpy3nWPIOE2J/arcgis/rest/services/Zoning/FeatureServer/0",
         field="Type", where="Type NOT IN ('Road Buffer', 'Road Parcel')", plan="Rotorua District Plan, operative (2016)",
         licence="CC BY 4.0 NZ (Rotorua Lakes Council's own ArcGIS item, updated June 2024; found 3 Dec 2026, T-133)"),
    dict(district="Hurunui District", url=ECAN, field="Zone_Description", where="Source='Hurunui'",
         plan="Hurunui District Plan, operative (2018), as compiled by Environment Canterbury", licence=ECAN_LICENCE),
    dict(district="Ashburton District", url=ECAN, field="Zone_Description", where="Source='Ashburton'",
         plan="Ashburton District Plan, operative (2014), as compiled by Environment Canterbury", licence=ECAN_LICENCE),
    dict(district="Waitaki District", url=ECAN, field="Zone_Description", where="Source='Waitaki' AND Zone_Type='ZONE'",
         plan="Waitaki District Plan, operative (2010), as compiled by Environment Canterbury", licence=ECAN_LICENCE),
    dict(district="Rangitikei District", url="https://services8.arcgis.com/rH83DoI7Xdq2nG28/arcgis/rest/services/EPLAN_zones_2024/FeatureServer/48",
         field="Zone", plan="Rangitīkei District Plan, ePlan zones (2024)",
         licence="CC BY 4.0 (Rangitīkei District Council; data.govt.nz rdc-eplan-zones, updated Dec 2026; found 3 Dec 2026, T-133)"),
    # NAME holds the Planning Standards codes ("GRZ", "SPZ(KN)"): published under their Standards names (codes=True)
    dict(district="Waimakariri District", url="https://gisservices.waimakariri.govt.nz/arcgis/rest/services/District_Plan_2025/District_Plan_Decisions_Zones_2025/MapServer/11",
         field="NAME", codes=True, plan="Waimakariri District Plan, decisions version (2025)",
         licence='CC BY 4.0 ("Licensed under Creative Commons Attribution 4.0 International by Waimakariri District Council.", '
                 'the service\'s licence field, read 5 Dec 2026, T-133; the layer\'s description calls the data illustrative and indicative only)'),
]

# Not used, and why (Nov 2026): Waimakariri's older open layer ("Zones Query Layer", appeals version) covered 23.5% of
# the district's parcels (replaced by its 2025 decisions layer above, 5 Dec); Auckland's licence restricts copying and Wellington City's 2024
# zones carry no open licence (both wait for the councils, T-35); Whakatāne's open layer is from 2016 and its server did
# not answer (19 Nov).

# zone codes of the National Planning Standards (2019), as some councils publish them (Waimakariri: "GRZ")
NPS_CODES = {"GRZ": "General Residential Zone", "MRZ": "Medium Density Residential Zone", "HRZ": "High Density Residential Zone",
             "LRZ": "Low Density Residential Zone", "LLRZ": "Large Lot Residential Zone", "SETZ": "Settlement Zone",
             "RLZ": "Rural Lifestyle Zone", "GRUZ": "General Rural Zone", "RPROZ": "Rural Production Zone",
             "OSZ": "Open Space Zone", "NOSZ": "Natural Open Space Zone", "SARZ": "Sport and Active Recreation Zone",
             "CMUZ": "Commercial Zone", "LCZ": "Local Centre Zone", "NCZ": "Neighbourhood Centre Zone", "TCZ": "Town Centre Zone",
             "MCZ": "Metropolitan Centre Zone", "CCZ": "City Centre Zone", "LFRZ": "Large Format Retail Zone", "MUZ": "Mixed Use Zone",
             "GIZ": "General Industrial Zone", "LIZ": "Light Industrial Zone", "HIZ": "Heavy Industrial Zone", "SPZ": "Special Purpose Zone",
             "MPZ": "Māori Purpose Zone", "FUZ": "Future Urban Zone"}


# special purpose sub-zones named only where the code alone says which (Waimakariri's SPZ(KN), SPZ(KR), SPZ(MCC),
# SPZ(PBKR), SPZ(PR) and SPZ(RA) keep their codes: their names are not in the layer, and none is guessed)
SPZ_CODES = {"HOS": "Hospital"}


def expand(code):
    """'SPZ(KN)' -> 'Special Purpose Zone (KN)', 'SPZ(HOS)' -> 'Special Purpose Zone (Hospital)'; a name that is not a
    code is returned as it is."""
    m = re.fullmatch(r"([A-Z]{2,6})\s*(?:\((.*)\))?", (code or "").strip())
    if not m or m.group(1) not in NPS_CODES: return code
    sub = (m.group(2) or "").strip()
    if m.group(1) == "SPZ": sub = SPZ_CODES.get(sub, sub)
    return NPS_CODES[m.group(1)] + (f" ({sub})" if sub else "")



# the 31 zones of the National Planning Standards (2019, updated 2022), Standard 8 table 13, by their zone_class group
STANDARD_ZONES = {
    "residential": ["Large Lot Residential", "Low Density Residential", "General Residential", "Medium Density Residential",
                    "High Density Residential", "Settlement"],
    "rural": ["General Rural", "Rural Production", "Rural Lifestyle"],
    "business": ["Neighbourhood Centre", "Local Centre", "Commercial", "Large Format Retail", "Mixed Use", "Town Centre",
                 "Metropolitan Centre", "City Centre"],
    "industrial": ["Light Industrial", "General Industrial", "Heavy Industrial"],
    "open space": ["Natural Open Space", "Open Space", "Sport and Active Recreation"],
    "special purpose": ["Airport", "Corrections", "Future Urban", "Hospital", "Māori Purpose", "Port", "Stadium",
                        "Tertiary Education"]}
_STD_WORDS = {frozenset(z.lower().replace("ā", "a").split()): z + " Zone" for zs in STANDARD_ZONES.values() for z in zs}
STANDARD_CLASS = {z + " Zone": c for c, zs in STANDARD_ZONES.items() for z in zs}


def _words(t):
    t = re.sub(r"\bspeci(?:al|fic) purpose\b|\bzone\b|[^a-z ]", " ", t.lower().replace("ā", "a"))
    return frozenset(t.split())


def zone_standard(name):
    """The Planning Standards zone a plan's zone name is, by name only: the Standards name or code in any word order,
    with "Special/Specific Purpose" and "Zone" left aside, optionally followed by a sub-zone ("Māori Purpose - Rural",
    "Hospital Zone (Wairau)"). None for a plan's own zone ("Residential Suburban", "Urban Residential 2"): the plan has
    not moved to the Standards, and no equivalence is guessed (T-133)."""
    t = tidy(expand(name or "")).strip()
    if not t: return None
    if (w := _STD_WORDS.get(_words(t))): return w
    head = re.split(r"\s+-\s+|\s*\(", t, maxsplit=1)[0]
    if head != t and (w := _STD_WORDS.get(_words(head))): return w
    for part in re.split(r"\s+-\s+", t)[1:2]:   # "Special Purpose - Port Zone"
        if (w := _STD_WORDS.get(_words(part))): return w
    return None

# broad classes for comparing councils, first match wins; the council's own zone name is always published as well
# (reviewed 18 Nov: "Transport" had matched "sport", "Industrial Park" and "Road Reserve" open space, "Kororāreka Russell
# Township" business; villages, Coastal Environment and nature zones were "other"; rural lifestyle was split)
CLASSES = [("industrial", r"industr"),
           ("infrastructure", r"\btransport\b|\broads?\b|\brail|\bairport|\bports?\b|designat|^desig|infrastructure|utility|mineral extraction"),
           ("special purpose", r"speci(fic|al) purpose|papak[aā]inga|m[aā]ori purpose|school|hospital|tertiary|education|golf|marina|major facilit|research|innovation|enterprise"),
           ("rural", r"rural|farm|horticult|production|forest|coastal environment|lifestyle"),
           ("open space", r"open space|reserve|recreation|\bpark\b|conservation|natural|nature|cemetery|\bsports?\b|^os\d"),
           ("residential", r"residen|living|settlement|housing|urban|village|township|special character"),
           ("business", r"business|commercial|centre|center|\btown\b|retail|mixed use|city centre|central area")]


def tidy(name):
    """A zone name as published, made readable: underscores to spaces, a name repeated twice once."""
    t = re.sub(r"\s+", " ", (name or "").replace("_", " ")).strip()
    h = len(t) // 2
    return t[:h] if len(t) % 2 == 0 and t[:h] == t[h:] else t


def zone_class(name):
    t = tidy(name).lower()
    head = re.sub(r"\s+deferred\b.*$", "", t)   # "Rural 1 deferred Residential" (Tasman): rural until the deferral lifts,
    if head != t and _cls(head) not in ("other", None): t = head   # but "Haumoana Te Awanga Deferred Residential" stays residential
    return _cls(t)


def _cls(t):
    for cls, pat in CLASSES:
        if re.search(pat, t): return cls
    return "other" if t.strip() else None


def fetch_all(out, sources=SOURCES):
    """Download every source to OUT/zoning.parquet and describe them in OUT/zoning.json. A source that cannot be read
    is recorded as failed and left out: its district's parcels lack zoning that month, which the monthly comparison
    sees as more empty values and holds for a person (D-27). Fails only if none can be read."""
    import arcgis, pyarrow as pa, pyarrow.parquet as pq
    from provenance import utc_now
    rows = dict(district=[], zone=[], wkb=[], xmin=[], ymin=[], xmax=[], ymax=[]); meta = {}
    for s in sources:
        t0 = time.time()
        fields = s["field"] + ("," + s["code_field"][0] if s.get("code_field") else "")
        try: feats = arcgis.query_all(s["url"], dict(where=s.get("where", "1=1"), outFields=fields, outSR=2193), workers=2)
        except Exception as e:
            meta[s["district"]] = dict(url=s["url"], plan=s["plan"], failed=str(e)[:300], fetched=utc_now())
            print(s["district"], "FAILED:", str(e)[:200], flush=True); continue
        n = 0
        for f in feats:
            props = f.get("properties") or {}
            name = (props.get(s["field"]) or "").strip()
            if s.get("codes"): name = expand(name)
            if s.get("code_field") and re.match(s["code_field"][1], name) and (props.get(s["code_field"][0]) or "").strip():
                name = f'{props[s["code_field"][0]].strip()} ({name})'   # "Open Space (OS2-17)"
            name = tidy(name)
            if not f.get("geometry") or not name: continue
            g = shapely.make_valid(shape(f["geometry"]))
            if g.is_empty: continue
            b = g.bounds
            rows["district"].append(s["district"]); rows["zone"].append(name); rows["wkb"].append(shapely.to_wkb(g))
            for k, v in zip(("xmin", "ymin", "xmax", "ymax"), b): rows[k].append(v)
            n += 1
        if n == 0:
            meta[s["district"]] = dict(url=s["url"], plan=s["plan"], failed="no zones read", fetched=utc_now()); continue
        meta[s["district"]] = dict(url=s["url"], plan=s["plan"], licence=s["licence"], field=s["field"], where=s.get("where"),
                                   fetched=utc_now(), features=n, seconds=round(time.time() - t0))
        print(s["district"], meta[s["district"]], flush=True)
    if not rows["zone"]: raise RuntimeError("no council zoning could be read")
    os.makedirs(out, exist_ok=True)
    pq.write_table(pa.table(dict(rows, wkb=pa.array(rows["wkb"], pa.binary()))), os.path.join(out, "zoning.parquet"), compression="zstd")
    json.dump(meta, open(os.path.join(out, "zoning.json"), "w"), indent=1)
    return meta


def load(path, bbox=None):
    """[(geometry, district, zone)] from zoning.parquet, within bbox if given."""
    import pyarrow.dataset as ds
    d = ds.dataset(path)
    f = None
    if bbox:
        x0, y0, x1, y1 = bbox
        f = (ds.field("xmin") <= x1) & (ds.field("xmax") >= x0) & (ds.field("ymin") <= y1) & (ds.field("ymax") >= y0)
    t = d.to_table(filter=f)
    gs = shapely.from_wkb(t.column("wkb").to_numpy(zero_copy_only=False))
    return list(zip(gs, t.column("district").to_pylist(), t.column("zone").to_pylist()))


MIN_SHARE = 50   # a zone must cover at least half the parcel: slivers of a neighbouring zone set nothing (review, 18 Nov)


def zone_columns(parcels, zones, meta, overlap, districts=None, min_share=MIN_SHARE):
    """Per parcel: dict(zone, zone_share_pct, zone_class, zone_standard, zone_plan). The zone covering most of the parcel, counting
    only the parcel's own council's zones (districts: its territorial_authority; a neighbour's layer can reach over the
    boundary) and each zone's pieces merged, so duplicate or overlapping polygons are not counted twice. Empty where no
    published zoning reaches the parcel or no zone covers half of it."""
    tree = STRtree([g for g, _, _ in zones]) if zones else None
    out = []
    for k, (g, _, _) in enumerate(parcels):
        best, area = None, 0.0
        own = districts[k] if districts is not None else None
        if tree is not None and g.area > 0:
            by = {}
            for i in tree.query(g):
                zg, d, z = zones[int(i)]
                if districts is not None and d != own: continue
                piece = overlap(g, zg)
                if piece.area > 0: by.setdefault((d, z), []).append(piece)
            if by:
                areas = {key: (shapely.union_all(ps).area if len(ps) > 1 else ps[0].area) for key, ps in by.items()}
                best, area = max(areas.items(), key=lambda kv: kv[1])
                if 100.0 * area / g.area < min_share: best = None
        if best is None:
            out.append(dict(zone=None, zone_share_pct=None, zone_class=None, zone_standard=None, zone_plan=None)); continue
        d, z = best
        out.append(dict(zone=z, zone_share_pct=round(min(100.0, 100.0 * area / g.area), 1), zone_class=zone_class(z),
                        zone_standard=zone_standard(z), zone_plan=meta.get(d, {}).get("plan")))
    return out


if __name__ == "__main__":
    fetch_all(sys.argv[1])
