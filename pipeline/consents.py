"""Building and resource consents per parcel (T-136, "Shovels for NZ"): design in
docs/proposals/2026-12-04-consents-layer.md.

Councils publish (or sell) consent lists in their own formats. Each list is read through a per-council column mapping
into one national schema (SCHEMA), matched to a parcel of the national index, merged with earlier lists (a consent
reappears as its status changes), rolled up by area, and cut into weekly "new consents in your area" exports.

Privacy (Privacy Act 2020, IPP 11; Case Note 324485 [2024] NZPrivCmr 3): the schema holds facts about land and
building work, never people. No names, contact details or free text are stored: a council column is read only if the
mapping names it for a schema field (and a mapping naming an applicant, owner, contact or notes column fails), the
council's description is read only to classify the work (work_class, building_use) and is then dropped, and every
output passes assert_no_personal().

The core is plain Python over dicts, so it runs anywhere; shapely (STRtree) and pandas are used only when present, to
read the national index and LINZ's addresses and to place a national number of address points quickly.

Usage (no network; council files arrive from the chief of staff). Consent files are CSV (a few hundred thousand rows a
year nationally):
  consents.py normalise LIST.csv COUNCIL_KEY SOURCE_DATE OUT.csv     # one council list -> OUT.csv + OUT.locations.csv
  consents.py match OUT.csv INDEX.parquet ADDRESSES.parquet MATCHED.csv
      INDEX: the national index (parcel_id, appellation, district, geometry_wkb); ADDRESSES: LINZ NZ Addresses
      (full_address, suburb_locality, town_city, territorial_authority, x, y in NZTM). Needs pandas and shapely.
  consents.py merge STORE.csv MATCHED.csv STORE.csv                  # the store so far + a new matched list
  consents.py rollup STORE.csv PARCEL_AREAS.csv OUT.csv              # weekly counts and values per area
  consents.py alert STORE.csv PARCEL_AREAS.csv SUBSCRIPTION.json OUT.csv
      PARCEL_AREAS: areas.py's parcel_areas (parcel_id, sa2_2023, sa2_name, ta_name, region_name), as CSV.
"""
import csv, json, math, os, re, sys
from collections import defaultdict
from datetime import date, datetime, timedelta

# ---------------------------------------------------------------- schema

# (column, type, kind, meaning). kind as everywhere in land-query: published (as the council gives it), derived (by a
# stated rule from published values), or source (where and when the row came from).
SCHEMA = [
    ("consent_id", "str", "derived", "council_code:consent_number, unique across New Zealand"),
    ("council", "str", "published", "territorial authority that holds the consent, named as in the national index"),
    ("council_code", "str", "derived", "short code of the council (COUNCILS)"),
    ("consent_number", "str", "published", "the council's own consent number, trimmed and upper-cased"),
    ("consent_type", "str", "derived", "one of CONSENT_TYPES, from the council's type field"),
    ("work_class", "str", "derived", "one of WORK_CLASSES, from the council's description by keyword rules"),
    ("building_use", "str", "derived", "one of BUILDING_USES, from the council's description by keyword rules"),
    ("status", "str", "derived", "one of STATUSES, from the council's status field"),
    ("value_nzd", "int", "published", "estimated value of the work in NZ$ as stated on the application; empty if not given"),
    ("lodged_date", "date", "published", "date the application was lodged"),
    ("decision_date", "date", "published", "date granted, issued or refused"),
    ("ccc_date", "date", "published", "date the code compliance certificate was issued (building consents)"),
    ("parcel_id", "int", "derived", "LINZ primary parcel id of the site (the first, where the consent covers several)"),
    ("parcel_ids", "str", "derived", "every matched parcel id, space-separated"),
    ("match_method", "str", "derived", "one of MATCH_METHODS: how the parcel was found"),
    ("match_note", "str", "derived", "why a consent was not matched, or which method found a different parcel"),
    ("source", "str", "source", "the council list this row was last read from"),
    ("source_licence", "str", "source", "the licence or terms of that list"),
    ("source_date", "date", "source", "date of that list"),
    ("first_seen", "date", "source", "date of the first list that held this consent; alerts use it"),
]
COLUMNS = [c for c, *_ in SCHEMA]
TYPES = {c: t for c, t, *_ in SCHEMA}

CONSENT_TYPES = ["building", "resource_land_use", "resource_subdivision", "resource_other", "other"]
STATUSES = ["lodged", "processing", "granted", "issued", "refused", "withdrawn", "lapsed", "ccc_issued", "unknown"]
WORK_CLASSES = ["new_building", "addition_alteration", "demolition", "relocation", "pool", "solid_fuel_heater",
                "plumbing_drainage", "retaining_wall", "earthworks", "signage", "subdivision", "other"]
