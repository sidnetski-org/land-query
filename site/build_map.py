"""Build the public map site (T-105, D-23, D-24) into a folder for GitHub Pages.

Usage: python3 site/build_map.py OUT_DIR. Reads the published results (`kapiti-results`, `porirua-results`, public-mode
columns only, D-12) and the national index pilot (`national-pilot`), and writes:

- index.html, map.js and terms.html: the page (site/map.html, site/map.js) and its terms of use (T-138);
- data/meta.json: council figures, the level and piece index, the coastline and the field lists;
- data/v/{measure}.bin.gz (gzipped): one measure for every parcel (uint16: its position on the colour scale, 0 for none),
  fetched only when chosen;
- data/L{level}/{key}.bin.gz (gzipped): parcel shapes, each with its place in the value files, cut into squares at four levels of detail
  (LEVELS), so the page downloads only the pieces in view. At the simpler levels a parcel too small to keep its
  shape becomes a square of its own area at its point, so every parcel always covers its share of the land;
- data/detail/{key}.json: each parcel's values for the side panel, in the finest level's squares;
- data/search.json: legal descriptions and addresses for search.

Piece format (little-endian): "LQC1", parcels n, rings nr, vertices nv (uint32); ids (int32 × n); each parcel's place in the
value files (float32 × n; -1 for water); ring vertex counts (uint32 × nr, top bit set for a hole, which follows its outer
ring); each ring's first vertex (int32 x, y in half-metres); rings per parcel (uint16 × n, padded to 4 bytes);
council (uint8 × n, padded to 4 bytes); then each later vertex as a step from the one before (int16 x, y, half-metres;
a longer step is split).
"""
import gzip, json, math, os, shutil, struct, subprocess, sys, tempfile, time
import duckdb, numpy as np, pandas as pd
from shapely import wkb
from shapely.geometry import box, shape
from shapely import clip_by_rect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
import areas    # check_files: the area files are the set areas.json describes (T-132)
import zoning   # zone_class for council parcels from their own zones (T-38)
OUT = sys.argv[1] if len(sys.argv) > 1 else "map-site"
ORIGIN = (1600000, 5300000)          # piece squares are counted from here (NZTM2000)
# (square side m, simplification m): full detail for street level, then simpler shapes for zoomed-out views. Each
# level is used once a tile pixel covers at least twice its simplification (map.js levelFor), so simplifying never
# shows; only parcels smaller than the simplification become squares of their own area
LEVELS = [(2048, 0.5), (16384, 2.0), (65536, 8.0), (262144, 24.0)]
# every value the map can be coloured by: (column, label, unit, group, scale). Scale: "lin", "sqrt" or "log", over the
# 2nd to 98th percentile unless FIXED says otherwise. A parcel without the value is drawn grey. Each measure is written
# once, as data/v/{column}.bin.gz (gzipped; float32 per parcel, in the order of the sorted parcel ids; each shape carries its place), and downloaded only when chosen
CONS_GROUP = "Conservation land (DOC)"   # T-139: its fixed sentences shown once (group_notes)
TRACKS_GROUP = "DOC tracks"   # T-139: beside conservation land; its credit, dates and caveat shown once (group_notes)
MEASURES = [
    ("area_m2", "Parcel area", "m²", "Size and shape", "log"),
    ("survey_area_m2", "Surveyed area (on the survey plan)", "m²", "Size and shape", "log"),
    ("perimeter_m", "Perimeter", "m", "Size and shape", "log"),
    ("width_m", "Width (short side of the smallest rectangle around it)", "m", "Size and shape", "log"),
    ("compactness", "Compactness (1 is a circle)", "", "Size and shape", "lin"),
    ("title_count", "Titles", "", "Titles and addresses", "lin"),
    ("address_count", "Addresses", "", "Titles and addresses", "lin"),
    ("easements_n", "Easement parcels", "", "Titles and addresses", "lin"),
    ("land_covenants_n", "Land covenants", "", "Titles and addresses", "lin"),
    ("building_cover_pct", "Building cover (under LINZ building outlines)", "%", "Buildings", "sqrt"),
    ("building_count", "Buildings", "", "Buildings", "sqrt"),
    ("building_m2", "Building footprint", "m²", "Buildings", "log"),
    ("largest_building_m2", "Largest building", "m²", "Buildings", "log"),
    ("road_frontage_m", "Road frontage", "m", "Roads, coast and water", "sqrt"),
    ("road_frontage_via_strip_m", "Road frontage across a strip under 1 m wide", "m", "Roads, coast and water", "sqrt"),
    ("coast_distance_m", "Distance to the coast (none beyond 10 km)", "m", "Roads, coast and water", "sqrt"),
    ("water_pct", "Under water (sea, lakes, rivers)", "%", "Roads, coast and water", "lin"),
    ("ground_mean_m", "Mean ground height", "m", "Ground", "sqrt"),
    ("ground_min_m", "Lowest ground", "m", "Ground", "sqrt"),
    ("ground_max_m", "Highest ground", "m", "Ground", "sqrt"),
    ("slope_mean_deg", "Mean slope (10 m grid; national index)", "°", "Ground", "lin"),
    ("slope_max_deg", "Steepest slope (10 m grid; national index)", "°", "Ground", "lin"),
    ("slope_p50_deg", "Median slope (1 m LiDAR; Kāpiti and Porirua)", "°", "Ground", "lin"),
    ("slope_p90_deg", "Steepness, 90th percentile slope (1 m LiDAR; Kāpiti and Porirua)", "°", "Ground", "lin"),
    ("flat_pct", "Flat ground (under 5°; national index)", "%", "Ground", "lin"),
    ("steep_pct", "Steep ground (over 15°; national index)", "%", "Ground", "lin"),
    ("low_lying_pct", "Low-lying ground (under 5 m; national index)", "%", "Ground", "lin"),
    ("lidar_coverage_pct", "LiDAR coverage", "%", "Ground", "lin"),
    ("dz_2021_2025_mean_m", "Ground change 2021 to 2025, mean (Kāpiti)", "m", "Ground", "lin"),
    ("dz_2021_2025_absmax_m", "Ground change 2021 to 2025, largest (Kāpiti)", "m", "Ground", "sqrt"),
    ("dz_2021_2025_clear_pct", "Ground change 2021 to 2025, share clear of buildings and trees (Kāpiti)", "%", "Ground", "lin"),
    ("dz_2021_2025_clear_mean_m", "Ground change 2021 to 2025, mean where clear (Kāpiti)", "m", "Ground", "lin"),
    ("catchment_area_max_m2", "Upslope catchment", "m²", "Drainage", "log"),
    ("flow_path_m", "Overland flow paths (Kāpiti and Porirua)", "m", "Drainage", "sqrt"),
    ("ww_mh_dist_m", "Nearest sewer manhole (Kāpiti)", "m", "Services (Kāpiti)", "sqrt"),
    ("ww_mh_invert_nzvd2016", "Nearest sewer manhole, invert height (Kāpiti)", "m", "Services (Kāpiti)", "lin"),
    ("ww_head_ground_min_minus_invert_m", "Fall from lowest ground to the sewer invert (Kāpiti)", "m", "Services (Kāpiti)", "lin"),
    ("ww_pipe_dist_m", "Nearest sewer pipe (Kāpiti)", "m", "Services (Kāpiti)", "sqrt"),
    ("ww_pipe_dia_mm", "Nearest sewer pipe, diameter (Kāpiti)", "mm", "Services (Kāpiti)", "lin"),
    ("ww_pipe_year", "Nearest sewer pipe, year installed (Kāpiti; many recorded as 1979 or 1980, likely placeholders)", "", "Services (Kāpiti)", "lin"),
    ("ww_pipe_condition_grade", "Nearest sewer pipe, condition grade (1 very good to 5 very poor; Kāpiti)", "", "Services (Kāpiti)", "lin"),
    ("ws_pipe_dist_m", "Nearest water main (Kāpiti)", "m", "Services (Kāpiti)", "sqrt"),
    ("ws_pipe_dia_mm", "Nearest water main, diameter (Kāpiti)", "mm", "Services (Kāpiti)", "lin"),
    ("zone_class", "District plan zone, broad class (councils that publish zoning openly)", "", "Planning", "cat"),
    ("flood_area_pct", "Share in the council's mapped flood hazard area (councils mapping it openly; not comparable between councils)", "%", "Hazards", "lin"),
    ("coastal_area_pct", "Share in the council's mapped coastal hazard area (councils mapping it openly; not comparable between councils)", "%", "Hazards", "lin"),
    # T-134: Civil Defence tsunami evacuation zones where the region publishes them openly (pipeline/tsunami.py)
    ("tsunami_zone", "Tsunami evacuation zone (regions publishing zones openly; Red first to go, then Orange, Yellow; Christchurch has one Blue zone; a zone counts over 10% of the parcel, so Outside can still touch one)", "", "Hazards", "cat"),
    ("tsunami_zone_pct", "Share in a tsunami evacuation zone (regions publishing zones openly)", "%", "Hazards", "lin"),
    # T-134: the councils' liquefaction assessments where published openly (pipeline/liquefaction.py); screening only
    ("liq_class", "Liquefaction vulnerability, council screening (councils publishing it openly; the class covering most of the parcel, over 10%; MBIE/MfE 2017 categories: Possible and Unlikely at Level A (and Auckland's Level B), grades Very low to High above it, Undetermined where the council could not determine it; not site-specific)", "", "Hazards", "cat"),
    ("liq_pct", "Share of the parcel in its liquefaction class (councils publishing it openly)", "%", "Hazards", "lin"),
    # T-139: DOC's public conservation land, nearest to each parcel (pipeline/conservation.py); indicative boundaries
    ("cons_type", "Nearest public conservation land, DOC's class (National park, Conservation area, Reserve, Marginal strip, Wildlife area; the one covering most of the parcel where it touches several; indicative boundaries)", "", CONS_GROUP, "cat"),
    ("cons_dist_m", "Distance to public conservation land (0 where it touches or overlaps the parcel; up to 5 km)", "m", CONS_GROUP, "lin"),
    ("cons_pct", "Share of the parcel that is public conservation land", "%", CONS_GROUP, "lin"),
    ("cons_strip_m", "Distance to a marginal strip (land along water kept for conservation and public access; 0 where one touches the parcel; up to 5 km)", "m", CONS_GROUP, "lin"),
    # T-139: DOC's tracks, nearest to each parcel (pipeline/tracks.py); straight line, never a walking distance; DOC's
    # asset record, not track status
    ("track_type", "Nearest DOC track, DOC's type (straight line, up to 5 km; DOC's asset record, not track status: check doc.govt.nz before going)", "", TRACKS_GROUP, "cat"),
    ("track_dist_m", "Straight-line distance to the nearest DOC track (0 where one crosses the parcel or passes within 3 m; up to 5 km; not a walking distance)", "m", TRACKS_GROUP, "lin"),
    # T-135: walking distance along OpenStreetMap paths and roads (never straight-line), cut at 10 km; ODbL, credited apart
    ("walk_school_m", "Walk to the nearest school (OpenStreetMap paths and roads)", "m", "Walking distance (OpenStreetMap)", "lin"),
    ("walk_bus_stop_m", "Walk to the nearest bus stop (OpenStreetMap)", "m", "Walking distance (OpenStreetMap)", "lin"),
    ("walk_supermarket_m", "Walk to the nearest supermarket (OpenStreetMap)", "m", "Walking distance (OpenStreetMap)", "lin"),
    ("walk_gp_m", "Walk to the nearest GP (OpenStreetMap; many GPs are not yet mapped there, so often an overestimate)", "m", "Walking distance (OpenStreetMap)", "lin"),
    ("walk_park_m", "Walk to the nearest park (OpenStreetMap; to its edge)", "m", "Walking distance (OpenStreetMap)", "lin"),
    ("walk_coast_m", "Walk to the coast (OpenStreetMap)", "m", "Walking distance (OpenStreetMap)", "lin"),
]
# measures drawn by category (scale "cat"): their values are one of these, stored as its place in the list (1, 2, ...)
CATS = {"zone_class": ["residential", "rural", "business", "industrial", "open space", "special purpose", "infrastructure", "other"],
        "tsunami_zone": ["Red", "Orange", "Yellow", "Blue", "Outside"],
        "liq_class": ["High", "Medium", "Possible", "Low", "Unlikely", "Very low", "Undetermined", "Outside"],
        "cons_type": ["National park", "Conservation area", "Reserve", "Marginal strip", "Wildlife area", "None within 5 km"],
        # DOC tracks: the eight classes (the shader holds 8 colours); "None within 5 km" is drawn as no value (CAT_NONE)
        "track_type": ["Short walk", "Short walk, easy access (wheelchair)", "Walking track", "Great Walk", "Easy tramping track",
                       "Tramping track", "Route", "Cycle track"]}
