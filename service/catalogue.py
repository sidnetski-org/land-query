"""Column and source catalogue for the query service (T-36).

`SOURCES.md` is the single record of each source's licence and fit for parcel use, and of each column's kind and
meaning; this module reads them from it. The one thing added here is which sources each column is computed from
(COLUMN_SOURCES). Tests check that every compiled column is covered and every source key is in the register.
"""
import os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
from councils import COUNCIL   # COUNCIL (environment) picks the council; Kāpiti Coast by default (T-87)
LICENCE = {"✅": "dataset licence", "◐": "portal-wide statement, to be confirmed in writing (T-35)"}
FIT = {"✅": "fit", "⚠": "use with caution", "❌": "not fit for parcel use", "—": "not applicable"}
FIT_RANK = {"fit": 0, "not applicable": 0, "use with caution": 1, "not fit for parcel use": 2, "unknown": 3}

# Columns never served in public mode whatever their licence (D-12: facts about land, never people)
PUBLIC_EXCLUDE = {"titles": "title references are a direct key to owner records; the title count is served instead (T-55)",
                  "title_types": "a title type such as Life Estate can describe a living person's interest (T-67, D-17)"}

# Defined in SOURCES.md but only computed by a full rebuild, so absent from results published by finish.py until one
# runs (T-82). The schema check allows these to be missing; nothing else does.
PENDING_COLUMNS = {"unmapped_structure_m2": "added at the next full rebuild (T-82)"}


def missing_columns(have, run_text):
    """Columns defined in SOURCES.md but absent from results. Pending columns may be absent only from results
    published by finish.py (RUN.txt says so): a full rebuild must have every column (eleventh review)."""
    defined = {pat.pattern[1:-1] for pat, _, _ in _COLUMNS if "\\w" not in pat.pattern}
    defined = {COUNCIL.RENAME_COLUMNS.get(c, c) for c in defined if not absent(c)}
    finished = "finish.py" in (run_text or "")
    return sorted(c for c in defined if c not in set(have) and not (finished and c in PENDING_COLUMNS))


def absent(col):
    """A column the council has no source for, left out of its results (T-87)."""
    return any(re.fullmatch(p, col) for p in COUNCIL.ABSENT_COLUMNS)

# Which sources each column is computed from, first match wins. Every derived value also depends on the parcel.
P = ["parcels"]
COUNCIL_COLUMN_SOURCES = [(p, s) for p, s in getattr(COUNCIL, "COLUMN_SOURCES", [])]   # a council's own, first
COLUMN_SOURCES = [
    (r"(unit_id|appellation|parcel_intent|survey_area_m2|titles|geometry_source|unit_source|area_m2|coverage_pct|rep_[xy]|bbox_\w+)", P),
    (r"block_id", []),
    (r"district_share_pct", P + ["district_outline"]),
    (r"title_count", P),  # counted from the parcel's own titles field
    (r"title_types", P + ["titles"]),
    (r"easements_n|land_covenants_n", P + ["nonprimary_parcels"]),
    (r"zones_total_pct", P + ["zones"]),
    # read at the viewpoint, which is chosen on open ground outside the 2021 building outlines (T-52)
    (r"wind_obstruction_pct", P + ["dem_2025", "dsm_2025", "buildings_2021"]),
    (r"wind_rel_height_m", P + ["dem_2025", "dsm_2025", "buildings_2021", "district_flow"]),
    (r"ground_min_minus_rbl_m|rbl_in_parcel_max_minus_ground_mean_m", P + ["flood_rbl_nzvd2016", "dem_2025"]),
    (r"rbl_\w+", P + ["flood_rbl_nzvd2016"]),
    (r"ww_head_ground_min_minus_invert_m", P + ["ww_node", "dem_2025", "sea_mask"]),
    (r"ww_mh_\w+", P + ["ww_node"]),
    (r"ww_pipe_\w+", P + ["ww_pipe"]),
    (r"sw_mh_\w+", P + ["sw_point"]),
    (r"ws_pipe_\w+", P + ["ws_pipe"]),
    (r"catchment_\w+", P + ["district_flow"]),
    (r"(zones|ovl_\w+|flood_\w+|wind_\w+|tsunami_zones|earthworks|gw_\w+)", None),  # an overlay: its own source key
    # the district grid masks the sea for coverage, and gives the flow its outlets and edge inflow (T-52)
    (r"lidar_coverage_pct|upslope_area_\w+|flow_path_m", P + ["dem_2025", "district_flow"]),
    (r"lidar_cells|ground_(min|mean|max)_m|slope_p\d+_deg", P + ["dem_2025", "sea_mask"]),  # sea cells removed (T-59)
    (r"dz_2021_2025_clear_\w+", P + ["dem_2025", "dem_2021", "dsm_2025", "sea_mask"]),
    (r"dz_2021_2025_\w+", P + ["dem_2025", "dem_2021", "sea_mask"]),
    (r"lidar_epoch_offset_block_m", ["dem_2025", "dem_2021", "dsm_2025"]),  # LiDAR only since T-54
    (r"buildings_coverage_pct", P + ["buildings_capture_area", "district_outline"]),
    (r"unmapped_structure_m2", P + ["dem_2025", "dsm_2025", "buildings_2021"]),
    (r"building_2021_m2|open_ground_m2|open_ground_slope_lt5_m2|level_open_\w+|platform_15m_earthworks_min_m3", P + ["dem_2025", "buildings_2021"]),
    (r"canopy_gt3m_open_pct|open_ground_clear_pct|winter_sun_\w+|horizon_\w+|sky_view_pct", P + ["dem_2025", "dsm_2025", "buildings_2021"]),
    (r"roof_\w+", P + ["dsm_2025", "buildings_2021"]),
]