BUILDING_USES = ["dwelling", "multi_unit_dwelling", "minor_dwelling", "accessory", "commercial", "industrial",
                 "community", "farm", "unknown"]
MATCH_METHODS = ["coordinates", "address", "address_base_number", "appellation", "none"]
VOCAB = dict(consent_type=CONSENT_TYPES, status=STATUSES, work_class=WORK_CLASSES, building_use=BUILDING_USES,
             match_method=MATCH_METHODS)

# Council headers that may never be read, whatever the mapping says (applicant, owner, agent and their details; notes,
# conditions and correspondence). Matched against the council's header, lower-cased.
FORBIDDEN_HEADER = re.compile(r"applicant|owner|agent|contact|name|phone|mobile|email|e-mail|postal|mailing|"
                              r"builder|designer|architect|lbp|comment|note|correspond|condition|officer")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?:\+?64|\b0)[\s-]?\d{1,2}[\s-]?\d{3}[\s-]?\d{3,4}\b")

# Council lists: the mapping from schema fields to the council's own headers, and its type and status words. Real
# councils are added when their lists arrive (none is mapped from guesswork). "fixture" is the made-up test council.
COUNCILS = {
    "fixture": dict(
        council="Testville District", source="Testville consents issued (made-up fixture)",
        licence="made-up test data",
        fields=dict(consent_number="Consent No", consent_type="Type", status="Status", description="Description",
                    value_nzd="Value", lodged_date="Lodged", decision_date="Issued", ccc_date="CCC",
                    address="Site Address", appellation="Legal Description", x="Easting", y="Northing"),
        crs="nztm",
        types={"BC": "building", "BUILDING": "building", "RC LU": "resource_land_use", "LUC": "resource_land_use",
               "RC SUB": "resource_subdivision", "SUB": "resource_subdivision"},
        statuses={"ISSUED": "issued", "GRANTED": "granted", "LODGED": "lodged", "IN PROGRESS": "processing",
                  "REFUSED": "refused", "WITHDRAWN": "withdrawn", "LAPSED": "lapsed", "CCC ISSUED": "ccc_issued"}),
}

# ---------------------------------------------------------------- reading a council list


def _blank(v):
    return v is None or (isinstance(v, float) and math.isnan(v)) or str(v).strip().lower() in ("", "nan", "nat", "null")


def iso_date(v):
    """A council date (ISO, d/m/yyyy, d-m-yyyy, d/m/yy, d Mon yyyy) as ISO, or None. Day first, as NZ writes them."""
    if _blank(v): return None
    s = str(v).strip().split("T")[0]
    s = re.sub(r" 00:00(:00)?$", "", s)
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d %b %Y", "%d %B %Y", "%d-%b-%Y"):
        try: return datetime.strptime(s, f).date().isoformat()
        except ValueError: pass
    return None


def money(v):
    """'$350,000', '350000.00', 350000 -> 350000; empty, zero, negative or unreadable -> None."""
    s = re.sub(r"[$,\s]|NZD", "", str(v if v is not None else ""), flags=re.I)
    try: x = float(s)
    except ValueError: return None
    return int(round(x)) if x > 0 and math.isfinite(x) else None