# colours of a category measure whose classes have colours of their own (the page's palette otherwise)
CAT_PAL = {"tsunami_zone": ["#d7301f", "#f28e2b", "#f2d03b", "#3f78c4", "#9b97a8"],   # Outside a neutral slate, never a "safe" green
           # liquefaction: warm for the classes where damage is possible, pale blue-greys for Unlikely and Very low (never
           # a "safe" green: council screening, not site-specific), Undetermined a neutral warm grey (says nothing
           # either way), Outside the same neutral slate as tsunami
           "liq_class": ["#b2182b", "#ef6548", "#f28e2b", "#f2d03b", "#a6bddb", "#d0d1e6", "#c8c2b4", "#9b97a8"],
           # conservation land: greens for the land classes, marginal strips the blue of water (public access along it),
           # none within 5 km the same neutral slate as tsunami's Outside
           "cons_type": ["#1b7837", "#5aae61", "#a6dba0", "#2c7fb8", "#80cdc1", "#9b97a8"],
           # DOC tracks: light to dark browns from short walks to routes (DOC's grading), the wheelchair walks a blue of
           # their own, Great Walks a deep green, cycle tracks purple
           "track_type": ["#f6d8a8", "#6baed6", "#e0a96d", "#238b45", "#c4793a", "#8c4a1c", "#4a2108", "#7b5ea7"]}
# the legend's key for parcels with no value, per category measure
CAT_NONE = {"zone_class": "No zoning published openly", "tsunami_zone": "No tsunami zones published openly",
            "liq_class": "Not assessed, or no liquefaction assessment published openly",
            "cons_type": "Not placed (no parcel shape)",
            "track_type": "No DOC track within 5 km (or no parcel shape)"}


def num(key, v):
    """A measure's value as a number for colouring: a category's place in CATS (None if not one), else the number."""
    if key in CATS: return float(CATS[key].index(v) + 1) if v in CATS[key] else None
    return float(v)
FIXED = {"ground_mean_m": (0, 200), "slope_p90_deg": (0, 35), "ww_pipe_year": (1950, 2020), "ww_pipe_condition_grade": (1, 5),
         "water_pct": (0, 100), "flood_area_pct": (0, 100), "coastal_area_pct": (0, 100), "tsunami_zone_pct": (0, 100), "liq_pct": (0, 100), "cons_pct": (0, 100), "cons_dist_m": (0, 5000), "cons_strip_m": (0, 5000), "track_dist_m": (0, 5000), "lidar_coverage_pct": (0, 100), "flat_pct": (0, 100), "steep_pct": (0, 100), "low_lying_pct": (0, 100),
         "walk_school_m": (0, 3000), "walk_bus_stop_m": (0, 3000), "walk_supermarket_m": (0, 5000), "walk_gp_m": (0, 5000),
         "walk_park_m": (0, 3000), "walk_coast_m": (0, 10000)}
MKEYS = [m[0] for m in MEASURES]
NATIONAL_AS = {"upslope_area_max_m2": "catchment_area_max_m2", "lidar_pct": "lidar_coverage_pct"}   # national name -> map name
COUNCILS = {"k": 0, "p": 1, "n": 2}
# Whole-country mode (T-102): LQ_NATIONAL is a folder holding the national index (index.parquet, provenance.json).
# Then every parcel in the country is drawn, and to keep the site within GitHub Pages' 1 GB and a browser's reach:
# - full detail (level 0), the side panel and search cover only the councils and the Greater Wellington pilot (DETAIL_IDS);
#   other parcels are drawn from level 1 shapes when zoomed right in (a separate set of pieces, "LR");
# - at levels 3 to 5, parcels smaller than a cell (CELLS, metres) are blended into one square per cell, of their summed
#   area, holding their area-weighted mean of each measure, so a zoomed-out view is some hundred thousand shapes.
NATIONAL = os.environ.get("LQ_NATIONAL")
if NATIONAL: LEVELS = LEVELS + [(262144, 75.0), (524288, 300.0)]
CELLS = {3: 48.0, 4: 150.0, 5: 600.0} if NATIONAL else {}
# LQ_FULL (with LQ_NATIONAL, D-26): full detail, the side panel and search for every parcel in the country; the data
# then goes to Cloudflare R2, being larger than GitHub Pages allows. Search is split into small files by the first
# letters of each legal description and address (search/{key}.json, keys in meta.search_keys)
FULL = bool(NATIONAL and os.environ.get("LQ_FULL"))
DETAIL_MAX = 4_000_000   # bytes: a side-panel file larger than this is split by parcel id (meta.detail_parts)
DETAIL_PARTS = {}
# Full mode is served as static files from Cloudflare (D-29), which allows 20,000 files a site on the free plan: the
# finest squares are larger there (LQ_L0_SIDE metres, default 8192), so level 0 and the side panel take a quarter
# to a sixteenth of the files. The page reads each piece's extent from meta.json, so it needs no change.
if FULL: LEVELS = [(int(os.environ.get("LQ_L0_SIDE", "8192")), LEVELS[0][1])] + LEVELS[1:]
NAT = None          # full mode: the national rows the side panel and search need, for parcels without a full row in P
DETAIL_IDS = None   # parcels with a full row in P (councils, pilot); None: every parcel
NATVALS = {}        # national mode: measure -> (parcel ids, values) for every parcel in the country
WATER_PCT = {}   # parcel id -> national index water_pct
WATER = 3   # council code for water (river and stream beds, lakes): drawn in the sea colour, never selected (id -1)
COUNCIL_COLS = ["unit_id", "appellation", "parcel_intent", "rep_x", "rep_y"]
KAPITI_ONLY = []
# text shown in the panel under a measure: what the zone is and which plan, what the hazard area is (T-38, T-128)
NOTES = {"zone_class": ["zone", "zone_plan"], "flood_area_pct": ["flood_area"], "coastal_area_pct": ["coastal_area"],
         "tsunami_zone": ["tsunami_zone_note"], "liq_class": ["liq_note"], "cons_type": ["cons_note_map"], "track_type": ["track_note_map"],
         "walk_school_m": ["walk_school_name"], "walk_bus_stop_m": ["walk_bus_stop_name"], "walk_supermarket_m": ["walk_supermarket_name"],
         "walk_gp_m": ["walk_gp_name"], "walk_park_m": ["walk_park_name"]}