def _table(text, heading, header_in_heading=False):
    """Rows of the first markdown table after `heading`, as lists of cell strings."""
    i = text.index(heading)
    rows = []
    for line in text[i:].splitlines()[1:]:
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not set("".join(cells)) <= set("- "): rows.append(cells)
        elif rows: break
    return rows if header_in_heading else rows[1:]  # without the header row


def _symbol(cell, table):
    for k in table:
        if cell.startswith(k): return table[k]
    return None


REGISTER = {"kapiti": "## Register", "porirua": "## Register: Porirua City"}       # each council's sources
COUNCIL_COLUMNS = {"porirua": "## Columns: Porirua City"}                           # a council's own column rows


def load(path=os.path.join(ROOT, "SOURCES.md"), council=COUNCIL.NAME):
    text = open(path, encoding="utf-8").read()
    sources = {}
    shared = ("titles", "nonprimary_parcels")   # LINZ rows every council uses, from the Kāpiti table
    if council != "kapiti":
        rows = [r for r in _table(text, REGISTER["kapiti"]) if any(f"`{k}`" in r[0] for k in shared)]
        rows += _table(text, REGISTER[council])
    else:
        rows = _table(text, REGISTER["kapiti"])
    for key_cell, dataset, lic, updated, fit, notes in (r[:6] for r in rows):
        for k in re.findall(r"`([^`]+)`", key_cell):
            sources[k] = dict(dataset=dataset, licence=lic, licence_status=_symbol(lic, LICENCE) or "unknown",
                              licence_cleared=lic.startswith("✅"), fit=_symbol(fit, FIT) or "unknown", updated=updated, notes=notes)
    exact, globs = [], []
    rows = _table(text[text.index("## Compiled columns"):], "| Columns | Kind | Meaning |", header_in_heading=True)
    if council in COUNCIL_COLUMNS:   # the council's own rows first: they win over the shared ones
        rows = _table(text, COUNCIL_COLUMNS[council]) + rows
    for cols, kind, meaning in (r[:3] for r in rows):
        for pat in re.findall(r"`([^`]+)`", cols):
            entry = (re.compile("^" + re.escape(pat).replace(r"\*", r"\w+") + "$"), kind, meaning)
            (globs if "*" in pat else exact).append(entry)
    return sources, exact + globs  # a column's own row wins over a pattern such as `wind_*` (T-52)


SOURCES, _COLUMNS = load()


LIDAR = {"dem_2025", "dsm_2025", "dem_2021"}


# Kāpiti's source keys in COLUMN_SOURCES as the council names them (T-87)
SOURCE_KEYS = getattr(COUNCIL, "SOURCE_KEYS", {})
LIDAR = {SOURCE_KEYS.get(k, k) for k in LIDAR}


def column_sources(col):
    for pat, src in COUNCIL_COLUMN_SOURCES + COLUMN_SOURCES:
        if re.fullmatch(pat, col):
            out = [col] + P if src is None else [SOURCE_KEYS.get(k, k) for k in src]
            # every LiDAR surface is masked by the district grid's sea before use (T-59, T-62)
            if LIDAR & set(out) and "sea_mask" not in out: out.append("sea_mask")
            return out
    return None


def column_meta(col):
    """Kind, meaning, sources, the weakest fit-for-parcel flag of its sources, and whether every source is licence-cleared."""
    kind = meaning = None
    for pat, k, m in _COLUMNS:
        if pat.match(col): kind, meaning = k, m; break
    src = column_sources(col)
    if src is None or kind is None: return None
    s = [SOURCES.get(k) for k in src]
    fit = max((x["fit"] if x else "unknown" for x in s), key=lambda f: FIT_RANK.get(f, 3), default="not applicable")
    return dict(kind=kind, meaning=meaning, sources=src, fit=fit,
                licence_cleared=all(x and x["licence_cleared"] for x in s))