# keyword rules, first match wins; matched against the upper-cased description
WORK_RULES = [
    ("demolition", r"DEMOLI|REMOVE (?:EXISTING )?(?:DWELLING|BUILDING|HOUSE)"),
    ("relocation", r"RELOCAT|RE-SITE|RESITE"),
    ("subdivision", r"SUBDIVI|BOUNDARY ADJUST|UNIT TITLE|CROSS LEASE"),
    ("pool", r"\bPOOL|\bSPA\b"),
    ("solid_fuel_heater", r"FIRE ?PLACE|WOOD ?BURNER|LOG ?BURNER|SOLID FUEL|PELLET (?:FIRE|HEATER)"),
    ("retaining_wall", r"RETAINING"),
    ("earthworks", r"EARTHWORK|EXCAVAT|\bFILL\b"),
    ("signage", r"\bSIGN(?:AGE|S)?\b"),
    ("plumbing_drainage", r"PLUMBING|DRAIN|SEPTIC|WASTEWATER|ON-?SITE (?:WASTE|EFFLUENT)|EFFLUENT"),
    ("addition_alteration", r"ALTERATION|ADDITION|EXTENSION|EXTEND|RENOVAT|REFIT|FIT-?OUT|RECLAD|RE-?ROOF|"
                            r"INTERNAL|STRENGTHEN|DECK\b|CONVERT|CONVERSION"),
    ("new_building", r"\bNEW\b|\bERECT|CONSTRUCT|\bBUILD\b|DWELLING|HOUSE|GARAGE|SHED|CARPORT|MINOR UNIT|"
                     r"TOWNHOUSE|APARTMENT|WAREHOUSE|BARN"),
]
USE_RULES = [
    ("minor_dwelling", r"MINOR (?:DWELLING|UNIT)|SLEEPOUT|GRANNY FLAT|SECONDARY DWELLING"),
    ("multi_unit_dwelling", r"TOWNHOUSE|APARTMENT|\bUNITS\b|\b\d+ ?(?:X ?)?DWELLINGS|DUPLEX|TERRACE HOUSE|MULTI-?UNIT"),
    ("dwelling", r"DWELLING|HOUSE|RESIDEN|\bHOME\b"),
    ("accessory", r"GARAGE|CARPORT|SHED|POOL|\bSPA\b|DECK\b|FENCE|RETAINING|FIRE ?PLACE|BURNER"),
    ("industrial", r"WAREHOUSE|FACTORY|INDUSTRIAL|WORKSHOP|STORAGE BUILDING"),
    ("commercial", r"OFFICE|RETAIL|\bSHOP\b|COMMERCIAL|RESTAURANT|CAFE|HOTEL|MOTEL"),
    ("community", r"SCHOOL|CHURCH|\bHALL\b|HOSPITAL|CLINIC|MARAE|LIBRARY|KINDERGARTEN|PRESCHOOL"),
    ("farm", r"\bFARM|DAIRY SHED|HAY BARN|\bBARN\b|IMPLEMENT SHED|WOOL ?SHED"),
]


def classify(description, rules, default):
    d = "" if _blank(description) else str(description).upper()
    for name, pat in rules:
        if re.search(pat, d): return name
    return default


def _lookup(word, table):
    """The council's word through its table: exact, else the longest key it starts with, else None."""
    w = "" if _blank(word) else re.sub(r"\s+", " ", str(word).strip().upper())
    if not w: return None
    if w in table: return table[w]
    for k in sorted(table, key=len, reverse=True):
        if w.startswith(k + " ") or w.startswith(k + "/"): return table[k]
    return None


def check_mapping(cfg, key="?"):
    bad = [h for h in cfg["fields"].values() if FORBIDDEN_HEADER.search(h.lower())]
    if bad: raise ValueError(f"{key}: mapping reads personal or free-text columns {bad}")


def normalise(rows, council_key, source_date, councils=None):
    """A council list (an iterable of dicts keyed by its own headers) -> (consent rows in SCHEMA, location rows,
    problems). Locations (address, appellation, x, y) are kept apart, for matching only, and never published with the
    consent. Rows without a consent number are dropped and counted; a consent listed twice keeps its last row."""
    cfg = (councils or COUNCILS)[council_key]
    check_mapping(cfg, council_key)
    f = cfg["fields"]
    sd = iso_date(source_date)
    if sd is None: raise ValueError(f"source date {source_date!r} is not a date")
    out, loc = {}, {}
    problems = dict(rows=0, no_number=0, unknown_type=0, unknown_status=0, bad_date=0, duplicate_rows=0)
    for raw in rows:
        problems["rows"] += 1
        get = lambda k: raw.get(f[k]) if k in f else None
        num = "" if _blank(get("consent_number")) else re.sub(r"\s+", " ", str(get("consent_number"))).strip().upper()
        if not num: problems["no_number"] += 1; continue
        ctype = _lookup(get("consent_type"), cfg["types"])
        if ctype is None: problems["unknown_type"] += 1; ctype = "other"
        st = _lookup(get("status"), cfg["statuses"])
        if st is None: problems["unknown_status"] += 1; st = "unknown"
        dates = {}
        for k in ("lodged_date", "decision_date", "ccc_date"):
            dates[k] = iso_date(get(k))
            if dates[k] is None and not _blank(get(k)): problems["bad_date"] += 1
        desc = get("description")
        work = "subdivision" if ctype == "resource_subdivision" else classify(desc, WORK_RULES, "other")
        cid = f"{council_key}:{num}"
        if cid in out: problems["duplicate_rows"] += 1
        out[cid] = row(consent_id=cid, council=cfg["council"], council_code=council_key, consent_number=num,
                       consent_type=ctype, work_class=work, building_use=classify(desc, USE_RULES, "unknown"),
                       status=st, value_nzd=money(get("value_nzd")), **dates, match_method="none",
                       source=cfg["source"], source_licence=cfg["licence"], source_date=sd, first_seen=sd)
        loc[cid] = dict(consent_id=cid, council=cfg["council"], address=clean_location(get("address")),
                        appellation=clean_location(get("appellation")),
                        **nztm(get("x"), get("y"), cfg.get("crs", "nztm")))
    return list(out.values()), list(loc.values()), problems