# LQ_AREAS (T-132): the area ladder's parcel_areas.parquet (pipeline/areas.py), joined to the national index by parcel.
# These go to the side panel only (its Area group, map.js areaItems), never to the colour menu: the NZDep decile is a
# figure about an area's people, and drawn parcel by parcel it read as a statement about each parcel (review finding 7)
AREAS = os.environ.get("LQ_AREAS")
AREA_COLS = ["nzdep_decile", "sa2_name", "urban_rural_name"]
# LQ_AREA_STATS (T-139): the folder holding pipeline/area_stats.py's area_stats.parquet and area_stats.json (the area
# ladder's out folder). Each SA2's jobs and new dwellings lines go to one file, data/area_sa2.json, keyed by the SA2's
# name as the panel has it (sa2_name), with each source's credit once; the panel fetches it on the first parcel opened
# (meta.area_stats). Not drawn: the ladder draws no area measure since review finding 7, so no colour layer is added.
AREA_STATS = os.environ.get("LQ_AREA_STATS")
# LQ_WALK (T-135): pipeline/walking.py's parcel_walk.parquet, joined the same way; its values are ODbL (OpenStreetMap)
WALK = os.environ.get("LQ_WALK")
# LQ_TSUNAMI (T-134): pipeline/tsunami.py's parcel_tsunami.parquet, joined the same way
TSUNAMI = os.environ.get("LQ_TSUNAMI")
TSUNAMI_COLS = ["tsunami_zone", "tsunami_zone_pct", "tsunami_zone_note"]
# LQ_LIQUEFACTION (T-134): pipeline/liquefaction.py's parcel_liquefaction.parquet, joined the same way
LIQUEFACTION = os.environ.get("LQ_LIQUEFACTION")
LIQ_COLS = ["liq_class", "liq_pct", "liq_note"]
# LQ_CONSERVATION (T-139): pipeline/conservation.py's parcel_conservation.parquet, joined the same way. The map takes
# the short note (cons_note_map: the land's name, class and share or distance; cons_name is in it); the fixed sentences
# (DOC's dates, credit, caveat, what a marginal strip is) go once on the page, meta.json "group_notes", from the
# build.json beside the file. The query services keep the full cons_note (5 Dec: it would add about 0.9 GB to the
# side panel's 1.7 GB)
CONSERVATION = os.environ.get("LQ_CONSERVATION")
CONS_COLS = ["cons_type", "cons_dist_m", "cons_pct", "cons_strip_m", "cons_note_map"]
# LQ_TRACKS (T-139): pipeline/tracks.py's parcel_tracks.parquet, joined the same way; the short note (track_note_map:
# name, class, distance) per parcel, the fixed sentences (DOC's dates, "may now be out of date", credit, caveat) once on
# the page from the build.json beside the file. The query services keep track_name and the full track_note
TRACKS = os.environ.get("LQ_TRACKS")
TRACK_COLS = ["track_type", "track_dist_m", "track_note_map"]
WALK_COLS = [f"walk_{m}_{x}" for m in ["school", "bus_stop", "supermarket", "gp", "park"] for x in ("m", "name")] + ["walk_coast_m"]
NOTE_FIELDS = [f for fs in NOTES.values() for f in fs]
PANEL_ONLY = [c for c in AREA_COLS if c not in NOTE_FIELDS]   # shown in the panel, not drawn
DETAIL = ["c", "appellation", "parcel_intent", "address", "territorial_authority"] + MKEYS + NOTE_FIELDS + PANEL_ONLY


def fill_from_national(row, old):
    """A council parcel's row takes what the council build does not hold (or does not publish) from the national
    index, same LINZ parcel: measures with their notes (e.g. the zone and its plan), and the panel's area fields."""
    for k in MKEYS + ["rep_x", "rep_y"]:
        if row.get(k) is None and old.get(k) is not None:
            row[k] = old[k]
            for n in NOTES.get(k, []): row[n] = old.get(n)
    for k in PANEL_ONLY:
        if row.get(k) is None: row[k] = old.get(k)
    return row


def results(branch):
    d = tempfile.mkdtemp()
    subprocess.run(["git", "fetch", "-q", "origin", branch], cwd=ROOT, check=True)
    tar = subprocess.run(["git", "archive", f"origin/{branch}", "results"], cwd=ROOT, check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", d], input=tar, check=True)
    return os.path.join(d, "results")


def public_columns(council, d):
    code = f"import sys; sys.path.insert(0, 'service'); from landquery import LandQuery; print(' '.join(LandQuery({d!r}, 'public').columns))"
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=dict(os.environ, COUNCIL=council), check=True,
                         capture_output=True, text=True).stdout
    return set(out.split())


def clean(v):
    if v is None or (isinstance(v, float) and not math.isfinite(v)): return None
    if isinstance(v, float): return round(v, 1) if abs(v) < 1e5 else round(v)
    return v


def clean_column(col):
    """[clean(v) for v in col.tolist()] for a pandas column, the same values, in bulk for float columns: k / 10 for
    k = rint(v * 10) is the double round(v, 1) gives wherever v * 10 is not within 1e-6 of a half (there round() itself
    decides, as before); round(v) for |v| >= 1e5 is rint(v) as an int (both round half to even)."""
    a = col.to_numpy()
    if a.dtype.kind != "f" or len(a) == 0:   # text (and the odd missing value): clean() only for what is not text
        return [v if type(v) is str else clean(v) for v in col.tolist()]
    a = a.astype("f8"); fin = np.isfinite(a); big = fin & (np.abs(a) >= 1e5)
    if big.any() and np.abs(a[big]).max() >= 2.0 ** 62: return [clean(v) for v in col.tolist()]
    with np.errstate(invalid="ignore", over="ignore"):
        t = a * 10; near = fin & ~big & (np.abs(t - np.floor(t) - 0.5) < 1e-6)
        out = (np.rint(t) / 10).tolist()
    for i in np.flatnonzero(near).tolist(): out[i] = round(float(a[i]), 1)
    for i, v in zip(np.flatnonzero(big).tolist(), np.rint(a[big]).astype("i8").tolist()): out[i] = v
    for i in np.flatnonzero(~fin).tolist(): out[i] = None
    return out


def dump_json(obj, path, **kw):
    """json.dump to a file runs Python's own encoder piece by piece; json.dumps uses the C one: the same text, far faster."""
    with open(path, "w") as f: f.write(json.dumps(obj, **kw))


def write_gz(path, data):
    """Map data is stored gzipped (.bin.gz) and unpacked by the page (DecompressionStream): about half the download.
    The host sends it as it is (application/gzip, never compressed again); mtime 0 keeps the build id stable."""
    with open(path, "wb") as f: f.write(gzip.compress(data, compresslevel=6, mtime=0))


def national_source(nf, joins):
    """SQL for the national rows with the columns of each (parquet file, columns) in joins added by parcel_id: the area
    ladder (T-132) and walking distances (T-135). A parcel missing from a file keeps NULLs; rows are never added or lost."""
    if not joins: return f"'{nf}'"
    return (f"(SELECT i.*, {', '.join(f'j{n}.{c}' for n, (f, cs) in enumerate(joins) for c in cs)} FROM '{nf}' i "
            + " ".join(f"LEFT JOIN '{f}' j{n} USING (parcel_id)" for n, (f, cs) in enumerate(joins)) + ")")


def check_joins(nf, joins):
    """Before the national rows take the columns of the area ladder, walking distances, tsunami zones, liquefaction classes and conservation land (T-132 review
    finding 12, 4 Dec): a file naming a parcel twice would add rows, and area files made from another build of the index
    (areas.json beside them names it, as prepare_national.py checks) would put stale areas on the map. Either stops the build."""
    con = duckdb.connect()
    for f, cs in joins:   # a file from an older build lacking a column the map takes (cons_note_map, 5 Dec)
        have = set(con.sql(f"SELECT * FROM '{f}' LIMIT 0").columns); lack = [c for c in cs if c not in have]
        if lack: sys.exit(f"{f} has no column {', '.join(lack)}: rebuild it with its pipeline step")
    for f, _ in joins:
        n, d = con.sql(f"SELECT count(*), count(DISTINCT parcel_id) FROM '{f}'").fetchall()[0]
        if n != d: sys.exit(f"{f}: {n - d:,} parcel ids appear more than once: the join would add rows")
    prov_f = os.path.join(os.path.dirname(nf), "provenance.json")
    prov = json.load(open(prov_f)) if os.path.exists(prov_f) else {}
    for f, _ in joins:
        meta_f = os.path.join(os.path.dirname(f), "areas.json")
        if os.path.basename(f) != "parcel_areas.parquet" or not os.path.exists(meta_f): continue
        meta = json.load(open(meta_f))
        bad = areas.check_files(os.path.dirname(f), meta)   # finding 16: areas.json beside other parquet files
        if bad: sys.exit(bad)
        for k in ("built", "commit"):
            a, i = meta.get(f"index_{k}"), prov.get(k)
            if a is not None and i is not None and a != i:
                sys.exit(f"the area files were built from the index {k} {a}, this index is {k} {i}: rebuild them (pipeline/areas.py)")


def cons_page_note(f):
    """The conservation group's fixed sentences, once on the page (meta.json group_notes), from the lands' record in
    build.json beside parcel_conservation.parquet (as lands.json held it when the parcels were placed, so the dates are
    those of the lands the parcels show; conservation.page_note). None where build.json has no record."""
    import conservation
    b = os.path.join(os.path.dirname(os.path.abspath(f)), "build.json")
    rec = json.load(open(b)).get("lands") if os.path.exists(b) else None
    if not rec: print(f"WARNING: {b} has no lands record: the page names DOC without its dates; rebuild with pipeline/conservation.py build"); return None
    return conservation.page_note(rec)


def area_stats_file():
    """Write data/area_sa2.json from LQ_AREA_STATS (T-139) and return its name for meta.json, or None without it. Stops
    on files area_stats.json does not describe, or two SA2s of one name (the panel finds an SA2 by its name)."""
    if not (NATIONAL and AREAS and AREA_STATS): return None
    import area_stats
    try: df, meta = area_stats.load(AREA_STATS)
    except (OSError, RuntimeError) as e: sys.exit(f"LQ_AREA_STATS: {e}")
    sa2 = df[df.level == "sa2"]
    dup = sa2["name"][sa2["name"].duplicated()]
    if len(dup): sys.exit(f"LQ_AREA_STATS: SA2 names appear twice ({dup.unique()[:5].tolist()}): the panel cannot tell them apart")
    lines = {}
    for r in sa2.to_dict("records"):
        j, w = area_stats.jobs_text(r), area_stats.dwellings_text(r)
        if j or w: lines[r["name"]] = [j, w]
    c = meta["credits"]
    dump_json(dict(sa2=lines, credits=[c["business"], c["dwellings"]]), os.path.join(OUT, "data", "area_sa2.json"),
              separators=(",", ":"), ensure_ascii=False)
    print(f"area stats: {len(lines)} SA2s with jobs or new dwellings lines (February {meta['business']['year']}; {meta['dwellings']['dw_period']})")
    return "area_sa2.json"


def tracks_page_note(f):
    """The DOC tracks group's fixed sentences, once on the page, from the tracks' record in build.json beside
    parcel_tracks.parquet (tracks.page_note: DOC's dates, acquired and "may now be out of date", credit, caveat). None
    where build.json has no record."""
    import tracks
    b = os.path.join(os.path.dirname(os.path.abspath(f)), "build.json")
    rec = json.load(open(b)).get("tracks") if os.path.exists(b) else None
    if not rec: print(f"WARNING: {b} has no tracks record: the page names DOC without its dates; rebuild with pipeline/tracks.py build"); return None
    return tracks.page_note(rec)