# ---- the national index (T-102): its own register and column table in SOURCES.md, and its own sources per column ----
NATIONAL_COLUMN_SOURCES = [
    (r"unit_id|block_id|appellation|parcel_intent|land_district|survey_area_m2|area_m2|perimeter_m|compactness|width_m|rep_[xy]|bbox_\w+", ["parcels"]),
    (r"title_count|titles_not_found", ["parcels", "titles"]),
    (r"building_\w+|largest_building_m2|buildings_captured_to", ["parcels", "buildings"]),
    (r"address_count|address|suburb_locality|town_city", ["parcels", "addresses"]),
    # the official boundary first, then addresses, then localities (district_from says which)
    (r"territorial_authority|district_from", ["parcels", "districts", "addresses", "localities"]),
    (r"road_frontage_\w+", ["parcels", "roads"]),
    (r"coast_\w+", ["parcels", "coast"]),
    (r"water_pct", ["parcels", "lakes", "rivers", "land"]),
    (r"easements_n|land_covenants_n", ["parcels", "nonprimary"]),
    (r"ground_\w+|slope_\w+|flat_pct|steep_pct|low_lying_pct|lidar_pct|elevation_from|upslope_\w+", ["parcels", "elevation"]),
    (r"zone|zone_share_pct|zone_class|zone_standard|zone_plan", ["parcels", "zoning"]),
    (r"(flood|coastal)_area(_pct)?", ["parcels", "hazards"]),
    # the area ladder (T-132, pipeline/areas.py): the meshblock holding the parcel's point, and its NZDep2023 decile
    (r"mb2023|sa2_2023|sa2_name|urban_rural_name", ["parcels", "meshblocks"]),
    (r"nzdep_decile", ["parcels", "meshblocks", "nzdep"]),
    # the hazard join files (T-134, prepare_national.py --tsunami / --liquefaction): each council source is named in
    # the `tsunami` and `liquefaction` provenance entries, with its licence, credit and fetch date
    (r"tsunami_zone|tsunami_zone_pct|tsunami_zone_note", ["parcels", "tsunami"]),
    (r"liq_class|liq_pct|liq_note", ["parcels", "liquefaction"]),
    # public conservation land (T-139, prepare_national.py --conservation): DOC's layer, named in the `conservation` entry
    (r"cons_type|cons_dist_m|cons_name|cons_pct|cons_strip_m|cons_note", ["parcels", "conservation"]),
    # DOC tracks (T-139, prepare_national.py --tracks): DOC's Tracks layer, named in the `tracks` entry
    (r"track_type|track_dist_m|track_name|track_note", ["parcels", "tracks"]),
]


def load_national(path=os.path.join(ROOT, "SOURCES.md")):
    """(sources, column patterns) of the national index, from its register and column table."""
    text = open(path, encoding="utf-8").read()
    sources = {}
    for key_cell, dataset, lic, updated, fit, notes in (r[:6] for r in _table(text, "## Register: national index")):
        for k in re.findall(r"`([^`]+)`", key_cell):
            sources[k] = dict(dataset=dataset, licence=lic, licence_status=_symbol(lic, LICENCE) or "unknown",
                              licence_cleared=lic.startswith("✅"), fit=_symbol(fit, FIT) or "unknown", updated=updated, notes=notes)
    exact, globs = [], []
    for cols, kind, meaning in (r[:3] for r in _table(text, "## Columns: national index")):
        for pat in re.findall(r"`([^`]+)`", cols):
            entry = (re.compile("^" + re.escape(pat).replace(r"\*", r"\w+") + "$"), kind, meaning)
            (globs if "*" in pat else exact).append(entry)
    return sources, exact + globs


class National:
    """The catalogue for the national index, in place of a council's."""
    NAME, LABEL = "national", "New Zealand"
    DATASET_SOURCES = "LINZ data (parcels, titles, buildings, addresses, roads, coastline, LiDAR), Stats NZ district boundaries and Topo50 water"
    PARCELS_KEY = PARCELS_COPY = None
    ABOUT = dict(licence_note="LINZ and Stats NZ data, CC BY 4.0: attribute Land Information New Zealand and Stats NZ.",
                 boundary="Every primary parcel in New Zealand, including the Chathams and outlying islands; road parcels and "
                          "parcels LINZ marks as water or seabed are left out.",
                 empty_values="Empty means not known: no address, no ground data (the Chathams and outlying islands), the "
                              "water share of a parcel mostly over unproven sea, or a district no source could decide.")
    SOURCES, _COLUMNS = load_national()

    @classmethod
    def column_meta(cls, col):
        kind = meaning = None
        for pat, k, m in cls._COLUMNS:
            if pat.match(col): kind, meaning = k, m; break
        src = next((s for pat, s in NATIONAL_COLUMN_SOURCES if re.fullmatch(pat, col)), None)
        if src is None or kind is None: return None
        s = [cls.SOURCES.get(k) for k in src]
        fit = max((x["fit"] if x else "unknown" for x in s), key=lambda f: FIT_RANK.get(f, 3), default="not applicable")
        return dict(kind=kind, meaning=meaning, sources=src, fit=fit, licence_cleared=all(x and x["licence_cleared"] for x in s))
