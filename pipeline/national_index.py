"""National index (T-100, D-21): one row per parcel anywhere in New Zealand, from LINZ data only.

Tier 1 of the national MVP (docs/proposals/2026-11-09-national-mvp.md). Built tile by tile (40 km squares on the
NZTM grid) so the same code runs for one region or the whole country. For each tile:

- parcels: LINZ NZ Primary Parcels whose representative point lies in the tile (each parcel in exactly one tile),
  without road, water and seabed parcels (EXCLUDE_INTENTS);
- vector columns (vector_columns): area and shape, titles and their types, LINZ building outlines, addresses, road
  frontage (boundary shared with road parcels) and distance to the coast (mean high water springs);
- elevation columns (elevation_columns): from LINZ's national 1 m DEM read at 10 m, gaps filled from the 8 m contour
  DEM (district_flow.mosaic), over the tile plus MARGIN: ground height, slope, flat, steep and low-lying shares, the
  share from LiDAR, and the largest upslope area (D8), flagged when it may reach past the margin.

Vector data comes from LINZ's own public ArcGIS services (no key), each the same dataset as the LINZ Data Service
layer named in LAYERS, under CC BY 4.0. Nothing about owners is read (D-12, D-15).

Usage: see the end of this file (one region, or New Zealand in shares for GitHub jobs: T-102). Writes OUT_DIR/index.parquet,
OUT_DIR/provenance.json and OUT_DIR/run.json (time and size); raw downloads are cached under OUT_DIR/cache.
"""
import datetime as dt, gzip, hashlib, json, math, os, sys, time
import numpy as np, pandas as pd, shapely
from shapely import STRtree, wkb
from shapely.geometry import shape, box
from shapely.ops import unary_union

import arcgis
import overlays as ov
from provenance import utc_now

SVC = "https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/"
LDS = "https://data.linz.govt.nz/layer/"
LICENCE = "LINZ, CC BY 4.0"
# name: (service, fields, LINZ Data Service layer)
LAYERS = dict(
    parcels=("LINZ_NZ_Primary_Parcels", "id,appellation,parcel_intent,topology_type,land_district,titles,survey_area,calc_area", 50823),
    titles=("LINZ_NZ_Property_Titles", "title_no,status,type", 50804),          # never owners or number_owners
    buildings=("LINZ_NZ_Building_Outlines", "building_id,use_,capture_source_to", 101290),
    addresses=("LINZ_NZ_Addresses", "address_id,full_address,address_number,suburb_locality,town_city,territorial_authority", 105689),
    coast=("LINZ_NZ_Coastline_Mean_High_Water_Springs", "id", None),            # LDS layer number to confirm
    lakes=("NZ_Lake_Polygons_Topo_1_50k", "t50_fid", None),                     # Topo50 lakes (T-113)
    rivers=("LINZ_NZ_River_Name_Polygons_Pilot", "river_section_id", None),     # river areas (T-113)
    land=("LINZ_NZ_Coastline", "id", None),                                     # land outline (Topo50): the sea is outside it (T-115)
    nonprimary=("(bulk download only)", "id,parcel_intent", 50782),             # easements and land covenants (T-102)
    localities=("LINZ_NZ_Suburbs_and_Localities", "id,territorial_authority", None),  # districts, nationally (T-102)
)
KEYS = dict(parcels="id", titles="title_no", buildings="building_id", addresses="address_id", coast="id", lakes="t50_fid", rivers=None, land="id", localities="id", nonprimary="id")
EXCLUDE_INTENTS = ov.NOT_PRIMARY_INTENTS | {"Common Marine and Coastal Area (Sec 237A(1)(b) RM Act)", "Riverbed", "Streambed"}
# a parcel belongs to a region if its point lies within this distance of the region's boundary polygons, which follow
# a simplified coast: shore and island parcels fell just outside (T-108)
REGION_MARGIN = 1000.0
COAST_BAND = 300.0
TILE = 40000.0
ORIGIN = (1000000.0, 4700000.0)
MARGIN = 5000.0          # elevation read this far beyond the tile, so catchments are whole for nearly every parcel
COAST_MAX = 10000.0      # coast distance searched to here; beyond it the distance is left empty and coast_over_10km set
RES = 10.0
WORKERS = 8           # pages fetched in parallel from LINZ's services
FLAT_DEG, STEEP_DEG, LOW_M = 5.0, 15.0, 5.0

GW_TA = "https://mapping.gw.govt.nz/arcgis/rest/services/Region_basemap_P/MapServer/1"
REGIONS = dict(wellington=dict(
    name="Greater Wellington (its eight districts and cities; the small part of Tararua District in the region is left out)",
    url=GW_TA, where="1=1", licence="Stats NZ district polygons, CC BY 4.0, via GWRC"))