def row(**kw):
    """A consent row with exactly the SCHEMA columns."""
    extra = set(kw) - set(COLUMNS)
    if extra: raise KeyError(f"not in the consents schema: {sorted(extra)}")
    return {c: kw.get(c) for c in COLUMNS}


def clean_location(v):
    s = "" if _blank(v) else re.sub(r"\s+", " ", str(v)).strip()
    return None if not s or EMAIL.search(s) or PHONE.search(s) else s


def nztm(x, y, crs):
    """The council's coordinates in NZTM2000, or empty when missing or outside New Zealand's NZTM extent."""
    try: x, y = float(x), float(y)
    except (TypeError, ValueError): return dict(x=None, y=None)
    if not (math.isfinite(x) and math.isfinite(y)): return dict(x=None, y=None)
    if crs == "wgs84":
        from pyproj import Transformer
        x, y = Transformer.from_crs(4326, 2193, always_xy=True).transform(x, y)
    if not (1_000_000 <= x <= 2_200_000 and 4_700_000 <= y <= 6_300_000): return dict(x=None, y=None)
    return dict(x=round(x, 1), y=round(y, 1))


def assert_no_personal(rows, allowed=()):
    """Fail unless the rows hold only schema columns (and `allowed` area columns), no text that looks like an email
    address or phone number, and only listed values in the coded columns."""
    for i, r in enumerate(rows):
        extra = set(r) - set(COLUMNS) - set(allowed)
        if extra: raise AssertionError(f"columns outside the consents schema: {sorted(extra)}")
        for c, v in r.items():
            if c == "parcel_ids" and isinstance(v, str) and re.fullmatch(r"[\d ]*", v): continue   # ids, not phones
            if isinstance(v, str) and (EMAIL.search(v) or PHONE.search(v)):
                raise AssertionError(f"{c} holds contact details in row {i}")
            if c in VOCAB and v is not None and v not in VOCAB[c]:
                raise AssertionError(f"{c} value {v!r} is not one of its list")
    return True

# ---------------------------------------------------------------- addresses and legal descriptions

ABBREV = {"ST": "STREET", "RD": "ROAD", "AVE": "AVENUE", "AV": "AVENUE", "DR": "DRIVE", "PL": "PLACE",
          "TCE": "TERRACE", "CRES": "CRESCENT", "CR": "CRESCENT", "HWY": "HIGHWAY", "LN": "LANE", "GR": "GROVE",
          "PDE": "PARADE", "CT": "COURT", "CL": "CLOSE", "SQ": "SQUARE", "WY": "WAY", "ESP": "ESPLANADE",
          "BLVD": "BOULEVARD"}
LEAD = {"ST": "SAINT", "MT": "MOUNT"}
UNIT_WORDS = r"(?:FLAT|UNIT|APARTMENT|APT|SHOP|SUITE)"
ADDR = re.compile(r"^(?:" + UNIT_WORDS + r"\s*(?P<u1>[0-9A-Z]+)\s*,?\s*)?(?:(?P<u2>[0-9A-Z]+)\s*/\s*)?"
                  r"(?P<num>\d+)\s*(?P<sfx>[A-Z])?\s+(?P<street>[^,]+?)\s*(?:,(?P<rest>.*))?$")


def parse_address(s):
    """'2/14a Example St, Testville 5010' -> dict(unit='2', number='14A', street='EXAMPLE STREET', rest={'TESTVILLE'}),
    or None when it does not start with a street number. A range ('12-14 Example St') takes its first number."""
    if _blank(s): return None
    s = re.sub(r"\s+", " ", str(s).upper().replace(".", "")).strip()
    s = re.sub(r"(^|/)(\d+[A-Z]?)\s*-\s*\d+[A-Z]?\b", r"\1\2", s)
    m = ADDR.match(s)
    if not m: return None
    words = m.group("street").split()
    if len(words) > 1: words[-1] = ABBREV.get(words[-1], words[-1]); words[0] = LEAD.get(words[0], words[0])
    rest = {re.sub(r"\s+\d{4}$", "", p.strip()) for p in (m.group("rest") or "").split(",") if p.strip()}
    return dict(unit=m.group("u1") or m.group("u2"), number=m.group("num") + (m.group("sfx") or ""),
                street=" ".join(words), rest=rest)