def group_notes():
    """{measure group: words shown once on the page}, for the joined sources whose fixed sentences are kept out of each
    parcel's note (conservation land, DOC tracks)."""
    out = {}
    if NATIONAL and CONSERVATION:
        n = cons_page_note(CONSERVATION)
        if n: out[CONS_GROUP] = n
    if NATIONAL and TRACKS:
        n = tracks_page_note(TRACKS)
        if n: out[TRACKS_GROUP] = n
    return out


def parcels():
    """{id: dict of values} for every parcel: the councils' results where they exist, else the national index."""
    P, stats = {}, {}
    nd = results("national-pilot"); nf = os.path.join(nd, "index.parquet")
    global DETAIL_IDS
    pilot = None
    if NATIONAL:   # the whole country; full rows only for the pilot region (the rest keep what drawing needs)
        pilot = os.path.join(nd, "index.parquet"); nd_run = "the Greater Wellington pilot"; nf = os.path.join(NATIONAL, "index.parquet")
    joins = [(f, cs) for f, cs in [(AREAS, AREA_COLS), (WALK, WALK_COLS), (TSUNAMI, TSUNAMI_COLS), (LIQUEFACTION, LIQ_COLS), (CONSERVATION, CONS_COLS), (TRACKS, TRACK_COLS)] if NATIONAL and f]
    check_joins(nf, joins)
    src = national_source(nf, joins)
    con = duckdb.connect(); rel = con.sql(f"SELECT * FROM {src}"); cols = rel.columns
    want = set(MKEYS) | set(NATIONAL_AS) | set(NOTE_FIELDS) | set(PANEL_ONLY) | {"parcel_id", "appellation", "parcel_intent", "rep_x", "rep_y", "address", "territorial_authority", "water_pct"}
    keep = [c for c in cols if c in want]
    where = f"WHERE parcel_id IN (SELECT parcel_id FROM '{pilot}')" if pilot else ""
    # ORDER BY: a parallel join returns rows in any order, and parcel order sets the bytes of every piece (data id)
    for r in con.sql(f"SELECT {', '.join(keep)} FROM {src} {where} ORDER BY parcel_id").fetchall():
        row = dict(zip(keep, r)); pid = row.pop("parcel_id")
        WATER_PCT[pid] = row.get("water_pct")   # measured water share (None: unknown); parcels above 0 get their sea part drawn (T-117)
        for a, b in NATIONAL_AS.items():
            if a in row: row[b] = row.pop(a)
        row["c"] = "n"; P[pid] = row
    if pilot:
        for pid, x, y, a, w in con.sql(f"SELECT parcel_id, rep_x, rep_y, area_m2, water_pct FROM {src} WHERE parcel_id NOT IN (SELECT parcel_id FROM '{pilot}') ORDER BY parcel_id").fetchall():
            P[pid] = dict(c="n", rep_x=x, rep_y=y, area_m2=a)
            if w: WATER_PCT[pid] = w
        for c in keep:
            k = NATIONAL_AS.get(c, c)
            if k in MKEYS:
                expr = (f"CASE {c} " + " ".join(f"WHEN '{x}' THEN {i + 1}" for i, x in enumerate(CATS[k])) + " END") if k in CATS else f"CAST({c} AS DOUBLE)"
                d = con.sql(f"SELECT parcel_id, CAST({expr} AS DOUBLE) v FROM {src}").fetchnumpy()
                NATVALS[k] = (d["parcel_id"], np.ma.filled(d["v"].astype("f8"), np.nan) if hasattr(d["v"], "mask") else d["v"])
        DETAIL_IDS = set(con.sql(f"SELECT parcel_id FROM '{pilot}'").fetchnumpy()["parcel_id"].tolist())
        if FULL:
            global NAT
            sel = [c for c in ["appellation", "parcel_intent", "address", "territorial_authority"] + [c for c in keep if NATIONAL_AS.get(c, c) in MKEYS or c in NOTE_FIELDS or c in PANEL_ONLY] if c in cols]
            NAT = con.sql(f"SELECT parcel_id, {', '.join(sel)} FROM {src} WHERE parcel_id NOT IN (SELECT parcel_id FROM '{pilot}') ORDER BY parcel_id").df()   # ORDER BY: search files list these rows in this order (4 Dec: two builds differed in 2,938 search files, same rows)
            NAT = NAT.rename(columns=NATIONAL_AS).set_index("parcel_id")
            for c in AREA_COLS + WALK_COLS + TSUNAMI_COLS + LIQ_COLS + CONS_COLS + TRACK_COLS:   # nullable columns hold pd.NA, which JSON cannot write: empty is None
                if c not in NAT.columns or NAT[c].dtype.kind == "f": continue   # floats keep NaN: clean_column writes None
                if str(NAT[c].dtype) in ("str", "string") or NAT[c].dtype == object:   # few distinct names (2.5M rows): each name
                    codes, uniq = NAT[c].factorize()   # a category: codes, not one str object a row (4 Dec: +1.4 GB); missing
                    NAT[c] = pd.Categorical.from_codes(codes, categories=pd.Index(list(uniq), dtype=object)); continue   # reads as NaN -> None, whatever the string type
                NAT[c] = NAT[c].astype(object).where(NAT[c].notna(), None)
    n_all, nmed = duckdb.sql(f"SELECT count(*), round(median(ground_mean_m), 1) FROM {src}").fetchall()[0]
    if NATIONAL:
        prov = json.load(open(os.path.join(NATIONAL, "provenance.json")))
        stats["n"] = dict(parcels=n_all, median_ground=nmed, national=True,
                          run=f"national index built {prov['built'][:10]} (commit {str(prov.get('commit'))[:7]})")
    else:
        stats["n"] = dict(parcels=n_all, median_ground=nmed, run="national index pilot, built from " +
                          open(os.path.join(nd, "BUILT_FROM.txt")).read().strip())
    for c, council, branch, extra in [("k", "kapiti", "kapiti-results", KAPITI_ONLY), ("p", "porirua", "porirua-results", [])]:
        d = results(branch); pub = public_columns(council, d)
        cols = ["unit_id"] + [x for x in dict.fromkeys(COUNCIL_COLS + MKEYS + ["zones"]) if x in pub and x != "unit_id"]
        f = os.path.join(d, "units.parquet")
        for r in duckdb.sql(f"SELECT {', '.join(cols)} FROM '{f}'").fetchall():
            row = dict(zip(cols, r)); old = P.get(row["unit_id"], {})
            zs = row.pop("zones", None)   # the council's zones and their shares: the largest gives the broad class (T-38)
            if zs:
                try: shares = json.loads(zs) if isinstance(zs, str) else zs
                except ValueError: shares = None
                if shares: row["zone_class"] = zoning.zone_class(max(shares.items(), key=lambda kv: kv[1])[0])
            row.update(c=c, address=old.get("address"), territorial_authority=old.get("territorial_authority"))
            fill_from_national(row, old)
            if DETAIL_IDS is not None: DETAIL_IDS.add(row["unit_id"])
            P[row.pop("unit_id")] = row
        n, lid, med = duckdb.sql(f"SELECT count(*), count(ground_mean_m), round(median(ground_mean_m), 1) FROM '{f}'").fetchall()[0]
        stats[c] = dict(parcels=n, with_lidar=lid, median_ground=med, run=open(os.path.join(d, "RUN.txt")).read().strip())
    shapes = {pid: b for pid, b in duckdb.sql(f"SELECT parcel_id, geometry_wkb FROM '{nf}'").fetchall()}
    # council parcels the national index does not hold (outside its region, or superseded since the council build):
    # their current shape from LINZ by id; a parcel LINZ no longer has is left off the map, never drawn as a stand-in
    # square over the parcels that replaced it (T-109)
    import arcgis
    from shapely import wkb as _wkb
    from shapely.geometry import shape as _shape
    need = [pid for pid in P if pid not in shapes]
    for i in range(0, len(need), 200):
        ids = ",".join(str(x) for x in need[i:i + 200])
        for f in arcgis.query_all("https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/LINZ_NZ_Primary_Parcels/FeatureServer/0",
                                  dict(where=f"id IN ({ids})", outFields="id", outSR=2193)):
            if f.get("geometry"): shapes[f["properties"]["id"]] = _wkb.dumps(_shape(f["geometry"]))
    gone = [pid for pid in need if pid not in shapes]
    for pid in gone: P.pop(pid)
    print(len(need), "council parcels without a national-index shape;", len(need) - len(gone), "found in LINZ,", len(gone), "superseded and left out")
    stats["superseded_left_out"] = len(gone)
    return P, shapes, stats


def square(x, y, area):
    h = max(math.sqrt(max(area or 0, 1)) / 2, 0.5)
    return box(x - h, y - h, x + h, y + h)


def level_shape(g, p, tol):
    """The parcel at this level: simplified, or a square of its own area if too small to keep its shape."""
    if g is None or g.is_empty or math.sqrt(max(p.get("area_m2") or 0, 0)) < tol:
        return square(p["rep_x"], p["rep_y"], p.get("area_m2"))
    # simplifying a section not much wider than the tolerance can collapse it; then less is simplified, so every
    # parcel keeps its area (within 10%) at every level
    for t in (tol, tol / 4, tol / 16):
        sg = g.simplify(t, preserve_topology=True)
        if not sg.is_empty and abs(sg.area - g.area) <= 0.1 * g.area: return sg
    return g


def level_shapes(gs, ps, tol):
    """level_shape for many parcels at once: the same GEOS simplify on arrays (shapely 2), so the same shapes."""
    import shapely
    import numpy as np
    out = [None] * len(gs)
    todo = []
    for k, (g, p) in enumerate(zip(gs, ps)):
        if g is None or g.is_empty or math.sqrt(max(p.get("area_m2") or 0, 0)) < tol:
            out[k] = square(p["rep_x"], p["rep_y"], p.get("area_m2"))
        else: todo.append(k)
    todo = np.array(todo, dtype=np.int64)
    if len(todo):
        arr = np.empty(len(gs), dtype=object); arr[:] = gs
        area = shapely.area(arr[todo])
        for t in (tol, tol / 4, tol / 16):
            if not len(todo): break
            sg = shapely.simplify(arr[todo], t, preserve_topology=True)
            ok = ~shapely.is_empty(sg) & (np.abs(shapely.area(sg) - area) <= 0.1 * area)
            for k, g in zip(todo[ok], sg[ok]): out[k] = g
            todo, area = todo[~ok], area[~ok]
        for k in todo: out[k] = gs[k]
    return out