def tiles_for(bounds):
    """Tile boxes (x0, y0, x1, y1) covering bounds."""
    i0, i1 = int((bounds[0] - ORIGIN[0]) // TILE), int((bounds[2] - ORIGIN[0]) // TILE)
    j0, j1 = int((bounds[1] - ORIGIN[1]) // TILE), int((bounds[3] - ORIGIN[1]) // TILE)
    return [(ORIGIN[0] + i * TILE, ORIGIN[1] + j * TILE, ORIGIN[0] + (i + 1) * TILE, ORIGIN[1] + (j + 1) * TILE)
            for j in range(j0, j1 + 1) for i in range(i0, i1 + 1)]


def in_tile(pt, t):
    """Half-open, so a point on a shared edge belongs to one tile only."""
    return t[0] <= pt.x < t[2] and t[1] <= pt.y < t[3]


# the land outline is a few very large polygons: the service limits those per minute, so one request at a time,
# simplified to 5 m: well within its 1:50k accuracy (about 25 m), and 9 s a tile rather than minutes (T-115)
FETCH_OPTS = dict(land=dict(workers=1, maxAllowableOffset=5), localities=dict(workers=2, maxAllowableOffset=1))


BULK = os.environ.get("NI_BULK")   # a folder from bulk.py: read layers from it, never from LINZ's services (T-102)


def fetch_bulk(layer, bbox, where="1=1"):
    """Features of a layer intersecting bbox from the bulk folder: (features, provenance entry). The only `where` the
    index uses picks road parcels."""
    import pyarrow.dataset as ds
    manifest = json.load(open(os.path.join(BULK, "manifest.json")))
    if layer == "titles":   # bulk.py counted each parcel's titles and kept no title reference (T-106)
        m = manifest.get("titles", {})
        return [], dict(url=m.get("url"), source="counted per parcel in the bulk download; no title references kept",
                        fetched=m.get("fetched"), features=0, licence=LICENCE)
    x0, y0, x1, y1 = bbox
    f = (ds.field("xmin") <= x1) & (ds.field("xmax") >= x0) & (ds.field("ymin") <= y1) & (ds.field("ymax") >= y0)
    if where == "parcel_intent='Road'": f = f & (ds.field("parcel_intent") == "Road")
    elif where != "1=1": raise ValueError(f"bulk fetch cannot apply where={where!r}")
    t = ds.dataset(os.path.join(BULK, layer + ".parquet")).to_table(filter=f)
    cols = [c for c in t.column_names if c not in ("wkb", "xmin", "ymin", "xmax", "ymax")]
    props = t.select(cols).to_pylist(); gs = shapely.from_wkb(t.column("wkb").to_numpy(zero_copy_only=False))
    feats = [dict(geometry=g, properties=p) for g, p in zip(gs, props)]
    m = manifest[layer]
    feats, repeats, differ = once_each(feats, KEYS[layer])
    url, source = m["url"], m["source"]
    if layer == "parcels" and where == "parcel_intent='Road'" and "Road" in (m.get("from_service") or []):
        # road parcels are not in LINZ's export: bulk.py took them from the parcel service (review 27)
        url, source = SVC + LAYERS["parcels"][0] + "/FeatureServer/0", "LINZ ArcGIS parcel service, road parcels in 80 km blocks (not in the export)"
    return feats, dict(url=url, source=source, features=len(feats), repeated_records=repeats,
                       repeated_with_other_values=differ, fetched=m["fetched"], licence=LICENCE)


def fetch(layer, bbox, cache, where="1=1"):
    """GeoJSON features of a LINZ layer intersecting bbox, cached gzipped; (features, provenance entry)."""
    if BULK: return fetch_bulk(layer, bbox, where)
    svc, fields, lds = LAYERS[layer]
    # the fetch options (detail) are part of the key, so a cached download is never reused at another detail (T-117)
    key = hashlib.sha256(json.dumps([layer, [round(v) for v in bbox], where, FETCH_OPTS.get(layer, {})], sort_keys=True).encode()).hexdigest()[:16]
    path = os.path.join(cache, f"{layer}-{key}.json.gz")
    if os.path.exists(path):
        d = json.load(gzip.open(path, "rt"))
    else:
        t0 = time.time()
        feats = arcgis.query_all(SVC + svc + "/FeatureServer/0", dict(
            where=where, geometry=",".join(str(round(v)) for v in bbox), geometryType="esriGeometryEnvelope", inSR=2193,
            spatialRel="esriSpatialRelIntersects", outFields=fields, outSR=2193,
            **{k: v for k, v in FETCH_OPTS.get(layer, {}).items() if k != "workers"}), workers=FETCH_OPTS.get(layer, {}).get("workers", WORKERS))
        d = dict(features=feats, fetched=utc_now(), seconds=round(time.time() - t0, 1))
        os.makedirs(cache, exist_ok=True)
        json.dump(d, gzip.open(path + ".tmp", "wt")); os.replace(path + ".tmp", path)
    feats, repeats, differ = once_each(d["features"], KEYS[layer])
    return feats, dict(url=SVC + svc + "/FeatureServer/0", same_as=(LDS + str(lds)) if lds else None,
                       features=len(feats), repeated_records=repeats, repeated_with_other_values=differ,
                       fetched=d["fetched"], licence=LICENCE)


def once_each(feats, key):
    """(features with one record per key, records dropped, of those how many had other attribute values). LINZ's
    ArcGIS copies hold some parcels and buildings twice: parcels with the same values and shapes differing by under
    0.1 m² (1,368 in Wellington City), buildings with the same shape, one copy's use_ "Unknown" and the other's empty
    (433 in Greater Wellington; T-100). The first record is kept."""
    seen, out, repeats, differ = {}, [], 0, 0
    for f in feats:
        k = f["properties"].get(key)
        if k is None: out.append(f); continue
        if k in seen:
            repeats += 1; differ += seen[k]["properties"] != f["properties"]
            continue
        seen[k] = f; out.append(f)
    return out, repeats, differ


def geoms(feats):
    out = []
    for f in feats:
        if not f.get("geometry"): continue
        g = f["geometry"] if isinstance(f["geometry"], shapely.Geometry) else shape(f["geometry"])   # bulk: already a shape
        out.append((ov.repaired(g) if g.geom_type in ("Polygon", "MultiPolygon") else g, f["properties"]))
    return out


def select_parcels(feats, tile, region=None):
    """[(geometry, properties, representative point)] of the tile's own parcels."""
    out = []
    for g, p in geoms(feats):
        if p.get("parcel_intent") in EXCLUDE_INTENTS or g.is_empty: continue

        rp = g.representative_point()
        if in_tile(rp, tile) and (region is None or region.contains(rp)):   # region: already grown by REGION_MARGIN
            out.append((g, p, rp))
    return out


def current_titles(feats):
    """{title number: properties} of current titles: live, and partly cancelled (PRTC), which still apply to the land
    that remains (T-108)."""
    return {f["properties"]["title_no"]: f["properties"] for f in feats if f["properties"].get("status") in ("LIVE", "PRTC")}


def _date(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).date().isoformat() if ms else None


def _ms(v):
    """A date as milliseconds since 1970: the services give milliseconds, LINZ's export a date such as '2021-01-27'."""
    if v is None or v == "": return None
    if isinstance(v, (int, float)): return v
    d = dt.datetime.fromisoformat(str(v)[:10]).replace(tzinfo=dt.timezone.utc)
    return int(d.timestamp() * 1000)


def overlap(a, b):
    """a ∩ b, with each cut first to the box the two share: the same result, without walking the whole outline of a
    national park or a great lake for each small shape that meets it (T-102)."""
    x0, y0, x1, y1 = max(a.bounds[0], b.bounds[0]), max(a.bounds[1], b.bounds[1]), min(a.bounds[2], b.bounds[2]), min(a.bounds[3], b.bounds[3])
    if x0 >= x1 or y0 >= y1: return shapely.Polygon()   # apart, or touching only: no area in common
    # the box is widened by 1 m: GEOS's box clip can return nothing for a shape whose edge lies on the box's edge (a
    # rectangular building filling its own box lost all its area in the 15 Nov build: 4 parcels), and a ∩ b lies inside
    # the shared box either way
    x0, y0, x1, y1 = x0 - 1, y0 - 1, x1 + 1, y1 + 1
    return shapely.clip_by_rect(a, x0, y0, x1, y1).intersection(shapely.clip_by_rect(b, x0, y0, x1, y1))


def frontage(g, own_id, road_tree, road_buf, nb_tree, nb):
    """Length of g's boundary within 1 m of a road parcel (road parcels often sit 0.2-0.4 m off the lot line), less the
    short pieces, up to 1.5 m, where a side boundary with another land parcel runs into the road: the ends of the
    frontage. Longer stretches are kept, so messy surveys (a road a little off a lot's side, a thin reserve strip
    between lot and road) can lengthen a frontage but never empty it (T-111, T-112)."""
    # roads and neighbours are cut to the parcel's surroundings first (its box plus 1 m, more than any distance used
    # here), which changes nothing in the result: thickening the whole outline of a national park for each of the
    # parcels beside it took half an hour in one Fiordland tile (T-102)
    x0, y0, x1, y1 = g.bounds; here = lambda q: shapely.clip_by_rect(q, x0 - 1, y0 - 1, x1 + 1, y1 + 1)
    near = [here(road_buf[i]) for i in (road_tree.query(g) if road_tree else [])]
    near = [q for q in near if not q.is_empty]
    if not near: return 0.0, 0.0
    edge = g.boundary.intersection(unary_union(near))
    sides = [q for q in (nb[i][0] for i in (nb_tree.query(g.buffer(0.2)) if nb_tree else []) if nb[i][1] != own_id)]
    # each neighbour separately: one that shares only an end piece is a side; one sharing more (a strip along the
    # frontage) is not
    ends = [piece for piece in (edge.intersection(here(q).buffer(0.1)) for q in sides) if 0 < piece.length <= 1.5]
    if ends: edge = edge.difference(unary_union([x.buffer(0.01) for x in ends]))
    # the part reached only across a strip under 1 m wide (often a reserve that bars access): reported apart (T-113)
    thin = [q for q in sides if q.length and 2 * q.area / q.length < 1.0]
    via = edge.intersection(unary_union([here(q).buffer(0.1) for q in thin])).length if thin else 0.0
    return round(edge.length, 1), round(via, 1)


def water_shares(parcels, water, land):
    """Share (%) of each parcel under water, measured by area: the union of lake and river polygons and the sea, which
    is everything outside the land outline. A part both lake and sea counts once; no elevation grid is involved, so
    missing elevation data can never read as water (T-115). Unknown (None) where half the parcel or more is sea that no
    lake or river polygon covers: LINZ's 1:50,000 outline leaves out many islets and rocks, near the shore as well as far out
    (Kapiti Island's reefs, Tarahiki Island, the Snares), and neither it nor the elevation grid, which holds a flat sea
    surface offshore, can tell such a rock from the sea (T-121, T-123)."""
    import shapely
    from shapely import clip_by_rect
    wt = STRtree([g for g, _ in water]) if water else None
    # the land merged once per tile; a parcel wholly inside it (nearly all) has no sea, found in one prepared test, and
    # only the rest are cut, against the land clipped to their own box: per-parcel merging of a detailed coast (Auckland's
    # harbours) took hours (T-102)
    L = unary_union([g for g, _ in land]) if land else None
    if L is not None and L.is_empty: L = None
    if L is not None: shapely.prepare(L)
    inside = shapely.contains(L, np.array([g for g, _, _ in parcels], dtype=object)) if L is not None and parcels else np.zeros(len(parcels), bool)
    out = []
    for k, (g, _, _) in enumerate(parcels):
        if not g.area: out.append(None); continue
        if inside[k]: sea = shapely.Polygon()
        else:
            near = clip_by_rect(L, *g.bounds) if L is not None else None
            sea = g.difference(near) if near is not None and not near.is_empty else g
        wet = unary_union([overlap(g, water[i][0]) for i in wt.query(g)]) if wt is not None else None
        unproven = sea.difference(wet) if wet is not None and not wet.is_empty else sea   # sea no lake or river confirms
        if unproven.area >= 0.5 * g.area: out.append(None); continue
        allw = unary_union([sea] + ([wet] if wet is not None else []))
        out.append(round(min(100.0, 100 * allw.area / g.area), 1))
    return out


BIG_M2 = 100_000.0   # from this area a parcel can reach past the elevation window (tile plus 5 km)
NO_DISTRICT = "Area outside Territorial Authority"   # LINZ's name for land in no district (offshore islands)
ADDRESS_NEAR_M = 1000.0


DISTRICTS_DIR = os.environ.get("NI_DISTRICTS")   # districts.py's folder: official boundaries from Stats NZ (review 26)
_OFFICIAL = None


def official_districts():
    """[(geometry, name)] of Stats NZ's district boundaries, or [] when the build has none."""
    global _OFFICIAL
    if _OFFICIAL is None:
        f = os.path.join(DISTRICTS_DIR, "districts.parquet") if DISTRICTS_DIR else None
        if f and os.path.exists(f):
            t = pd.read_parquet(f); _OFFICIAL = list(zip(shapely.from_wkb(t.wkb.tolist()), t.name.tolist()))
        else: _OFFICIAL = []
    return _OFFICIAL


BUILDING_COLS = ("building_count", "building_m2", "building_cover_pct", "largest_building_m2", "buildings_captured_to")


SHORE_M = 100   # a parcel seaward of the official coastline takes a district within this distance (review 27)


def is_outside(name):
    return (name or "").strip().lower() == NO_DISTRICT.lower()


def official_meta():
    """The provenance of Stats NZ's district boundaries (districts.json: layer, title, url, fetched, licence, count)."""
    f = os.path.join(DISTRICTS_DIR, "districts.json") if DISTRICTS_DIR else None
    return json.load(open(f)) if f and os.path.exists(f) else dict(source="Stats NZ district boundaries")


def national_districts(parcels, rows, localities, addresses, official=()):
    """[(district, how it was decided)] per parcel for the national build (reviews 25, 26). First, with Stats NZ's
    official boundaries (official, from districts.py), every parcel whose point lies in one takes it ("boundary").
    Where none holds the parcel, or a build has no boundaries (LINZ publishes none on its open services), the district
    comes from LINZ's addresses, each of which names one, and its localities, which name every district they touch.
    In order (district_from):
    - "address": the parcel's own address;
    - "locality": a locality naming one district (one can reach a little over a boundary: Papamoa);
    - "nearby address": the nearest address within 1 km, where the locality names several districts or none;
    - "distant address": the nearest address naming one of the locality's districts, at any distance (large
      conservation parcels; in Greater Wellington these were the least reliable, see SOURCES.md);
    - "outside": LINZ's own "Area outside Territorial Authority" (offshore islands) with no address near;
    - None: no locality holds the parcel (the subantarctic islands).
    Measured against the official Greater Wellington boundaries in review 26 (SOURCES.md)."""
    ot = STRtree([g for g, _ in official]) if official else None
    lt = STRtree([g for g, _ in localities]) if localities else None
    named = [(g, p.get("territorial_authority")) for g, p in addresses if p.get("territorial_authority") and p.get("territorial_authority") != NO_DISTRICT]
    at = STRtree([g for g, _ in named]) if named else None
    by = {}
    for g, d in named: by.setdefault(d, []).append(g)
    trees = {d: STRtree(gs) for d, gs in by.items()}
    def nearest(rp, among=None, limit=None):
        best = None
        for d in (among if among is not None else [None]):
            t = at if d is None else trees.get(d)
            if t is None: continue
            i, dist = t.query_nearest(rp, max_distance=limit, return_distance=True)
            if len(i) and (best is None or dist[0] < best[0]): best = (float(dist[0]), named[int(i[0])][1] if d is None else d)
        return best[1] if best else None
    # Stats NZ's layer puts the sea in its "Area Outside Territorial Authority", so a reclaimed, foreshore or reef parcel
    # whose point lies seaward of its coastline lands there (10 Herd Street, Wellington: review 27). Such a parcel takes
    # the district it overlaps most, or the nearest within SHORE_M ("shore"); farther out it stays outside (Motiti)
    real = [(gg, n) for gg, n in official if not is_outside(n)]
    rt = STRtree([gg for gg, _ in real]) if real else None
    def shore(g):
        if rt is None: return None
        cands = [(overlap(g, real[int(i)][0]).area, real[int(i)][1]) for i in rt.query(g)]
        cands = [c for c in cands if c[0] > 0]
        if cands: return max(cands)[1]
        i, dist = rt.query_nearest(g, max_distance=SHORE_M, return_distance=True)
        return real[int(i[0])][1] if len(i) else None
    out = []
    for (g, _, rp), r in zip(parcels, rows):
        if ot is not None:
            hit = ot.query(rp, predicate="within")
            if len(hit):
                name = official[int(hit[0])][1]
                if is_outside(name):
                    near = shore(g)
                    if near: out.append((near, "shore")); continue
                out.append((NO_DISTRICT if is_outside(name) else name, "boundary")); continue   # one spelling
        own = r.get("territorial_authority")   # from vector_columns: the parcel's lowest-numbered address
        if own and own != NO_DISTRICT: out.append((own, "address")); continue
        names = [localities[int(i)][1] for i in lt.query(rp, predicate="within")] if lt is not None else []
        name = names[0] if names else None
        if name and "," not in name and name != NO_DISTRICT: out.append((name, "locality")); continue
        near = nearest(rp, limit=ADDRESS_NEAR_M)
        if near: out.append((near, "nearby address")); continue
        if name and "," in name:
            far = nearest(rp, among=[n.strip() for n in name.split(",")])
            if far: out.append((far, "distant address")); continue
        out.append((name, "outside") if name == NO_DISTRICT else (None, None))
    return out


def vector_columns(parcels, roads, titles, buildings, addresses, coast, tas=(), neighbours=()):
    """One dict per parcel. parcels: [(geometry, properties, representative point)]; roads, buildings, addresses, coast,
    tas: [(geometry, properties)]; titles: {title_no: properties}."""
    bt = STRtree([g for g, _ in buildings]) if buildings else None
    at = STRtree([g for g, _ in addresses]) if addresses else None
    road_buf = [g.buffer(1.0) for g, _ in roads]
    nb = [(g, p.get("id")) for g, p in neighbours]; nt = STRtree([g for g, _ in nb]) if nb else None
    rt = STRtree(road_buf) if road_buf else None
    ct = STRtree([g for g, _ in coast]) if coast else None
    tt = STRtree([g for g, _ in tas]) if tas else None
    rows = []
    for g, p, rp in parcels:
        a, per = g.area, g.length
        # the shape in a standard order first: where two smallest rectangles tie, the one found depended on the order of
        # the vertices, which LINZ's export and its service give the other way round (review 27)
        mrr = g.normalize().minimum_rotated_rectangle
        sides = [math.dist(*c) for c in zip(mrr.exterior.coords, list(mrr.exterior.coords)[1:])] if mrr.geom_type == "Polygon" else [0.0]
        tnos = [t.strip() for t in (p.get("titles") or "").split(",") if t.strip()]
        ttypes = sorted({titles[t]["type"] for t in tnos if t in titles and titles[t].get("type")})
        r = dict(parcel_id=p.get("id"), appellation=p.get("appellation"), parcel_intent=p.get("parcel_intent"),
                 land_district=p.get("land_district"),
                 area_m2=round(a, 1), survey_area_m2=p.get("survey_area"), perimeter_m=round(per, 1),
                 compactness=round(4 * math.pi * a / per ** 2, 3) if per else None,
                 width_m=round(min(sides), 1) if sides else None,
                 title_count=len(tnos), title_types=", ".join(ttypes) or None,
                 titles_not_found=sum(t not in titles for t in tnos),
                 rep_x=round(rp.x, 1), rep_y=round(rp.y, 1))
        if p.get("title_count") is not None:   # counted in the bulk download, which keeps no title references
            r.update(title_count=int(p["title_count"]), titles_not_found=int(p.get("titles_not_found") or 0))
        # buildings: area of outlines inside the parcel; a building is counted where at least half of it is inside
        bm2, n, big, cap = 0.0, 0, 0.0, None
        for i in (bt.query(g) if bt else []):
            b, bp = buildings[i]
            ia = overlap(g, b).area
            if ia <= 0: continue
            bm2 += ia
            if ia >= 0.5 * b.area: n += 1; big = max(big, b.area)
            cap = max(cap or 0, _ms(bp.get("capture_source_to")) or 0) or cap
        r.update(building_count=n, building_m2=round(bm2, 1), building_cover_pct=round(100 * bm2 / a, 1) if a else None,
                 largest_building_m2=round(big, 1) if n else None, buildings_captured_to=_date(cap))
        # addresses whose point lies in the parcel; the lowest number names it
        ads = [addresses[i][1] for i in (at.query(g, predicate="contains") if at else [])]
        ads.sort(key=lambda q: (q.get("address_number") or 0, q.get("full_address") or ""))
        r.update(address_count=len(ads), address=ads[0]["full_address"] if ads else None,
                 suburb_locality=ads[0].get("suburb_locality") if ads else None, town_city=ads[0].get("town_city") if ads else None)
        ta = [tas[i][1].get("NAME") for i in (tt.query(rp, predicate="within") if tt else [])]
        r["territorial_authority"] = ta[0] if ta else (ads[0].get("territorial_authority") if ads else None)
        # road frontage: the parcel's boundary within 0.1 m of a road parcel
        r["road_frontage_m"], r["road_frontage_via_strip_m"] = frontage(g, p.get("id"), rt, road_buf, nt, nb)
        if ct is not None:
            idx, dist = ct.query_nearest(g, max_distance=COAST_MAX, return_distance=True)
            d = float(dist.min()) if len(dist) else None
        else:
            d = None
        r.update(coast_distance_m=round(d, 1) if d is not None else None, coast_over_10km=d is None)
        rows.append(r)
    return rows


def slope_deg(Z, res=RES):
    gy, gx = np.gradient(Z, res)
    return np.degrees(np.arctan(np.hypot(gx, gy))).astype(np.float32)


def elevation_columns(parcels, Z, T, lidar, acc, trunc):
    """One dict per parcel from 10 m grids (Z ground, lidar mask, acc upslope area m², trunc flag), aligned to T. A
    parcel too small to hold a cell centre is read at its representative point (elevation_from 'point')."""
    from rasterio.features import rasterize
    H, W = Z.shape
    lab = rasterize(((g, i + 1) for i, (g, _, _) in enumerate(parcels)), out_shape=(H, W), transform=T, fill=0, dtype="int32")
    S = slope_deg(Z)
    m = (lab > 0) & np.isfinite(Z)
    df = pd.DataFrame(dict(l=lab[m], z=Z[m], s=S[m], li=lidar[m], acc=acc[m], tr=trunc[m]))
    df["flat"], df["steep"], df["low"] = df.s < FLAT_DEG, df.s > STEEP_DEG, df.z < LOW_M
    g = df.groupby("l")
    agg = g.agg(n=("z", "size"), zm=("z", "mean"), z0=("z", "min"), z1=("z", "max"), sm=("s", "mean"), s1=("s", "max"),
                flat=("flat", "mean"), steep=("steep", "mean"), low=("low", "mean"), li=("li", "mean"))
    top = df.sort_values("acc").groupby("l").tail(1).set_index("l")
    allc = np.bincount(lab.ravel(), minlength=len(parcels) + 1)
    rows = []
    for i, (geom, _, rp) in enumerate(parcels):
        k = i + 1
        if k in agg.index:
            a = agg.loc[k]
            rows.append(dict(ground_mean_m=round(a.zm, 1), ground_min_m=round(a.z0, 1), ground_max_m=round(a.z1, 1),
                             slope_mean_deg=round(a.sm, 1), slope_max_deg=round(a.s1, 1), flat_pct=round(100 * a.flat, 1),
                             steep_pct=round(100 * a.steep, 1), low_lying_pct=round(100 * a.low, 1),
                             lidar_pct=round(100 * a.li, 1), ground_cells=int(a.n),
                             # of the parcel's own cell centres; for a parcel of 10 ha or more with over a tenth of its area outside the
                             # elevation window (a national park), of the cells its area would hold. Small parcels are never
                             # judged by area: a 600 m² section holds 5 to 7 cell centres by chance (T-108, review 25)
                             ground_cells_pct=round(min(100.0, 100 * a.n / max(1, geom.area / (RES * RES) if geom.area >= BIG_M2 and allc[k] < 0.9 * geom.area / (RES * RES) else allc[k])), 1),
                             upslope_area_max_m2=float(round(top.loc[k, "acc"])), upslope_truncated=bool(top.loc[k, "tr"]),
                             elevation_from="cells"))
            continue
        c, r = ~T * (rp.x, rp.y)
        r, c = int(r), int(c)
        ok = allc[k] == 0 and 0 <= r < H and 0 <= c < W and np.isfinite(Z[r, c])
        rows.append(dict(ground_mean_m=round(float(Z[r, c]), 1) if ok else None,
                         ground_min_m=None, ground_max_m=None,
                         slope_mean_deg=round(float(S[r, c]), 1) if ok and np.isfinite(S[r, c]) else None, slope_max_deg=None,
                         flat_pct=None, steep_pct=None, low_lying_pct=None,
                         lidar_pct=(100.0 if lidar[r, c] else 0.0) if ok else None, ground_cells=0, ground_cells_pct=0.0,
                         upslope_area_max_m2=float(round(acc[r, c])) if ok and np.isfinite(acc[r, c]) else None,
                         upslope_truncated=bool(trunc[r, c]) if ok else None, elevation_from="point" if ok else None))
    return rows


def elevation_grid(tile):
    """Ground, transform, provenance, LiDAR mask, upslope area and truncation over the tile plus MARGIN."""
    import district_flow as DF, flow
    bb = (tile[0] - MARGIN, tile[1] - MARGIN, tile[2] + MARGIN, tile[3] + MARGIN)
    Z, T, prov, L = DF.mosaic(bbox=bb, res=RES, lidar_mask=True)
    edge = np.zeros(Z.shape, bool); edge[0, :] = edge[-1, :] = edge[:, 0] = edge[:, -1] = True  # the sea is an outlet
    acc, tr, _ = flow.flow_routing(Z, T, inflow=edge) if np.isfinite(Z).any() else (np.full(Z.shape, np.nan), np.zeros(Z.shape, bool), None)
    return Z, T, prov, L, acc, tr


STAGES = os.environ.get("NI_STAGES")
REDO = {x.strip() for x in os.environ.get("NI_REDO", "vector,elevation").split(",") if x.strip()}


def save_stage(path, rows):
    # saved halves are uploaded with the share, where anyone signed in to GitHub can fetch them: never title
    # references or types (D-15, D-17, T-106)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pd.DataFrame(rows).drop(columns=["titles", "title_types"], errors="ignore").to_parquet(path + ".tmp", index=False, compression="zstd")
    os.replace(path + ".tmp", path)


def load_stage(path, parcels):
    """The saved rows for exactly these parcels, in their order, or None if the file is missing or holds other parcels
    (then the half is worked out again)."""
    if not os.path.exists(path): return None
    df = pd.read_parquet(path)
    ids = [p.get("id") for _, p, _ in parcels]
    if len(df) != len(ids) or set(df.parcel_id.tolist()) != set(ids): return None
    recs = df.astype(object).where(df.notna(), None).set_index("parcel_id", drop=False).to_dict("index")
    return [dict(recs[i]) for i in ids]


def index_tile(tile, cache, region=None, tas=None):
    """(rows, provenance) for one tile. tas: district polygons [(geometry, {"NAME": ...})]; None takes them from LINZ's
    suburbs and localities, each of which names its district (the national build, T-102)."""
    t0 = time.time()
    pf, pp = fetch("parcels", tile, cache)
    parcels = select_parcels(pf, tile, region)
    prov = dict(tile=list(tile), parcels=pp)
    if not parcels: return [], dict(prov, rows=0, seconds=round(time.time() - t0, 1))
    bs = np.array([g.bounds for g, _, _ in parcels])
    win = (bs[:, 0].min() - 30, bs[:, 1].min() - 30, bs[:, 2].max() + 30, bs[:, 3].max() + 30)
    national = tas is None
    # stages (T-102): with NI_STAGES set, a national tile's two halves are saved there (vector-X_Y.parquet: everything
    # from the vector layers; elev-X_Y.parquet: the elevation columns), and a half not named in NI_REDO is read back
    # instead of worked out again, so a fix to one half does not redo the other
    stage = bool(STAGES) and national and region is None
    sfile = lambda half: os.path.join(STAGES, f"{half}-{int(tile[0])}_{int(tile[1])}.parquet")
    af = None

    def vector_stage():
        if national:
            lf_, prov["localities"] = fetch("localities", win, cache)
            loc = [(g, p.get("territorial_authority")) for g, p in geoms(lf_) if p.get("territorial_authority")]
        rf, prov["roads"] = fetch("parcels", win, cache, where="parcel_intent='Road'")
        tf, prov["titles"] = fetch("titles", win, cache)
        bf, prov["buildings"] = fetch("buildings", win, cache)
        af, prov["addresses"] = fetch("addresses", win, cache)
        cf, prov["coast"] = fetch("coast", (win[0] - COAST_MAX, win[1] - COAST_MAX, win[2] + COAST_MAX, win[3] + COAST_MAX), cache)
        # partly cancelled titles (PRTC) are still current for the land that remains (T-108)
        titles = current_titles(tf)
        neighbours = [(g, p) for g, p in geoms(pf) if p.get("parcel_intent") != "Road"]
        rows = vector_columns(parcels, geoms(rf), titles, geoms(bf), geoms(af), geoms(cf), () if national else tas, neighbours)
        # LINZ's outlines do not reach some places (the Chathams, outlying islands): with none in the whole tile, the
        # building columns are unknown, not 0 (service review, 16 Nov)
        if not bf:
            for r in rows: r.update({k: None for k in BUILDING_COLS})
        # easements and land covenants: non-primary parcels overlapping the parcel by more than 1 m², as the council
        # builds count them; only the bulk download carries them (the open services do not), so otherwise unknown, not 0
        npf = os.path.join(BULK, "nonprimary.parquet") if BULK else None
        if npf and os.path.exists(npf):
            nf_, prov["nonprimary"] = fetch("nonprimary", win, cache)
            nonpri = geoms(nf_); nt_ = STRtree([g for g, _ in nonpri]) if nonpri else None
            for r, (g, _, _) in zip(rows, parcels):
                hits = [nonpri[i][1].get("parcel_intent") for i in (nt_.query(g) if nt_ is not None else []) if overlap(g, nonpri[i][0]).area > 1]
                r["easements_n"], r["land_covenants_n"] = hits.count("Easement"), hits.count("Covenant - Land")
        else:
            for r in rows: r["easements_n"] = r["land_covenants_n"] = None
        if national:
            for r, (d, how) in zip(rows, national_districts(parcels, rows, loc, geoms(af), official_districts())): r["territorial_authority"], r["district_from"] = d, how
            if official_districts(): prov["districts"] = official_meta()   # recorded where used (service review, 16 Nov)
        # district plan zoning where councils publish it under an open licence (T-38); empty elsewhere
        zf = os.path.join(BULK, "zoning.parquet") if BULK else None
        if national and zf and os.path.exists(zf):
            import zoning as ZN
            zmeta = json.load(open(os.path.join(BULK, "zoning.json")))
            zs = ZN.load(zf, bbox=win)
            # only the parcel's own council's zones: the district is decided first (zoning review, 18 Nov)
            for r, z in zip(rows, ZN.zone_columns(parcels, zs, zmeta, overlap, [r.get("territorial_authority") for r in rows])): r.update(z)
            used = sorted({d for _, d, _ in zs} & {r.get("territorial_authority") for r in rows} & set(zmeta))   # councils whose zones were used here
            if used: prov["zoning"] = {d: zmeta[d] for d in used}
        else:
            for r in rows: r.update(zone=None, zone_share_pct=None, zone_class=None, zone_standard=None, zone_plan=None)
        # flood and coastal hazard areas the parcel's council maps under an open licence (T-128); empty elsewhere
        hf = os.path.join(BULK, "hazards.parquet") if BULK else None
        if national and hf and os.path.exists(hf):
            import hazards as HZ
            hmeta = json.load(open(os.path.join(BULK, "hazards.json")))
            hs = HZ.load(hf, bbox=win); tas = [r.get("territorial_authority") for r in rows]
            for r, h in zip(rows, HZ.hazard_columns(parcels, hs, hmeta, overlap, tas)): r.update(h)
            used = {k: m for k, m in hmeta.items() if m["district"] in set(tas) and not m.get("failed")}
            if used: prov["hazards"] = used
        else:
            for r in rows: r.update({f"{k}_{c}": None for k in ("flood", "coastal") for c in ("area_pct", "area")})
        # water is measured, never guessed from a name or a title (T-113, T-115)
        lw = geoms(fetch("lakes", win, cache)[0]) + geoms(fetch("rivers", win, cache)[0])
        lf, prov["land"] = fetch("land", win, cache)
        prov["land"]["max_allowable_offset_m"] = FETCH_OPTS["land"]["maxAllowableOffset"]
        prov["lakes_rivers"] = len(lw)
        # no land outline here (LINZ's has nothing east of 2,480,000 E, e.g. the Chatham islets): the sea share is unknown, so
        # water_pct is empty, not 100 (T-117)
        if not lf:
            prov["land"]["missing"] = True
            for r in rows: r["water_pct"] = None
        from shapely import clip_by_rect
        land = [(clip_by_rect(g, *win), p) for g, p in geoms(lf)]   # only this tile's part of the North Island outline
        if lf:
            for r, s_ in zip(rows, water_shares(parcels, lw, [(g, p) for g, p in land if not g.is_empty])): r["water_pct"] = s_
        return rows, af

    rows = load_stage(sfile("vector"), parcels) if stage and "vector" not in REDO else None
    if rows is None:
        rows, af = vector_stage()
        if stage: save_stage(sfile("vector"), rows)
    else: prov["vector_reused"] = True
    # a parcel taken in by the coastal margin is left out only on positive evidence that it is another district's: its
    # own address, or else the nearest address within 1 km. With no address near (islands), it stays (T-111, T-115)
    if REGION_NAMES:
        adr = geoms(af); at = STRtree([g for g, _ in adr]) if adr else None
        def district(k):
            if rows[k].get("territorial_authority"): return rows[k]["territorial_authority"]
            if at is None: return None
            i_, d_ = at.query_nearest(parcels[k][2], max_distance=1000, return_distance=True)
            return adr[int(i_[0])][1].get("territorial_authority") if len(i_) else None
        keep = [k for k in range(len(rows)) if parcels[k][2].within(REGION_CORE) or (lambda d: d is None or plain(d) in REGION_NAMES)(district(k))]
        prov["outside_region_by_address"] = len(rows) - len(keep)
        rows = [rows[k] for k in keep]; parcels = [parcels[k] for k in keep]
    if not rows: return [], dict(prov, rows=0, seconds=round(time.time() - t0, 1))
    t1 = time.time()
    erows = load_stage(sfile("elev"), parcels) if stage and "elevation" not in REDO else None
    if erows is None:
        Z, T, eprov, L, acc, tr = elevation_grid(tile)
        erows = elevation_columns(parcels, Z, T, L, acc, tr)
        if stage: save_stage(sfile("elev"), [dict(e, parcel_id=p.get("id")) for e, (_, p, _) in zip(erows, parcels)])
    else:
        eprov = dict(reused=True)
        for e in erows: e.pop("parcel_id", None)
    for r, e in zip(rows, erows): r.update(e)
    for r, (g, _, _) in zip(rows, parcels):
        r["geometry_wkb"] = wkb.dumps(g.simplify(0.5, preserve_topology=True))
    prov.update(elevation=eprov, rows=len(rows), seconds_vector=round(t1 - t0, 1), seconds_elevation=round(time.time() - t1, 1))
    return rows, prov


REGION_CORE, REGION_NAMES = None, set()   # set by main for a region run


def plain(name):
    import unicodedata
    return unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().strip().lower()


def region_shapes(key):
    R = REGIONS[key]
    feats = arcgis.query_all(R["url"], dict(where=R["where"], outFields="NAME", outSR=2193))
    tas = [(ov.repaired(shape(f["geometry"])), f["properties"]) for f in feats if f.get("geometry")]
    region = unary_union([g for g, _ in tas])
    # grown only along the coast: the district polygons follow a simplified shore, so shore and island parcels fell
    # just outside; inland borders with other regions are left as they are (T-108)
    x0, y0, x1, y1 = region.bounds
    coast = arcgis.query_all(SVC + LAYERS["coast"][0] + "/FeatureServer/0", dict(where="1=1", geometry=f"{x0},{y0},{x1},{y1}",
        geometryType="esriGeometryEnvelope", inSR=2193, spatialRel="esriSpatialRelIntersects", outFields="id", outSR=2193), workers=WORKERS)
    shore = unary_union([shape(f["geometry"]) for f in coast if f.get("geometry")]).buffer(COAST_BAND)
    grown = region.union(region.buffer(REGION_MARGIN).intersection(shore))
    return grown, tas, dict(url=R["url"], features=len(feats), licence=R["licence"], fetched=utc_now(), name=R["name"],
                            grown=f"by up to {REGION_MARGIN:.0f} m within {COAST_BAND:.0f} m of the coast")


def nz_tiles(workers=WORKERS):
    """Every tile in NZTM's reach (the Kermadecs to Campbell Island, the Chathams) that holds a primary parcel."""
    from concurrent.futures import ThreadPoolExecutor
    url = SVC + LAYERS["parcels"][0] + "/FeatureServer/0/query"
    def count(t):
        j = arcgis._get(url, dict(where="1=1", geometry=",".join(str(round(v)) for v in t), geometryType="esriGeometryEnvelope",
                                  inSR=2193, spatialRel="esriSpatialRelIntersects", returnCountOnly="true", f="json"))
        return j["count"]
    cand = tiles_for((200000.0, 3900000.0, 2700000.0, 7300000.0))
    with ThreadPoolExecutor(workers) as ex: n = list(ex.map(count, cand))
    return [t for t, c in zip(cand, n) if c]


def run(out, tiles, region=None, tas=None, rprov=None, key="nz"):
    os.makedirs(out, exist_ok=True); cache = os.path.join(out, "cache")
    t0 = time.time()
    rows, tprov = [], []
    for i, t in enumerate(tiles):
        try: r, p = index_tile(t, cache, region, tas)
        except Exception as e:   # a passing network fault: one more try, from the downloads already cached (T-102)
            print(f"tile {t}: {type(e).__name__}: {e}; trying once more", flush=True)
            r, p = index_tile(t, cache, region, tas)
        rows += r; tprov.append(p)
        print(f"tile {i + 1}/{len(tiles)} {t}: {len(r)} parcels, {p.get('seconds_vector', p.get('seconds'))}s vector, "
              f"{p.get('seconds_elevation', 0)}s elevation", flush=True)
    # title types are used inside the build only: the published index never holds them (D-17, T-106)
    df = pd.DataFrame(rows).drop(columns=["title_types"], errors="ignore")
    path = os.path.join(out, "index.parquet")
    df.to_parquet(path, index=False, compression="zstd")
    import subprocess
    def git(*a):
        try: return subprocess.run(["git", *a], cwd=os.path.dirname(os.path.abspath(__file__)), capture_output=True, text=True).stdout.strip()
        except OSError: return ""   # no git: provenance is still written (T-121)
    commit = os.environ.get("GITHUB_SHA") or git("rev-parse", "HEAD") or None   # T-119
    if commit and not os.environ.get("GITHUB_SHA") and git("status", "--porcelain", "--untracked-files=no"):
        commit += "+uncommitted changes"   # the recorded commit is not exactly the code that ran (T-121)
    json.dump(dict(region=rprov, tiles=tprov, built=utc_now(), commit=commit),
              open(os.path.join(out, "provenance.json"), "w"), indent=1)
    run_ = dict(region=key, parcels=len(df), tiles=len(tiles), seconds=round(time.time() - t0),
                index_mb=round(os.path.getsize(path) / 1e6, 1),
                duplicate_ids=int(df.parcel_id.duplicated().sum()) if len(df) else 0)
    json.dump(run_, open(os.path.join(out, "run.json"), "w"), indent=1)
    print(json.dumps(run_))


if __name__ == "__main__":
    # national_index.py OUT_DIR [REGION]          a region of REGIONS (default wellington)
    # national_index.py plan TILES.json           list every tile in New Zealand that holds a parcel (T-102)
    # national_index.py OUT_DIR nz TILES.json K N the K-th of N shares of those tiles (0-based), districts from LINZ
    if sys.argv[1] == "plan":
        t = nz_tiles(); json.dump(t, open(sys.argv[2], "w")); print(len(t), "tiles with parcels")
    elif len(sys.argv) > 2 and sys.argv[2] == "nz":
        tiles = [tuple(t) for t in json.load(open(sys.argv[3]))]
        k, n = int(sys.argv[4]), int(sys.argv[5])
        how = (official_meta().get("title", "Stats NZ district boundaries") + " (Stats NZ), then LINZ addresses and localities where "
               "no boundary holds the parcel (district_from)") if official_districts() else "LINZ addresses and localities (district_from)"
        run(sys.argv[1], tiles[k::n], rprov=dict(name="New Zealand", share=f"{k + 1} of {n}", districts=how))
    else:
        key = sys.argv[2] if len(sys.argv) > 2 else "wellington"
        region, tas, rprov = region_shapes(key)
        REGION_CORE = unary_union([g for g, _ in tas]); REGION_NAMES = {plain(p.get("NAME")) for _, p in tas}
        run(sys.argv[1], [t for t in tiles_for(region.bounds) if region.intersects(box(*t))], region, tas, rprov, key)