def address_key(a, with_unit=True):
    return ((a["unit"] or "") if with_unit else "", a["number"], a["street"])


APP_WORDS = {"PT": "PART", "SEC": "SECTION", "SECT": "SECTION", "SECS": "SECTION", "SECTIONS": "SECTION",
             "LOTS": "LOT", "BLK": "BLOCK"}
PLAN = r"(?:DP|LT|SO|DPS|SP|UP|ML)"


def appellations(s):
    """A legal description as normalised LINZ-style appellations:
    'Lot 1-3 DP 12345' -> ['LOT 1 DP 12345', 'LOT 2 DP 12345', 'LOT 3 DP 12345'];
    'Lots 1 & 2 DP 500, Pt Lot 4 DP 600' -> ['LOT 1 DP 500', 'LOT 2 DP 500', 'PART LOT 4 DP 600'].
    Other forms are passed through upper-cased with single spaces; ranges over 50 lots are not expanded."""
    if _blank(s): return []
    s = re.sub(r"\s+", " ", str(s).upper().replace(".", " ")).strip()
    s = re.sub(r"\bD ?P\b", "DP", s)
    out = []
    for part in re.split(r"\s*[,;]\s*(?=(?:PT|PART|LOTS?|SECS?|SECTIONS?|SECT)\b)", s):
        p = " ".join(APP_WORDS.get(w, w) for w in part.split())
        m = re.match(r"^(PART )?(LOT|SECTION) ([0-9A-Z ,&-]+?) (" + PLAN + r") ?(\d+)$", p)
        if not m: out.append(p); continue
        nums = []
        for tok in re.split(r"\s*(?:,|&|\bAND\b)\s*", m.group(3)):
            tok = tok.strip(); r = re.match(r"^(\d+) ?- ?(\d+)$", tok)
            if r and 0 < int(r.group(2)) - int(r.group(1)) <= 50:
                nums += [str(i) for i in range(int(r.group(1)), int(r.group(2)) + 1)]
            elif tok: nums.append(re.sub(r"\s+", "", tok))
        out += [f"{m.group(1) or ''}{m.group(2)} {n} {m.group(4)} {m.group(5)}" for n in nums]
    return out


def norm_appellation(s):
    a = appellations(s)
    return a[0] if len(a) == 1 else (None if _blank(s) else re.sub(r"\s+", " ", str(s).upper()).strip())

# ---------------------------------------------------------------- finding parcels


def _rings(g):
    """Polygon rings [[(x, y), ...], ...] of a shapely (multi)polygon, or of rings / list of polygons given as is."""
    if hasattr(g, "geom_type"):
        polys = list(g.geoms) if g.geom_type == "MultiPolygon" else [g]
        return [list(p.exterior.coords) for p in polys] + [list(r.coords) for p in polys for r in p.interiors]
    if g and isinstance(g[0][0], (int, float)): return [g]          # one ring
    if g and isinstance(g[0][0][0], (int, float)): return g         # rings of one polygon
    return [r for poly in g for r in poly]                          # polygons


def _inside(x, y, rings):
    """Even-odd rule over every ring (so holes and several parts work)."""
    c = False
    for ring in rings:
        n = len(ring)
        for i in range(n):
            (x1, y1), (x2, y2) = ring[i][:2], ring[i - 1][:2]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1: c = not c
    return c