def search_key(text, n):
    """The first n letters and digits of a legal description or address, lower case and without macrons."""
    t = text or ""
    if not t.isascii(): t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return _NOT_ALNUM.sub("", t.lower())[:n]   # ASCII by now: isalnum() is exactly [a-z0-9] after lower()


import re as _re, unicodedata
_NOT_ALNUM = _re.compile(r"[^a-z0-9]")


KEY_MAX = 12   # "Section 12 Block II" files under "section12blo" when the "section" group is large


def data_id(root):
    """16 hex digits of a sha256 over every file under root, by path and content: the same data, the same name."""
    import hashlib
    h = hashlib.sha256()
    for d, _, names in sorted(os.walk(root)):
        for n in sorted(names):
            p = os.path.join(d, n)
            h.update(os.path.relpath(p, root).replace(os.sep, "/").encode() + b"\0")
            with open(p, "rb") as f: h.update(hashlib.sha256(f.read()).digest())
    return h.hexdigest()[:16]


def write_search_shards(rows, max_bytes=400_000, start=3):
    """Search split by the first letters of each legal description and address: 3 letters and digits, a longer prefix
    where a file would pass max_bytes. Each file holds the parcels whose description or address starts that way;
    returns the keys (the page picks the longest one the typed text starts with)."""
    from collections import defaultdict
    d = os.path.join(OUT, "data", "search"); os.makedirs(d, exist_ok=True)
    entries = []
    for pid, x, y, c, app, adr in rows:
        app, adr = (v if isinstance(v, str) else None for v in (app, adr))
        t = (app or "") + ("|" + adr if adr else "")
        for k in {search_key(app, KEY_MAX), search_key(adr, KEY_MAX)} - {""}: entries.append((k, [pid, round(x), round(y), c, t], len(t) + 30))
    def split(items, n):
        groups = defaultdict(list)
        for it in items: groups[it[0][:n]].append(it)
        for key, g in groups.items():
            if n < KEY_MAX and sum(it[2] for it in g) > max_bytes and any(len(it[0]) > n for it in g):
                yield from split(g, n + 1)
            else: yield key, [it[1] for it in g]
    keys = []
    for key, es in split(entries, start):
        dump_json(es, os.path.join(d, key + ".json"), separators=(",", ":"), ensure_ascii=False); keys.append(key)
    print(len(keys), "search files,", len(entries), "entries")
    return sorted(keys)


class Positions:
    """pid -> its place in a list of distinct ids, for many ids at once: the same numbers as a dict lookup, as numpy
    (a dict over 2.5M ids, ~20 times, took ~15 s). Raises KeyError for an id not in the list, as the dict did."""
    def __init__(self, ids):
        a = np.asarray(ids, "i8"); self.sorter = np.argsort(a, kind="stable"); self.sorted = a[self.sorter]
    def __call__(self, ids):
        q = np.asarray(ids, "i8"); i = np.minimum(np.searchsorted(self.sorted, q), max(len(self.sorted) - 1, 0))
        if len(q) and (len(self.sorted) == 0 or not np.array_equal(self.sorted[i], q)): raise KeyError("id not in the list")
        return self.sorter[i]


def colour_arrays(P, order, idx):
    """{measure: float32 array, one value per parcel in `order` (NaN for none)}."""
    out = {}
    det = [pid for pid in order if DETAIL_IDS is None or pid in DETAIL_IDS]
    last = (None, None)   # every measure's query lists the same parcels, mostly in the same order: positions found once
    at = Positions(order)
    for key, *_ in MEASURES:
        a = np.full(len(order), np.nan, "f4")
        if key in NATVALS:   # the whole country in one go, then the detailed parcels (council values come first there)
            ids, v = NATVALS[key]
            if last[0] is None or not np.array_equal(last[0], ids): last = (ids, at(ids))
            a[last[1]] = v
        for pid in det:
            v = P[pid].get(key)
            if v is not None:
                q = num(key, v)
                if q is not None: a[idx[pid]] = q
        out[key] = a
    return out


def blend_cells(P, order, V, cell):
    """Parcels smaller than a cell, blended per cell: (is_small per parcel, cells) where cells holds x, y, area and
    council code per cell and {measure: area-weighted mean}. A cell's square has the summed area of its parcels."""
    x = np.array([P[i]["rep_x"] for i in order]); y = np.array([P[i]["rep_y"] for i in order])
    area = np.array([max(P[i].get("area_m2") or 0.0, 0.0) for i in order]); cc = np.array([COUNCILS[P[i]["c"]] for i in order])
    small = (area < cell * cell) & (area > 0)
    key = np.floor(x[small] / cell).astype("i8") * 1_000_000 + np.floor(y[small] / cell).astype("i8")
    ukey, inv = np.unique(key, return_inverse=True); n = int(inv.max()) + 1 if len(inv) else 0
    w = area[small]; tot = np.bincount(inv, w, n)
    cells = dict(key=ukey, x=np.bincount(inv, w * x[small], n) / tot, y=np.bincount(inv, w * y[small], n) / tot, area=tot, vals={},
                 c=np.argmax(np.stack([np.bincount(inv, w * (cc[small] == k), n) for k in range(3)]), axis=0))
    for k, a in V.items():
        v = a[small].astype("f8"); ok = np.isfinite(v); den = np.bincount(inv, w * ok, n)
        if k in CATS:   # a category is not averaged: the cell takes the one covering most of its area
            share = np.stack([np.bincount(inv, w * (v == i + 1), n) for i in range(len(CATS[k]))])
            cells["vals"][k] = np.where(den > 0, share.argmax(axis=0) + 1.0, np.nan).astype("f4"); continue
        with np.errstate(invalid="ignore", divide="ignore"):
            cells["vals"][k] = np.where(den > 0, np.bincount(inv, np.where(ok, w * v, 0.0), n) / den, np.nan).astype("f4")
    return small, cells


def colour_files(V):
    """Write data/v/{measure}.bin.gz (gzipped; uint16 per place: its position on the colour scale, 0 for none; cut after its last value) for each measure with
    values, and return the list the page builds its menu and scales from."""
    os.makedirs(os.path.join(OUT, "data", "v"), exist_ok=True); out = []
    for key, label, unit, group, scale in MEASURES:
        a = V[key].astype("<f4"); fin = np.isfinite(a); ok = a[fin]
        if scale == "cat":   # stored as the category's place (1, 2, ...), 0 for none
            if len(ok) == 0: continue
            q = np.where(fin, np.nan_to_num(a), 0).astype("<u2")
            write_gz(os.path.join(OUT, "data", "v", key + ".bin.gz"), q[:int(np.flatnonzero(fin)[-1]) + 1].tobytes())
            out.append(dict(key=key, label=label, unit=unit, group=group, scale="cat", cats=CATS[key], lo=1, hi=len(CATS[key]), n=int(len(ok)),
                            counts=[int((ok == i + 1).sum()) for i in range(len(CATS[key]))], none=CAT_NONE.get(key, "No value"), **({"pal": CAT_PAL[key]} if key in CAT_PAL else {})))
            continue
        if len(ok) == 0 or ok.min() == ok.max(): continue   # nothing to show
        lo, hi = FIXED.get(key, (float(np.percentile(ok, 2)), float(np.percentile(ok, 98))))
        if hi <= lo: lo, hi = float(ok.min()), float(ok.max())
        if scale == "log": lo, hi = max(lo, 1.0), max(hi, 10.0)
        if scale == "sqrt": lo = max(lo, 0.0)
        # stored as the place on the colour scale: 0 for no value, 1 to 65535 from lo to hi (in the scale's own
        # terms: square root or log), half the size of the numbers themselves; the panel's exact values are in data/detail
        tf = dict(lin=lambda v: v, sqrt=lambda v: np.sqrt(np.maximum(v, 0)), log=lambda v: np.log10(np.maximum(v, 1)))[scale]
        with np.errstate(invalid="ignore"):
            t = np.clip((tf(a.astype("f8")) - tf(lo)) / (tf(hi) - tf(lo)), 0, 1)
        q = np.where(fin, 1 + np.round(np.nan_to_num(t) * 65534), 0).astype("<u2")
        write_gz(os.path.join(OUT, "data", "v", key + ".bin.gz"), q[:int(np.flatnonzero(fin)[-1]) + 1].tobytes())
        out.append(dict(key=key, label=label, unit=unit, group=group, scale=scale, lo=lo, hi=hi, n=int(len(ok)),
                        clipped_lo=bool(ok.min() < lo), clipped_hi=bool(ok.max() > hi)))
    print(len(out), "measures to colour by")
    return out


def encode(items):
    """One piece: [(id, council code, [measure values], geometry)] as bytes (see the module docstring). Done for the
    whole piece at once with shapely's array functions; byte for byte what encode_slow gives, which is still used for
    the rare piece with a ring of under 3 points, a step too long for int16, or heights (z)."""
    import shapely
    if not items: return encode_slow(items)
    geoms = np.array([g for _, _, _, g in items], dtype=object)
    if shapely.has_z(geoms).any(): return encode_slow(items)
    parts, pitem = shapely.get_parts(geoms, return_index=True)
    poly = shapely.get_type_id(parts) == 3
    parts, pitem = parts[poly], pitem[poly]
    rings, rpoly = shapely.get_rings(parts, return_index=True)
    ritem = pitem[rpoly]
    starts_poly = np.ones(len(rings), bool)          # a polygon's first ring is its outside, the rest holes
    if len(rings): starts_poly[1:] = rpoly[1:] != rpoly[:-1]
    hole = ~starts_poly
    xy, cring = shapely.get_coordinates(rings, return_index=True)
    counts = np.bincount(cring, minlength=len(rings))
    n = counts - 1                                   # the closing point is left out
    if len(rings) and (n < 3).any(): return encode_slow(items)
    ends = np.cumsum(counts); keep = np.ones(len(xy), bool); keep[ends - 1] = False
    pts = np.round(xy[keep] * 2).astype(np.int64)
    first = np.concatenate([[0], np.cumsum(n)[:-1]]) if len(n) else np.zeros(0, np.int64)
    d = np.diff(pts, axis=0)
    inner = np.ones(len(d), bool); inner[first[1:] - 1] = False   # no step from one ring's last point to the next ring
    st = d[inner]
    if len(st) and np.abs(st).max() > 32000:        # long edges (clipped water, the sea at coarse levels): each is cut
        base = pts[:-1][inner]                       # into k steps ending on base + round(d * j / k), as encode_slow does
        k = np.maximum(1, np.ceil(np.abs(st).max(axis=1) / 32000).astype(np.int64))
        rep = np.repeat(np.arange(len(st)), k)
        j = np.arange(len(rep)) - np.repeat(np.cumsum(k) - k, k) + 1
        P = base[rep] + np.round(st[rep] * j[:, None] / k[rep][:, None]).astype(np.int64)
        prev = np.where((j == 1)[:, None], base[rep], np.roll(P, 1, axis=0))
        st = P - prev
        n = 1 + np.bincount(np.repeat(np.arange(len(n)), n - 1), weights=k, minlength=len(n)).astype(np.int64)
    ids = [pid for pid, _, _, _ in items]; cc = [c for _, c, _, _ in items]; vals = [v for _, _, v, _ in items]
    rper = np.bincount(ritem, minlength=len(items))
    rlen = n.astype(np.int64) | np.where(hole, 0x80000000, 0)
    starts = pts[first] if len(n) else np.zeros((0, 2), np.int64)
    nv = int(n.sum())
    if not len(st): st = np.zeros((0, 2))
    pad = lambda b: b + b"\0" * (-len(b) % 4)
    return (b"LQC1" + struct.pack("<3I", len(ids), len(rlen), nv) + np.array(ids, "<i4").tobytes()
            + np.array(vals, "<f4").reshape(-1).tobytes() + np.array(rlen, "<u4").tobytes()
            + np.array(starts, "<i4").reshape(-1).tobytes() + pad(np.array(rper, "<u2").tobytes())
            + pad(np.array(cc, "u1").tobytes()) + st.astype("<i2").tobytes())


def encode_slow(items):
    """One piece: [(id, council code, [measure values], geometry)] as bytes (see the module docstring)."""
    ids, cc, vals, rper, rlen, starts, steps = [], [], [], [], [], [], []
    for pid, c, v, g in items:
        rings = [(r, k > 0) for poly in getattr(g, "geoms", [g]) if poly.geom_type == "Polygon"
                 for k, r in enumerate([poly.exterior, *poly.interiors])]
        ids.append(pid); cc.append(c); vals.append(v); rper.append(len(rings))
        for r, hole in rings:
            pts = np.round(np.asarray(r.coords)[:-1] * 2).astype(np.int64)
            if len(pts) < 3: pts = np.vstack([pts, pts[-1:] + 1, pts[-1:] + [0, 1]])[:3]
            d = np.diff(pts, axis=0)
            if len(d) == 0 or np.abs(d).max() <= 32000:   # every step fits in int16 as it is (nearly always): no loop
                out = pts
            else:                                          # a long edge is cut into steps that fit; each ends on q
                out = [pts[0]]
                for q in pts[1:]:
                    d = q - out[-1]; k = max(1, int(np.ceil(np.abs(d).max() / 32000))); base = out[-1]
                    for j in range(1, k + 1): out.append(base + np.round(d * j / k).astype(np.int64))
                out = np.array(out)
            rlen.append(len(out) | (0x80000000 if hole else 0)); starts.append(out[0]); steps.append(np.diff(out, axis=0))
    nv = int(sum(n & 0x7FFFFFFF for n in rlen))
    st = np.concatenate([s for s in steps if len(s)]) if any(len(s) for s in steps) else np.zeros((0, 2))
    pad = lambda b: b + b"\0" * (-len(b) % 4)
    return (b"LQC1" + struct.pack("<3I", len(ids), len(rlen), nv) + np.array(ids, "<i4").tobytes()
            + np.array(vals, "<f4").reshape(-1).tobytes() + np.array(rlen, "<u4").tobytes()
            + np.array(starts, "<i4").reshape(-1).tobytes() + pad(np.array(rper, "<u2").tobytes())
            + pad(np.array(cc, "u1").tobytes()) + st.astype("<i2").tobytes())


def sea_parts(P, geoms, water_pct, land):
    """Each parcel's part outside the land outline, for parcels the national index measured as part water (unknown
    water, None, draws nothing). The outline is clipped to each parcel first (T-117, T-119)."""
    from shapely import STRtree, clip_by_rect
    from shapely.ops import unary_union
    return [sea for _, sea in sea_parts_by_parcel(P, geoms, water_pct, land)]


def sea_parts_by_parcel(P, geoms, water_pct, land):
    """sea_parts as (parcel id, sea part) pairs, in P's order."""
    from shapely import STRtree, clip_by_rect
    from shapely.ops import unary_union
    lt = STRtree(land) if land else None; out = []
    for pid in P:
        g = geoms.get(pid)
        if g is None or not water_pct.get(pid) or lt is None: continue
        near = [c for c in (clip_by_rect(land[i], *g.bounds) for i in lt.query(g)) if not c.is_empty]
        sea = g.difference(unary_union(near)) if near else g
        if not sea.is_empty and sea.area > 1: out.append((pid, sea))
    return out


def land_outline(bounds):
    """LINZ's NZ Coastline land polygons at 5 m over bounds, clipped (the national index's sea is outside these)."""
    import arcgis, overlays
    x0, y0, x1, y1 = bounds; out = []
    for f in arcgis.query_all("https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/LINZ_NZ_Coastline/FeatureServer/0",
                              dict(where="1=1", geometry=f"{x0},{y0},{x1},{y1}", geometryType="esriGeometryEnvelope", inSR=2193,
                                   spatialRel="esriSpatialRelIntersects", outFields="id", outSR=2193, maxAllowableOffset=5), workers=1):
        g = clip_by_rect(overlays.repaired(shape(f["geometry"])), x0, y0, x1, y1)
        if not g.is_empty: out.append(g)
    return out


def coastline(bounds):
    import arcgis, overlays
    x0, y0, x1, y1 = bounds; land = []
    for f in arcgis.query_all("https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/LINZ_NZ_Coastline/FeatureServer/0",
                              dict(where="1=1", geometry=f"{x0},{y0},{x1},{y1}", geometryType="esriGeometryEnvelope", inSR=2193,
                                   spatialRel="esriSpatialRelIntersects", outFields="id", outSR=2193, maxAllowableOffset=30 if NATIONAL else 15), workers=1):
        g = clip_by_rect(overlays.repaired(shape(f["geometry"])), x0, y0, x1, y1)
        for poly in getattr(g, "geoms", [g]):
            if poly.geom_type != "Polygon" or poly.area < 2000: continue
            land.append([[int(round(v)) for xy in r.coords[:-1] for v in xy] for r in [poly.exterior, *poly.interiors]])
    return land


def water(bounds):
    """Rivers and lakes: LINZ river and stream bed parcels (not in the parcel rows) and Topo50 lake polygons, clipped."""
    import arcgis, overlays
    x0, y0, x1, y1 = bounds; out = []
    svc = "https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/"
    for url, where in [(svc + "LINZ_NZ_Primary_Parcels/FeatureServer/0", "parcel_intent IN ('Hydro','Riverbed','Streambed')"),
                       (svc + "NZ_Lake_Polygons_Topo_1_50k/FeatureServer/0", "1=1"),
                       (svc + "LINZ_NZ_River_Name_Polygons_Pilot/FeatureServer/0", "1=1")]:
        # the whole country in one query is too much for the parcel service: it gives up after about 55 s ("Unable to
        # perform query"; a 200 km block took that long, an 80 km block 14 s). Nationally it is asked in 80 km blocks,
        # only where the national index has tiles, four at a time; a feature in two blocks is kept once, by object id
        if NATIONAL:
            step = 80_000
            tiles = json.load(open(os.path.join(ROOT, "pipeline", "nz_tiles.json")))
            blocks = sorted({(math.floor(t[0] / step) * step, math.floor(t[1] / step) * step) for t in tiles})
            boxes = [(bx, by, bx + step, by + step) for bx, by in blocks]
        else: boxes = [(x0, y0, x1, y1)]
        from concurrent.futures import ThreadPoolExecutor
        ask = lambda bb: arcgis.query_all(url, dict(where=where, geometry=",".join(str(v) for v in bb), geometryType="esriGeometryEnvelope",
                                                     inSR=2193, spatialRel="esriSpatialRelIntersects", outFields="OBJECTID", outSR=2193,
                                                     maxAllowableOffset=2 if NATIONAL else 0.5), workers=4 if "Primary_Parcels" in url else 2)
        with ThreadPoolExecutor(4 if NATIONAL else 1) as ex: got = list(ex.map(ask, boxes))
        seen = set(); feats = []
        for fs in got:
            for f in fs:
                k = (f.get("properties") or {}).get("OBJECTID", f.get("id"))
                if k is not None and k in seen: continue
                seen.add(k); feats.append(f)
        for f in feats:
            if not f.get("geometry"): continue
            g = clip_by_rect(overlays.repaired(shape(f["geometry"])), x0, y0, x1, y1)
            if not g.is_empty and g.area > 0: out.append((g, "Primary_Parcels" not in url))
    return out


def outside_layers(bounds):
    """(coastline for meta, water, land outline): fetched from LINZ, or with LQ_LAYERS set, read from that folder's saved
    copy for this national index and bounds (saved on the first build that needs it). Two builds of the same index then
    draw the same water (3 Dec: live fetches differed in 15 sea pieces) and skip about 5 minutes of fetching."""
    import hashlib, pickle
    from shapely import wkb as _w
    snap = os.environ.get("LQ_LAYERS")
    if not snap: return coastline(bounds), water(bounds), land_outline(bounds)
    built = json.load(open(os.path.join(NATIONAL, "provenance.json")))["built"] if NATIONAL else "pilot"
    key = hashlib.sha256(json.dumps([1, built, list(bounds), bool(NATIONAL), FULL]).encode()).hexdigest()[:16]
    f = os.path.join(snap, f"layers-{key}.pkl.gz")
    if os.path.exists(f):
        d = pickle.loads(gzip.decompress(open(f, "rb").read()))
        print("outside layers from", f)
        return d["coast"], [(_w.loads(b), lake) for b, lake in d["water"]], [_w.loads(b) for b in d["land"]]
    coast, wat, land = coastline(bounds), water(bounds), land_outline(bounds)
    d = dict(built=built, bounds=list(bounds), coast=coast, water=[(_w.dumps(g), lake) for g, lake in wat], land=[_w.dumps(g) for g in land])
    os.makedirs(snap, exist_ok=True); tmp = f + ".tmp"
    open(tmp, "wb").write(gzip.compress(pickle.dumps(d), 6)); os.replace(tmp, f)
    print("outside layers saved to", f)
    # the saved copy is what is drawn, so this build matches the next one that reads it (WKB keeps every coordinate)
    return coast, [(_w.loads(b), lake) for b, lake in d["water"]], [_w.loads(b) for b in d["land"]]