class PointIndex:
    """Which parcel holds a point: shapely's STRtree when installed (national scale), else a plain grid of parcel
    bounding boxes with an exact ring test (tests and small districts)."""
    CELL = 250.0

    def __init__(self, geoms, use_shapely=None):
        if use_shapely is None:
            try: import shapely; use_shapely = all(hasattr(g, "geom_type") for g in geoms)
            except ImportError: use_shapely = False
        self.shapely = use_shapely
        if use_shapely:
            import shapely
            self.tree = shapely.STRtree(list(geoms)); self._sh = shapely
            return
        self.rings = [_rings(g) for g in geoms]
        self.grid = defaultdict(list)
        for i, rs in enumerate(self.rings):
            xs = [p[0] for r in rs for p in r]; ys = [p[1] for r in rs for p in r]
            for cx in range(int(min(xs) // self.CELL), int(max(xs) // self.CELL) + 1):
                for cy in range(int(min(ys) // self.CELL), int(max(ys) // self.CELL) + 1):
                    self.grid[(cx, cy)].append(i)

    def holding(self, x, y):
        """Indices of the parcels whose interior or edge holds (x, y), lowest first."""
        if self.shapely:
            return sorted(int(i) for i in self.tree.query(self._sh.points(x, y), predicate="intersects"))
        return [i for i in self.grid.get((int(x // self.CELL), int(y // self.CELL)), []) if _inside(x, y, self.rings[i])]


class ParcelFinder:
    """The national index's parcels of some districts, with LINZ's address points placed in them and their
    appellations. parcels: [(parcel_id, appellation, district, geometry)], geometry a shapely polygon or rings.
    addresses: [dict(full_address, territorial_authority, x, y, suburb_locality, town_city)]."""

    def __init__(self, parcels, addresses, use_shapely=None):
        self.ids = [int(p[0]) for p in parcels]
        self.district = [p[2] for p in parcels]
        self.points = PointIndex([p[3] for p in parcels], use_shapely)
        self.by_app = defaultdict(list)
        for pid, app, d, _ in parcels:
            k = norm_appellation(app)
            if k: self.by_app[(d, k)].append(int(pid))
        self.by_addr = defaultdict(list)   # (district, unit, number, street) -> [(parcel_id, {suburb, town})]
        self.by_number = defaultdict(list)  # (district, number, street) -> the same, any unit
        for a in addresses:
            pa = parse_address(a.get("full_address"))
            if pa is None or _blank(a.get("x")): continue
            ta = a.get("territorial_authority")
            held = [j for j in self.points.holding(float(a["x"]), float(a["y"])) if self.district[j] == ta]
            if not held: continue
            names = {str(a[c]).upper() for c in ("suburb_locality", "town_city") if not _blank(a.get(c))}
            v = (self.ids[held[0]], names)   # a point on a shared edge: the lowest index
            self.by_addr[(ta,) + address_key(pa)].append(v)
            self.by_number[(ta,) + address_key(pa, False)[1:]].append(v)

    def at_point(self, x, y, district):
        if _blank(x) or _blank(y): return []
        return [self.ids[j] for j in self.points.holding(float(x), float(y)) if self.district[j] == district]

    def at_address(self, s, district):
        """(parcel ids, method, note). Within the district only; the council's suburb or town picks between parcels of
        one street address; a unit not in LINZ's addresses falls back to the building's number when all of that
        number's addresses are on one parcel."""
        a = parse_address(s)
        if a is None: return [], None, ("address has no street number" if not _blank(s) else None)
        exact = self.by_addr.get((district,) + address_key(a), [])
        base = self.by_addr.get((district,) + address_key(a, False), []) or \
            self.by_number.get((district, a["number"], a["street"]), [])
        for cands, method in ((exact, "address"), (base, "address_base_number")):
            if not cands: continue
            pids = {p for p, _ in cands}
            if len(pids) > 1 and a["rest"]: pids = {p for p, names in cands if names & a["rest"]} or pids
            if len(pids) == 1: return [pids.pop()], method, None
            return [], None, f"address names {len(pids)} parcels in the district"
        return [], None, "address not in LINZ's addresses for the district"

    def at_appellation(self, s, district):
        apps = appellations(s)
        found = list(dict.fromkeys(p for k in apps for p in self.by_app.get((district, k), [])))
        return found, (None if found or not apps else "legal description not in the index for the district")


def match(consents, locations, finder):
    """Fill parcel_id, parcel_ids, match_method and match_note on copies of the rows. Order: the council's own
    coordinates, then the address, then the legal description, each only within the consent's council's district.
    Where a later method finds parcels that do not overlap the chosen ones, the note says so (the first stands)."""
    loc = {l["consent_id"]: l for l in locations}
    out = []
    for c in consents:
        r = dict(c, parcel_id=None, parcel_ids=None, match_method="none", match_note=None)
        l = loc.get(c["consent_id"])
        if l is None: r["match_note"] = "no location"; out.append(r); continue
        d = c["council"]
        p_pt = finder.at_point(l.get("x"), l.get("y"), d)
        p_ad, m_ad, n_ad = finder.at_address(l.get("address"), d)
        p_ap, n_ap = finder.at_appellation(l.get("appellation"), d)
        found = [(g, m) for g, m in ((p_pt, "coordinates"), (p_ad, m_ad), (p_ap, "appellation")) if g]
        if not found:
            notes = [n for n in (n_ad, n_ap) if n]
            if not _blank(l.get("x")) and not _blank(l.get("y")): notes.insert(0, "coordinates in no parcel of the district")
            r["match_note"] = "; ".join(notes) or "no location"
        else:
            got, m = found[0]
            r.update(parcel_id=got[0], parcel_ids=" ".join(map(str, got)), match_method=m)
            others = [mm for g, mm in found[1:] if not set(g) & set(got)]
            if others: r["match_note"] = f"{', '.join(others)} found another parcel"
        out.append(r)
    return out

# ---------------------------------------------------------------- the store across lists


def merge(store, new):
    """Upsert a newly read (and matched) list into the store, keyed by consent_id. A consent already held keeps its
    first_seen; its other fields come from the newer list, except that an empty field never erases a known one, and
    a list dated before the stored row changes nothing."""
    by = {r["consent_id"]: dict(r) for r in (store or [])}
    for n in new:
        old = by.get(n["consent_id"])
        if old is None: by[n["consent_id"]] = row(**n); continue
        if (n.get("source_date") or "") < (old.get("source_date") or ""): continue
        upd = {c: (n.get(c) if not _blank(n.get(c)) else old.get(c)) for c in COLUMNS}
        if n.get("match_method") == "none" and old.get("match_method") not in (None, "none"):   # keep a known parcel
            for c in ("parcel_id", "parcel_ids", "match_method", "match_note"): upd[c] = old.get(c)
        upd["first_seen"] = old.get("first_seen") or n.get("first_seen")
        by[n["consent_id"]] = upd
    return sorted(by.values(), key=lambda r: r["consent_id"])

# ---------------------------------------------------------------- roll-ups and alerts

AREA_FIELDS = ["sa2_2023", "sa2_name", "ta_name", "region_name"]
LEVELS = [("sa2", "sa2_2023", "sa2_name"), ("district", "ta_name", "ta_name"), ("region", "region_name", "region_name")]
COUNTED = ("granted", "issued", "ccc_issued")


def week_of(iso):
    """Monday of the ISO week holding a date, as ISO."""
    d = date.fromisoformat(iso)
    return (d - timedelta(days=d.weekday())).isoformat()


def with_areas(store, parcel_areas):
    """Store rows with the SA2, district and region of their parcel (areas.py's parcel_areas rows). An unmatched
    consent takes its council as its district and no SA2 or region."""
    pa = {int(a["parcel_id"]): a for a in parcel_areas}
    out = []
    for r in store:
        a = pa.get(int(r["parcel_id"])) if not _blank(r.get("parcel_id")) else None
        out.append(dict(r, **{k: (a.get(k) if a else None) for k in AREA_FIELDS}))
        if not out[-1]["ta_name"]: out[-1]["ta_name"] = r["council"]
    return out


def rollup(store, parcel_areas, date_field="decision_date"):
    """Per area (SA2, district, region), week of date_field, consent_type and work_class: the number of consents, the
    sum of stated values and the number with a value. Only granted, issued and CCC-issued consents count."""
    acc = {}
    for r in with_areas(store, parcel_areas):
        if r["status"] not in COUNTED or _blank(r.get(date_field)): continue
        wk = week_of(r[date_field])
        for level, code, name in LEVELS:
            if _blank(r.get(code)): continue
            k = (level, str(r[code]), wk, r["consent_type"], r["work_class"])
            a = acc.setdefault(k, dict(level=level, code=str(r[code]), area_name=r.get(name), week=wk,
                                       consent_type=r["consent_type"], work_class=r["work_class"],
                                       consents=0, value_nzd=0, with_value=0))
            a["consents"] += 1
            if not _blank(r.get("value_nzd")): a["value_nzd"] += int(r["value_nzd"]); a["with_value"] += 1
    for a in acc.values():
        if not a["with_value"]: a["value_nzd"] = None
    return [acc[k] for k in sorted(acc)]


ALERT_COLUMNS = ["consent_id", "council", "consent_number", "consent_type", "work_class", "building_use", "status",
                 "value_nzd", "lodged_date", "decision_date", "sa2_name", "ta_name", "parcel_id", "match_method",
                 "first_seen", "source", "source_date", "source_licence"]
NOTICE = ("Information only, from council consent lists as published; not advice. Check the council's own record "
          "before relying on any row. Parcel and area matches are derived and may be wrong (match_method says how).")


def alert(store, parcel_areas, sub, today):
    """A subscriber's weekly export: consents first seen in the 7 days before `today` (ISO) in their areas.
    sub: dict(sa2=[codes], districts=[names], consent_types=[...], work_classes=[...], building_uses=[...],
    min_value_nzd=N, parcel_level=bool). Without parcel_level the rows name the area only (the default until the
    owner decides; see the design note)."""
    end = date.fromisoformat(today); start = (end - timedelta(days=7)).isoformat()
    sa2 = {str(c) for c in sub.get("sa2") or []}; tas = set(sub.get("districts") or [])
    cols = [c for c in ALERT_COLUMNS if sub.get("parcel_level") or c not in ("parcel_id", "match_method")]
    out = []
    for r in with_areas(store, parcel_areas):
        if not (start <= (r.get("first_seen") or "") < end.isoformat()): continue
        if not (str(r.get("sa2_2023")) in sa2 or r["ta_name"] in tas): continue
        if any(sub.get(k) and r[c] not in sub[k] for k, c in (("consent_types", "consent_type"),
               ("work_classes", "work_class"), ("building_uses", "building_use"))): continue
        if sub.get("min_value_nzd") and (r.get("value_nzd") or 0) < sub["min_value_nzd"]: continue
        out.append({c: r.get(c) for c in cols})
    assert_no_personal(out, allowed=AREA_FIELDS)
    return sorted(out, key=lambda r: (r["first_seen"], r["council"], r["consent_number"]))

# ---------------------------------------------------------------- files


def read_csv(path):
    """Rows of a CSV written by write_csv (or a council list), typed by SCHEMA where the column is a schema column."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = [r for r in csv.DictReader(l for l in fh if not l.startswith("# "))]
    for r in rows:
        for c, v in r.items():
            if c in TYPES or c in ("x", "y"):
                r[c] = None if _blank(v) else (int(float(v)) if TYPES.get(c) == "int" else float(v) if c in ("x", "y") else v)
    return rows


def write_csv(rows, path, columns, notice=None):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        if notice: fh.write("# " + notice + "\n")
        w = csv.DictWriter(fh, columns, extrasaction="raise")
        w.writeheader()
        for r in rows: w.writerow({c: ("" if r.get(c) is None else r.get(c)) for c in columns})


def load_finder(index_path, addresses_path, districts):
    """A ParcelFinder over the national index's parcels in `districts` (pandas, pyarrow and shapely needed)."""
    import pandas as pd, shapely
    idx = pd.read_parquet(index_path, columns=["parcel_id", "appellation", "district", "geometry_wkb"])
    idx = idx[idx.district.isin(districts)]
    ad = pd.read_parquet(addresses_path)
    ad = ad[ad.territorial_authority.isin(districts)].astype(object).where(ad.notna(), None)
    parcels = list(zip(idx.parcel_id, idx.appellation, idx.district, shapely.from_wkb(idx.geometry_wkb.tolist())))
    return ParcelFinder(parcels, ad.to_dict("records"), use_shapely=True)


LOC_COLUMNS = ["consent_id", "council", "address", "appellation", "x", "y"]


def main(argv):
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "normalise":
        rows, loc, problems = normalise(read_csv(argv[2]), argv[3], argv[4])
        assert_no_personal(rows)
        write_csv(rows, argv[5], COLUMNS); write_csv(loc, argv[5][:-4] + ".locations.csv", LOC_COLUMNS)
        print(len(rows), "consents", json.dumps(problems))
    elif cmd == "match":
        rows, loc = read_csv(argv[2]), read_csv(argv[2][:-4] + ".locations.csv")
        out = match(rows, loc, load_finder(argv[3], argv[4], sorted({r["council"] for r in rows})))
        assert_no_personal(out); write_csv(out, argv[5], COLUMNS)
        print({m: sum(r["match_method"] == m for r in out) for m in MATCH_METHODS})
    elif cmd == "merge":
        store = read_csv(argv[2]) if os.path.exists(argv[2]) else []
        out = merge(store, read_csv(argv[3])); assert_no_personal(out); write_csv(out, argv[4], COLUMNS)
        print(len(out), "consents in the store")
    elif cmd == "rollup":
        out = rollup(read_csv(argv[2]), read_csv(argv[3]))
        write_csv(out, argv[4], ["level", "code", "area_name", "week", "consent_type", "work_class", "consents",
                                 "value_nzd", "with_value"])
    elif cmd == "alert":
        sub = json.load(open(argv[4]))
        out = alert(read_csv(argv[2]), read_csv(argv[3]), sub, sub.get("today") or date.today().isoformat())
        write_csv(out, argv[5], [c for c in ALERT_COLUMNS if sub.get("parcel_level") or c not in ("parcel_id", "match_method")], NOTICE)
        print(len(out), "consents for the subscriber")
    else:
        print(__doc__); return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