def stable_places(prev, sections):
    """Places in the value files, kept from build to build (incremental build, step 2): sections is a list of
    (name, keys in their order for a fresh numbering, spare share). With prev (the last build's state) each key keeps its
    place, a gone key's place is freed, and new keys take the lowest free places of their section in the given order;
    when a section has too few, everything is numbered afresh. Fresh: each section in turn, its keys in the given order,
    then its spare room. Returns ({name: places (int64, aligned with keys)}, state for the next build)."""
    def fresh():
        out, st, start = {}, dict(names=[s[0] for s in sections], starts=[], caps=[]), 0
        for name, keys, spare in sections:
            n = len(keys); cap = n + math.ceil(n * spare)
            out[name] = start + np.arange(n, dtype="i8"); st["starts"].append(start); st["caps"].append(cap)
            st["keys_" + name], st["places_" + name] = np.asarray(keys, "i8"), out[name]; start += cap
        st["total"] = start
        return out, st
    if prev is None or list(prev["names"]) != [s[0] for s in sections]: return fresh()
    out, st = {}, dict(names=list(prev["names"]), starts=list(prev["starts"]), caps=list(prev["caps"]), total=int(prev["total"]))
    for (name, keys, _), start, cap in zip(sections, st["starts"], st["caps"]):
        keys = np.asarray(keys, "i8"); pk, pp = prev["keys_" + name], prev["places_" + name]
        o = np.argsort(pk, kind="stable"); pk, pp = pk[o], pp[o]
        pos = np.minimum(np.searchsorted(pk, keys), max(len(pk) - 1, 0))
        found = (pk[pos] == keys) if len(pk) else np.zeros(len(keys), bool)
        places = np.where(found, pp[pos] if len(pk) else 0, -1)
        free = np.setdiff1d(np.arange(start, start + cap, dtype="i8"), places[found])
        m = int((~found).sum())
        if m > len(free): return fresh()
        places[~found] = free[:m]
        out[name] = places; st["keys_" + name], st["places_" + name] = keys, places
    return out, st


def main():
    if os.path.exists(OUT): shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "data", "detail"))
    P, shapes, stats = parcels()
    print(len(P), "parcels,", len(shapes), "shapes")
    geoms = {pid: wkb.loads(b) for pid, b in shapes.items()}
    xs = [p["rep_x"] for p in P.values()]; ys = [p["rep_y"] for p in P.values()]
    bounds = (min(xs) - 20000, min(ys) - 20000, max(xs) + 20000, max(ys) + 20000)
    # places in the value files: detailed parcels, then the blended cells (those holding council parcels first), then
    # the other parcels; so a measure only the councils have is a short file
    isdet = (lambda pid: True) if DETAIL_IDS is None or FULL else DETAIL_IDS.__contains__
    order = sorted(pid for pid in P if isdet(pid)); nd = len(order); order += sorted(pid for pid in P if not isdet(pid))
    idx = {pid: i for i, pid in enumerate(order)}
    V = colour_arrays(P, order, idx); NATVALS.clear()
    blends = {}
    for li, cell in CELLS.items():
        small, cells = blend_cells(P, order, V, cell)
        blends[li] = (set(np.array(order)[small].tolist()), cells); print(f"level {li}: {int(small.sum())} parcels blended into {len(cells['area'])} cells of {cell:.0f} m")
    # places: detailed parcels, then the blended cells (all levels' council cells first, then the rest), then the other
    # parcels. With LQ_PLACES (a state file) each keeps its place from the last build, with spare room per section, so a
    # new parcel does not shift every later place and change every piece (proposal 2026-12-04-incremental-map-build)
    ck = []
    for want_council in (True, False):
        for li, (_, cells) in blends.items():
            m = (cells["c"] != COUNCILS["n"]) == want_council; ck.append(li * 10**12 + cells["key"][m])
    ck = np.concatenate(ck) if ck else np.zeros(0, "i8")
    state_file = os.environ.get("LQ_PLACES"); prev = None
    if state_file and os.path.exists(state_file):
        with np.load(state_file) as z: prev = {k: z[k] for k in z.files}
    spare = (0.02, 0.05) if state_file else (0, 0)   # without a state file: the plain numbering, no gaps
    pl, STATE = stable_places(prev, [("det", order[:nd], spare[0]), ("cell", ck, spare[1]), ("rest", order[nd:], spare[0])])
    pplace = np.concatenate([pl["det"], pl["rest"]])   # in `order`
    pmap = dict(zip(order, pplace.tolist())); place = pmap.__getitem__
    cplace = dict(zip(ck.tolist(), pl["cell"].tolist()))
    for li, (_, cells) in blends.items(): cells["place"] = np.array([cplace[li * 10**12 + int(k)] for k in cells["key"]], "i8")
    for k in V:
        a = np.full(STATE["total"], np.nan, "f4"); a[pplace] = V[k]
        for li, (_, cells) in blends.items(): a[cells["place"]] = cells["vals"][k]
        V[k] = a
    COAST, WATERS, LAND = outside_layers(bounds)
    meta = dict(origin=ORIGIN, levels=[], measures=["index"], colours=colour_files(V), councils=list(COUNCILS),
                detail_fields=DETAIL, notes=NOTES, group_notes=group_notes(), area_stats=area_stats_file(), stats=stats, national=bool(NATIONAL), full=FULL,
                bounds=bounds, parcels=len(P), land=COAST)
    if NATIONAL: meta["fit"] = [1060000, 4730000, 2100000, 6200000]   # the North, South and Stewart islands
    del V
    # Topo50 lakes and LINZ's river areas (1:50k) are drawn whole, over the parcels. Three rules that cut them where
    # they overlap land parcels each erased real water (small lakes in farm parcels, rivers whose banks are parcel
    # boundaries), so none is used: an edge can stray a few metres over a section, and the legend says edges are
    # approximate. Each parcel's own water share is measured separately (national index water_pct) (T-109 to T-116)
    waters = [g for g, _ in WATERS if not g.is_empty and g.area > 1]
    print(len(waters), "water polygons, drawn whole")
    # the sea inside parcels (seabed and marina parcels, tidal flats) is drawn as water too: each parcel's part outside
    # LINZ's land outline (at 5 m, as the national index measures it) (T-117)
    land = LAND
    from shapely import STRtree as _T
    from shapely.ops import unary_union as _U
    # piece cache (LQ_CACHE, incremental build step 2): a piece whose inputs are unchanged since a build that drew it is
    # linked from there instead of drawn again; the inputs are fingerprinted below, the drawing code by its own text
    import hashlib, inspect, pickle, shapely
    cache_dir = os.environ.get("LQ_CACHE")
    hb = lambda b: hashlib.blake2b(b, digest_size=16).digest()
    draw_id = hb("\0".join([inspect.getsource(f) for f in (main, encode, level_shapes, square, write_gz, sea_parts, sea_parts_by_parcel)] +
                           [repr((ORIGIN, LEVELS, WATER, COUNCILS, CELLS)), shapely.geos_version_string, np.__version__]).encode())
    shash = {pid: hb(b) for pid, b in shapes.items()}
    if cache_dir:
        os.makedirs(os.path.join(cache_dir, "pieces"), exist_ok=True)
        land_id = hb(b"".join(hb(g.wkb) for g in land))
        sf = os.path.join(cache_dir, "seas.pkl")
        old = pickle.load(open(sf, "rb")) if os.path.exists(sf) else {}
        if old.get("id") != (draw_id, land_id): old = {}
        want = [pid for pid in P if geoms.get(pid) is not None and WATER_PCT.get(pid)]   # those sea_parts draws for
        todo = {pid: P[pid] for pid in want if pid not in old.get("p", {}) or old["p"][pid][0] != shash[pid]}
        got = dict(sea_parts_by_parcel(todo, geoms, WATER_PCT, land))
        new = {pid: (shash[pid], got[pid].wkb if pid in got else b"") for pid in todo}
        keep = {pid: (old["p"][pid] if pid not in new else new[pid]) for pid in want}
        seas = [wkb.loads(keep[pid][1]) for pid in want if keep[pid][1]]
        tmp = sf + ".tmp"; pickle.dump(dict(id=(draw_id, land_id), p=keep), open(tmp, "wb")); os.replace(tmp, sf)
        print(f"sea parts: {len(todo)} parcels drawn, {len(want) - len(todo)} from the cache")
    else: seas = sea_parts(P, geoms, WATER_PCT, land)
    waters += seas; n_sea = len(seas)
    whash = [hb(g.wkb) for g in waters]
    wrp = [(rp.x, rp.y) for rp in (g.representative_point() for g in waters)]   # once, not once a level
    at = Positions(list(P))   # = pos, for many parcels at once
    pos = {pid: k for k, pid in enumerate(P)}
    REC = np.zeros(len(P), dtype=[("place", "<i8"), ("c", "<i8"), ("h", "S16"), ("a", "<f8"), ("x", "<f8"), ("y", "<f8")])
    for pid, k in pos.items():
        p = P[pid]; a = p.get("area_m2")
        REC[k] = (place(pid), COUNCILS[p["c"]], shash.get(pid, b""), np.nan if a is None else a, p["rep_x"], p["rep_y"])
    used, hits = {}, [0, 0]   # fingerprint -> [index entry, unzipped size] for this build; drawn, linked
    mf = os.path.join(cache_dir, "pieces.json") if cache_dir else None
    cached = json.load(open(mf)) if mf and os.path.exists(mf) else {}
    print(n_sea, "parcels with sea drawn over them")
    nanv = [-1.0]   # water: no parcel
    def write_level(name, side, tol, pids_in, with_water, cells=None, detail=False):
        os.makedirs(os.path.join(OUT, "data", f"L{name}"))
        pieces, blended, wetid = {}, {}, {}
        for pid in pids_in:
            p = P[pid]; k = (int((p["rep_x"] - ORIGIN[0]) // side), int((p["rep_y"] - ORIGIN[1]) // side))
            pieces.setdefault(k, []).append(pid)
        if cells is not None:
            for q in range(len(cells["area"])):
                k = (int((cells["x"][q] - ORIGIN[0]) // side), int((cells["y"][q] - ORIGIN[1]) // side))
                blended.setdefault(k, []).append(q); pieces.setdefault(k, [])
        for wi, g in enumerate(waters if with_water else []):   # water; anything smaller than about a pixel there is left out
            if g.area < 4 * tol * tol: continue
            k = (int((wrp[wi][0] - ORIGIN[0]) // side), int((wrp[wi][1] - ORIGIN[1]) // side))
            wetid.setdefault(k, []).append(wi); pieces.setdefault(k, [])
        index, total = {}, 0
        for (i, j), pids in sorted(pieces.items()):
            key = f"{i}_{j}"; fp = None
            if cache_dir:   # everything that sets this piece's bytes
                h = hashlib.blake2b(draw_id + f"|{name}|{side}|{tol}|{key}|{len(pids)}".encode(), digest_size=20)
                h.update(np.asarray(pids, "<i8").tobytes()); h.update(REC[at(pids)].tobytes())
                qs = np.asarray(blended.get((i, j), []), "i8")
                if len(qs): h.update(np.stack([cells[f][qs].astype("<f8") for f in ("x", "y", "area", "c", "place")]).tobytes())
                h.update(b"".join(whash[w] for w in wetid.get((i, j), [])))
                fp = h.hexdigest(); cf = os.path.join(cache_dir, "pieces", fp + ".bin.gz"); ent = used.get(fp) or cached.get(fp)
                if ent and os.path.exists(cf):
                    os.link(cf, os.path.join(OUT, "data", f"L{name}", key + ".bin.gz"))
                    index[key] = ent[0]; used[fp] = ent; total += ent[1]; hits[0] += 1
            if fp is None or key not in index:
                hits[1] += 1
                items, bb = [], [math.inf, math.inf, -math.inf, -math.inf]
                shapes = level_shapes([geoms.get(pid) for pid in pids], [P[pid] for pid in pids], tol)
                for pid, g in zip(pids, shapes):
                    p = P[pid]
                    b = g.bounds; bb = [min(bb[0], b[0]), min(bb[1], b[1]), max(bb[2], b[2]), max(bb[3], b[3])]
                    v = [float(place(pid))]   # the parcel's place in the value files (exact in float32 up to 16.7 million)
                    items.append((pid, COUNCILS[p["c"]], v, g))   # water is drawn over parcels from the water layers, not by parcel
                for q in blended.get((i, j), []):   # a blended cell: never selected (id -2)
                    g = square(cells["x"][q], cells["y"][q], cells["area"][q])
                    b = g.bounds; bb = [min(bb[0], b[0]), min(bb[1], b[1]), max(bb[2], b[2]), max(bb[3], b[3])]
                    items.append((-2, int(cells["c"][q]), [float(cells["place"][q])], g))
                for wi in wetid.get((i, j), []):   # simplified for this level only when the piece is drawn (4 Dec: all water
                    g = waters[wi].simplify(tol, preserve_topology=True)   # every level took ~25 s with every piece cached)
                    if g.is_empty: raise RuntimeError(f"water {wi} simplified to nothing at {tol} m")   # never seen (327,280 checked 4 Dec); was left out
                    b = g.bounds; bb = [min(bb[0], b[0]), min(bb[1], b[1]), max(bb[2], b[2]), max(bb[3], b[3])]
                    items.append((-1, WATER, nanv, g))
                blob = encode(items)
                write_gz(os.path.join(OUT, "data", f"L{name}", key + ".bin.gz"), blob)
                index[key] = [round(x) for x in bb] + [len(pids)]; total += len(blob)
                if fp:   # kept for the next build (written beside, then linked, so a stopped build leaves no half file)
                    tmp = cf + ".tmp"; open(tmp, "wb").write(open(os.path.join(OUT, "data", f"L{name}", key + ".bin.gz"), "rb").read())
                    os.replace(tmp, cf); used[fp] = [index[key], len(blob)]
            if detail and pids:   # the side panel's values, in the same squares as full detail
                full = [pid for pid in pids if DETAIL_IDS is None or pid in DETAIL_IDS]
                det = {str(pid): [v if v is None or type(v) is str else clean(v) for v in map(P[pid].get, DETAIL)] for pid in full}
                rest = [pid for pid in pids if str(pid) not in det and NAT is not None]   # det is keyed by text
                if rest:
                    sub = NAT.reindex(rest)   # column by column (clean_column), then one row per parcel
                    cols_ = [["n"] * len(rest) if f == "c" else clean_column(sub[f]) if f in sub.columns else [None] * len(rest) for f in DETAIL]
                    det.update(zip(map(str, rest), map(list, zip(*cols_))))
                blob = json.dumps(det, separators=(",", ":"), ensure_ascii=False).encode()
                parts = -(-len(blob) // DETAIL_MAX)
                if parts <= 1: open(os.path.join(OUT, "data", "detail", key + ".json"), "wb").write(blob)
                else:   # a city square too large for one file (Cloudflare: 25 MiB a file): split by parcel id, id % parts
                    for n in range(parts):
                        sub = {k: v for k, v in det.items() if int(k) % parts == n}
                        dump_json(sub, os.path.join(OUT, "data", "detail", f"{key}~{n}.json"), separators=(",", ":"), ensure_ascii=False)
                    DETAIL_PARTS[key] = parts
        print(f"level {name}: {len(index)} pieces, {total / 1e6:.1f} MB", flush=True)
        return dict(side=side, tol=tol, pieces=index)

    detailed = [pid for pid in P if isdet(pid)]; others = [pid for pid in P if not isdet(pid)]
    for li, (side, tol) in enumerate(LEVELS):
        if li == 0: meta["levels"].append(write_level(0, side, tol, detailed, not NATIONAL or FULL, detail=True))
        elif li == 1 and NATIONAL and others:   # the parcels without full detail apart, so level 0 views can draw them too; water with them
            meta["levels"].append(write_level(1, side, tol, detailed, False))
            meta["rest"] = write_level("R", side, tol, others, True)
        elif li in blends:
            gone, cells = blends[li]
            meta["levels"].append(write_level(li, side, tol, [pid for pid in P if pid not in gone], True, cells))
        else: meta["levels"].append(write_level(li, side, tol, list(P), True))
    if cache_dir:   # keep only this build's pieces
        tmp = mf + ".tmp"; dump_json(used, tmp); os.replace(tmp, mf)
        for f in os.listdir(os.path.join(cache_dir, "pieces")):
            if f.endswith(".bin.gz") and f[:-7] not in used: os.remove(os.path.join(cache_dir, "pieces", f))
        print(f"pieces: {hits[0]} from the cache, {hits[1]} drawn")
    def search_rows():
        for pid, p in P.items():
            if not isdet(pid): continue
            if DETAIL_IDS is None or pid in DETAIL_IDS or NAT is None:
                yield pid, p["rep_x"], p["rep_y"], p["c"], p.get("appellation"), p.get("address")
        if FULL and NAT is not None:
            text = lambda v: v if isinstance(v, str) and v else None   # pandas gives NaN for a missing address
            for pid, app, adr in zip(NAT.index.tolist(), NAT["appellation"].tolist(), NAT["address"].tolist()):
                p = P[pid]; yield pid, p["rep_x"], p["rep_y"], "n", text(app), text(adr)
    if not FULL:
        srch = dict(id=[], x=[], y=[], t=[], c=[])
        for pid, x, y, c, app, adr in search_rows():
            srch["id"].append(pid); srch["x"].append(round(x)); srch["y"].append(round(y)); srch["c"].append(c)
            srch["t"].append((app or "") + ("|" + adr if adr else ""))
        dump_json(srch, os.path.join(OUT, "data", "search.json"), separators=(",", ":"), ensure_ascii=False)
    else:
        # served from Cloudflare (20,000 files, D-29): fewer, larger files (about 3,400 of up to 1 MB, from two letters on)
        meta["search_keys"] = write_search_shards(search_rows(), 1_000_000, 2) if FULL else write_search_shards(search_rows())
    if DETAIL_PARTS: meta["detail_parts"] = DETAIL_PARTS
    dump_json(meta, os.path.join(OUT, "data", "meta.json"), separators=(",", ":"))
    here = os.path.dirname(os.path.abspath(__file__))
    # the data's own name: a hash of every data file, so a build whose data has not changed keeps its folder on R2 and
    # browsers keep their copies (map.js adds it to every data file); the script's stamp is a hash of its own text, so
    # a changed map.js reaches browsers even when the data (and so the build) is the same (3 Dec: a page-only publish
    # kept the old stamp and browsers kept the old script); publish_full.sh --no-build stamps the same way
    build = data_id(os.path.join(OUT, "data"))
    import hashlib
    stamp = hashlib.sha256(open(os.path.join(here, "map.js"), "rb").read()).hexdigest()[:12]
    page = open(os.path.join(here, "map.html")).read()
    assert '<script src="map.js"></script>' in page
    data_url = os.environ.get("LQ_DATA_URL")   # the data on R2 (D-26): under builds/{build}/, so a page and its data always match
    data_js = f' window.LQ_DATA = "{data_url.rstrip("/")}/builds/{build}/";' if data_url else ""
    page = page.replace('<script src="map.js"></script>', f'<script>window.LQ_BUILD = "{build}";{data_js}</script>\n<script src="map.js?v={stamp}"></script>')
    open(os.path.join(OUT, "BUILD.txt"), "w").write(build)
    if state_file:   # the places for the next build, once this one is complete
        tmp = state_file + ".tmp.npz"; np.savez(tmp, **STATE); os.replace(tmp, state_file)
    open(os.path.join(OUT, "index.html"), "w").write(page)
    shutil.copy(os.path.join(here, "map.js"), os.path.join(OUT, "map.js"))
    shutil.copy(os.path.join(here, "terms.html"), os.path.join(OUT, "terms.html"))   # T-138, linked from the footer
    shutil.copy(os.path.join(here, "vendor", "earcut-2.2.4.min.js"), os.path.join(OUT, "earcut.min.js"))
    open(os.path.join(OUT, ".nojekyll"), "w").write("")
    size = sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(OUT) for f in fs)
    print(f"site: {sum(len(fs) for _, _, fs in os.walk(OUT))} files, {size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
