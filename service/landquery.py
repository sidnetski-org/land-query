"""Read-only queries over the compiled Kāpiti Coast results, with provenance on every value (T-36).

The results directory holds what `kapiti.yml` publishes on the `kapiti-results` branch: `units.parquet`,
`provenance.json`, `inverse_queries.json` and `RUN.txt`. Every response carries, for each column returned, its kind
(published, derived or modelled), meaning, sources, fit-for-parcel flag and licence status, and for each source its
dataset, URL, licence and the sha256 and fetch time of the data each row's block was compiled from.

Audience (D-12): "public" serves only columns whose every source has a licence stated on the dataset; the others are
withheld, and cannot be filtered on, until the councils confirm their portal-wide statements in writing (T-35).
"internal" serves everything, for the owner.
"""
import difflib, json, math, os, re, threading, unicodedata
import duckdb
import catalogue as cat
from area_text import area_summary, SCOPES, SCOPE_COLS

# the terms of use (T-138): information only, never advice; no warranty; liability nil (nothing is sold). The page is
# site/terms.html, published with the map; `about` and GET / (server_text.HOME, the free Worker's HOME) link it
TERMS_URL = "https://landquery.sidnetski.com/terms.html"
MAX_ROWS = 500
MAX_ROWS_ALL_COLUMNS = 100   # without a `columns` list, fewer rows: a full row is about 2.4 KB of JSON (T-52)
MAX_CONDITIONS = 20
MAX_IN_VALUES = 1000         # across all `in` conditions
# shown with a parcel, never a search condition: filtering on it would list addresses by how deprived their
# neighbourhood is (T-132 review finding 6, 4 Dec; decided by Sid as the reversible, safer choice)
NOT_FILTERABLE = {"nzdep_decile", "mb2023"}
# ... and not in a search's rows either: a page of rows in a small box is the same list, filtered by the caller; and a
# meshblock has one decile, so its code is a decile too (free-service review 5 Dec, finding 4). `parcel` shows them.
PARCEL_ONLY = {"nzdep_decile", "mb2023"}   # mb2023 too: joined to NZDep's meshblock table it is the decile (re-review 5 Dec)
# a hazard's note (T-134): long free text, read with the parcel's class, never a search condition; the class is the
# condition (liq_class = 'Possible', tsunami_zone in [...]). Returned in parcel answers and search rows alike.
# T-139: conservation land's note likewise (filter on cons_type, or cons_strip_m = 0 for parcels beside a marginal strip)
# T-139: DOC tracks' note likewise (filter on track_type or track_dist_m)
NOTE_ONLY = {"tsunami_zone_note": "tsunami_zone", "liq_note": "liq_class", "cons_note": "cons_type", "track_note": "track_type"}
# their provenance entries name each source and its credit (councils for the hazards; DOC for conservation land, T-139)
HAZARD_KEYS = ("tsunami", "liquefaction", "conservation", "tracks")
MAX_OFFSET = 100_000
MAX_BBOX_M = 20_000          # a box at most 20 km across (T-59: promised, now enforced)
WIDE_COLUMNS = 20            # asking for more columns than this counts as asking for all of them
QUERY_SECONDS = 10
# T-136 step 2: a search (or an export) scoped to a district or region of the area ladder (T-132, pipeline/areas.py:
# Stats NZ's 2023 meshblock higher geographies; the meshblock holding the parcel's point decides). The columns, (code,
# name) per level, are joined by prepare_national.py from the area files; they are a scope only, never a served column,
# so the rows, `columns`, `about` and the free Worker's files are what they were before (the district already has its
# served column, territorial_authority: the official boundary first, then addresses and localities). SCOPES and
# SCOPE_COLS are in area_text.py, which prepare_national.py reads too.
OPS = {"=": "=", "!=": "<>", "<": "<", "<=": "<=", ">": ">", ">=": ">="}
SAFE_CLASS = re.compile(r"^[\w\s\-.,'():/āēīōūĀĒĪŌŪ]+$")


class QueryError(ValueError):
    pass


def _kind(v):
    """The kind of a condition's value, as a column's kind: text, number or boolean (anything else: other)."""
    if isinstance(v, bool): return "boolean"
    if isinstance(v, (int, float)): return "number"
    if isinstance(v, str): return "text"
    return "other"


class LandQuery:
    def __init__(self, results_dir, audience="public"):
        if audience not in ("public", "internal"): raise ValueError("audience must be 'public' or 'internal'")
        self.audience, self.dir = audience, results_dir
        self._lock = threading.Lock()
        self.db = duckdb.connect(config=dict(memory_limit="1GB", threads=2))  # one request cannot take the host down (T-52)
        self.db.execute("SET enable_progress_bar = false")   # never on stdout, the MCP channel in stdio mode
        path = os.path.join(results_dir, "units.parquet").replace("'", "''")  # a view cannot take a parameter
        self.db.execute(f"CREATE VIEW units AS SELECT * FROM read_parquet('{path}')")
        desc = self.db.execute("DESCRIBE units").fetchall()
        self.scope_columns = [r[0] for r in desc if r[0] in SCOPE_COLS]   # a scope, never served (SCOPES)
        self._ladder = None                                              # {level: {code: name}}, read on first use
        desc = [r for r in desc if r[0] not in SCOPE_COLS]
        self.all_columns = [r[0] for r in desc]
        self.text_columns = [r[0] for r in desc if r[1] == "VARCHAR"]   # `contains` is for these (free-service review, 5 Dec)
        # a condition's value must be of its column's kind: DuckDB would read '5' as 5, the free Worker cannot (re-review)
        self.column_kinds = {r[0]: "text" if r[1] == "VARCHAR" else "boolean" if r[1] == "BOOLEAN" else "number" for r in desc}
        p = os.path.join(results_dir, "provenance.json")
        self.prov = json.load(open(p)) if os.path.exists(p) else {}
        # the national index (prepare_national.py) has its own sources and columns; otherwise the council's (T-102)
        self.national = self.prov.get("dataset") == "national"
        self.council = cat.National if self.national else cat.COUNCIL
        self.sources = cat.National.SOURCES if self.national else cat.SOURCES
        column_meta = cat.National.column_meta if self.national else cat.column_meta
        self.meta = {c: column_meta(c) for c in self.all_columns}
        missing = [c for c, m in self.meta.items() if m is None]
        if missing: raise RuntimeError(f"columns missing from SOURCES.md or the catalogue: {missing}")
        self.columns = [c for c in self.all_columns
                        if audience == "internal" or (self.meta[c]["licence_cleared"] and c not in cat.PUBLIC_EXCLUDE)]
        self.withheld = [c for c in self.all_columns if c not in self.columns]
        # results from another council's run would be described with this council's sources (twelfth review)
        copies = {k for k in self.prov if k.endswith("_parcels") and k not in ("nonprimary_parcels",)}
        if copies and not self.national and cat.COUNCIL.PARCELS_KEY not in copies:
            raise RuntimeError(f"these results come from another council ({', '.join(sorted(copies))}); COUNCIL is {cat.COUNCIL.NAME}")
        r = os.path.join(results_dir, "RUN.txt")
        self.run = open(r).read().strip() if os.path.exists(r) else None
        # T-139: each SA2's jobs and new dwellings consented (prepare_national.py's area_stats.json), for parcels' `area`
        st = os.path.join(results_dir, "area_stats.json")
        self.area_stats = json.load(open(st, encoding="utf-8")) if self.national and os.path.exists(st) else None

    # ---- descriptions ----
    def about(self):
        n = self._run("SELECT count(*) FROM units", [])[0][0]  # under the lock like every query (T-62)
        return dict(
            dataset=f"{self.council.LABEL} parcels, compiled from {self.dataset_sources()}",
            run=self.run, parcels=n, audience=self.audience, columns_served=len(self.columns), columns_withheld=len(self.withheld),
            coordinates="NZTM2000 (EPSG:2193), metres; heights NZVD2016",
            licence_note=self.licence_note(),
            caution="Information only, not advice. Derived and modelled values are estimates from public data; check against "
                    "the sources (and with the council) before relying on them. Provided as is, without warranty of any kind.",
            contact="https://github.com/sidnetski-org/land-query (issues)", terms=TERMS_URL,
            boundary=self.council.ABOUT["boundary"], empty_values=self.council.ABOUT["empty_values"],   # per council (twelfth review)
            provenance_available=bool(self.prov), **({"credits": self.credits()} if self.credits() else {}))

    def credits(self):
        """Each council source of the hazard columns (T-134) with its licence and the credit it asks for, from the
        provenance prepare_national.py wrote; [] when prepared without them."""
        out = []
        for k in HAZARD_KEYS if self.national else ():
            for name, e in sorted(((self.prov.get(k) or {}).get("sources") or {}).items()):
                out.append(dict(source=k, council=name, licence=e.get("licence"), credit=e.get("credit"), fetched=e.get("fetched"),
                                **({"as_of": e["as_of"]} if e.get("as_of") else {})))
        return out

    NATIONAL_NAMES = [("parcels", "LINZ parcels"), ("titles", "titles (counted, never listed)"), ("buildings", "building outlines"),
                      ("addresses", "addresses"), ("roads", "road parcels"), ("nonprimary", "easements and covenants"),
                      ("coast", "coastline"), ("land", "land outline"), ("lakes_rivers", "lakes and rivers"),
                      ("localities", "localities"), ("elevation", "LiDAR and the 8 m elevation model"),
                      ("districts", "Stats NZ district boundaries"), ("zoning", "council district plan zones (open licence)"), ("hazards", "council flood and coastal hazard areas (open licence)"),
                      ("meshblocks", "Stats NZ 2023 meshblocks and areas (SA2, town)"), ("nzdep", "the NZDep2023 deprivation index (University of Otago)"),
                      ("tsunami", "council tsunami evacuation zones (open licence)"), ("liquefaction", "council liquefaction assessments (open licence)"),
                      ("conservation", "DOC public conservation land (CC BY 4.0)"), ("tracks", "DOC tracks (CC BY 4.0)"),
                      ("business", "Stats NZ business demography (jobs and industry by SA2)"),
                      ("dwellings", "Stats NZ new dwellings consented by SA2")]

    def dataset_sources(self):
        """The sources these results were built from: for the national index, those its provenance records (a build
        without the Stats NZ key has no district boundaries, and must not say it has: service review, 16 Nov)."""
        if not self.national: return self.council.DATASET_SOURCES
        return ", ".join(name for key, name in self.NATIONAL_NAMES if key in self.prov)

    def licence_note(self):
        if not self.national: return self.council.ABOUT["licence_note"]
        who = ["Land Information New Zealand"] + (["Stats NZ"] if "districts" in self.prov or "meshblocks" in self.prov else []) + \
              (["the University of Otago (NZDep2023)"] if "nzdep" in self.prov else []) + \
              (["the councils named in each tile's zoning and hazard provenance"] if ("zoning" in self.prov or "hazards" in self.prov) else []) + \
              (["Geographx (8 m elevation model)"] if "elevation" in self.prov else [])
        # the hazard sources' own licences and credits (T-134): Wairarapa's zones are CC BY 3.0 NZ, so named one by one
        own = [f"{c['council']} ({c['licence']})" if c["source"] == "tsunami" else c["credit"] for c in self.credits()]
        return "CC BY 4.0: attribute " + ", ".join(who) + "." + (
            f" {self.credit_heading()}: " + "; ".join(own) + " (see `credits`)." if own else "")

    def credit_heading(self):
        """Which of the joined files the credits cover (T-134 hazards; T-139 conservation land)."""
        names = dict(tsunami="Tsunami zones", liquefaction="liquefaction", conservation="conservation land", tracks="DOC tracks")
        have = [names[k] for k in HAZARD_KEYS if (self.prov.get(k) or {}).get("sources")]
        s = ", ".join(have[:-1]) + " and " + have[-1] if len(have) > 1 else (have[0] if have else "")
        return s[:1].upper() + s[1:]

    def describe_columns(self, contains=None):
        if contains is not None and not isinstance(contains, str): raise QueryError("contains is text to look for in column names and meanings")
        out = {}
        for c in self.all_columns:
            if c in self.withheld:  # describing a withheld column can reveal its contents (T-52)
                if contains and contains.lower() not in c.lower(): continue
                out[c] = dict(served=False, withheld=self._why(c))
                continue
            if contains and contains.lower() not in c.lower() and contains.lower() not in self.meta[c]["meaning"].lower(): continue
            out[c] = dict(self.meta[c], served=True)
        return out

    # ---- queries ----
    def parcel(self, unit_id=None, appellation=None, columns=None):
        if unit_id is None and not appellation: raise QueryError("give unit_id or appellation")
        if unit_id is not None:   # True and 1.5 are not parcel ids (int() would make both 1)
            if isinstance(unit_id, bool) or (isinstance(unit_id, float) and not unit_id.is_integer()):
                raise QueryError("unit_id is a LINZ parcel id, a whole number")
            try: unit_id = int(unit_id)
            except (TypeError, ValueError, OverflowError): raise QueryError("unit_id is a LINZ parcel id, a whole number") from None
        where = [dict(column="unit_id", op="=", value=int(unit_id))] if unit_id is not None else \
                [dict(column="appellation", op="=", value=str(appellation))]
        out = self.search(where=where, columns=columns, limit=20, _parcel=True)
        # the parcel's area in plain words, with its credit (T-132): from the area columns returned, when there are any
        for r in out["rows"]:
            a = area_summary(r["values"], self.area_stats) if self.national else None
            if a: r["area"] = a
        return out

    def search(self, bbox=None, where=None, columns=None, limit=100, offset=0, _parcel=False, district=None, region=None):
        cols = self._columns(columns, parcel=_parcel)
        sql_where, params, scope = self._where(bbox, where, district, region)
        try: limit, offset = int(limit), int(offset)
        except (TypeError, ValueError, OverflowError): raise QueryError("limit and offset must be whole numbers") from None
        cap = MAX_ROWS if columns and len(cols) <= WIDE_COLUMNS else MAX_ROWS_ALL_COLUMNS
        limit = max(1, min(limit, cap))
        if not 0 <= offset <= MAX_OFFSET: raise QueryError(f"offset must be between 0 and {MAX_OFFSET}")
        fixed = ["unit_id", "appellation", "block_id", "geometry_source"] if "geometry_source" in self.all_columns else ["unit_id", "appellation", "block_id"]
        sel = ", ".join(f'"{c}"' for c in dict.fromkeys(fixed + cols))
        # the count and the rows under one lock and one deadline: a request holds the database at most QUERY_SECONDS
        count, res = self._run_all([(f"SELECT count(*) FROM units{sql_where}", params, False),
                                    (f"SELECT {sel} FROM units{sql_where} ORDER BY unit_id LIMIT {limit} OFFSET {offset}", params, True)])
        total = count[0][0]
        names, data = res
        rows = []
        for r in data:
            d = dict(zip(names, r))
            rows.append(dict(unit_id=d["unit_id"], appellation=d["appellation"], block_id=d["block_id"],
                             geometry_source=d.get("geometry_source"), values={c: self._value(c, d[c]) for c in cols}))
        out = self._envelope(rows, cols, total=total, offset=offset)
        if scope: out["scope"] = dict(scope, source="meshblocks")   # only when asked for: other answers as before
        return out

    def _where(self, bbox=None, where=None, district=None, region=None):
        """(" WHERE ..." or "", parameters, scope) for a box, conditions and a district or region of the area ladder
        (scope: {level, code, name} or None). Shared by search and export, so both refuse the same things."""
        clauses, params = [], []
        if bbox is not None:
            if "bbox_xmin" not in self.all_columns: raise QueryError("these results predate parcel locations (T-36): area queries need the next rebuild")
            if not isinstance(bbox, (list, tuple)) or len(bbox) != 4: raise QueryError("bbox is [xmin, ymin, xmax, ymax] in NZTM2000 metres")
            if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in bbox): raise QueryError("bbox values must be numbers")
            try: x0, y0, x1, y1 = (float(v) for v in bbox)
            except (TypeError, ValueError): raise QueryError("bbox values must be numbers") from None
            if not all(map(math.isfinite, (x0, y0, x1, y1))) or x1 < x0 or y1 < y0: raise QueryError("bbox must be finite, with xmin <= xmax and ymin <= ymax")
            if x1 - x0 > MAX_BBOX_M or y1 - y0 > MAX_BBOX_M: raise QueryError(f"bbox at most {MAX_BBOX_M // 1000} km across")
            clauses.append("bbox_xmax >= ? AND bbox_xmin <= ? AND bbox_ymax >= ? AND bbox_ymin <= ?"); params += [x0, x1, y0, y1]
        where = where or []
        if not isinstance(where, list) or len(where) > MAX_CONDITIONS: raise QueryError(f"where is a list of at most {MAX_CONDITIONS} conditions")
        if sum(len(c.get("value")) for c in where if isinstance(c, dict) and c.get("op") == "in" and isinstance(c.get("value"), list)) > MAX_IN_VALUES:
            raise QueryError(f"at most {MAX_IN_VALUES} values across all 'in' conditions")
        for cond in where:
            c, p = self._condition(cond); clauses.append(c); params += p
        scope = self._scope(district, region)
        if scope:
            clauses.append(f'"{SCOPES[scope["level"]][0]}" = ?'); params.append(scope["code"])
        return (" WHERE " + " AND ".join(clauses)) if clauses else "", params, scope

    def ladder(self):
        """{"district": {code: name}, "region": {code: name}} of the area ladder these results were prepared with
        ({} without it). Read once, under the lock and deadline like every query."""
        if self._ladder is None:
            out = {}
            if len(self.scope_columns) == len(SCOPE_COLS):
                for level, (code, name) in SCOPES.items():
                    rows = self._run(f'SELECT DISTINCT "{code}", "{name}" FROM units WHERE "{code}" IS NOT NULL ORDER BY 1', [])
                    out[level] = {str(c): n or "" for c, n in rows}
            self._ladder = out
        return self._ladder

    def _scope(self, district, region):
        """The ladder's {level, code, name} named by `district` or `region` (a code such as "047" or a name such as
        "Kāpiti Coast District", matched exactly), or None when neither is given. An unknown one is refused with the
        closest names (macrons and case set aside for the suggestions only)."""
        given = [(lv, v) for lv, v in (("district", district), ("region", region)) if v is not None]
        if not given: return None
        if len(given) > 1: raise QueryError("give a district or a region, not both")
        level, v = given[0]
        if not isinstance(v, str) or not v.strip():
            raise QueryError(f"{level} is the area ladder's code (text such as \"047\") or its exact name")
        lad = self.ladder()
        if not lad: raise QueryError("these results were prepared without the area ladder's districts and regions "
                                     "(prepare_national.py INDEX OUT AREAS_DIR, with area files from pipeline/areas.py): "
                                     "search by bbox or conditions, or filter on territorial_authority")
        names, v = lad[level], str(v)
        if v in names: return dict(level=level, code=v, name=names[v])
        hit = [c for c, n in names.items() if n == v]
        if hit: return dict(level=level, code=hit[0], name=v)
        fold = lambda t: unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower().strip()
        # Stats NZ's 2023 names have no macrons ("Kapiti Coast District"): a name that differs only in macrons and case
        # from exactly one name is that one (chief-of-staff review 5 Dec: the real ladder refused "Kāpiti Coast District")
        same = [c for c, n in names.items() if fold(n) == fold(v)]
        if len(same) == 1: return dict(level=level, code=same[0], name=names[same[0]])
        other = next(((lv, c) for lv, ns in lad.items() if lv != level for c, n in ns.items() if v in (c, n)), None)
        if other and not v.isdigit():   # codes repeat across levels ("09" is a region and could be a district's too)
            raise QueryError(f"{v!r} is a {other[0]} of the area ladder, not a {level}: give it as {other[0]}")
        by_fold = {}
        for c, n in sorted(names.items()): by_fold.setdefault(fold(n), (c, n))
        f = fold(v)
        near = [k for k in by_fold if f and f in k] + difflib.get_close_matches(f, list(by_fold), n=5, cutoff=0.6)
        near = list(dict.fromkeys(near))[:5]
        hint = "; close matches: " + ", ".join(f'"{by_fold[k][1]}" ({by_fold[k][0]})' for k in near) if near else \
               f"; the {level} names look like " + ", ".join(f'"{n}" ({c})' for c, n in sorted(names.items())[:3])
        raise QueryError(f"unknown {level} {v!r}: give the area ladder's exact name or code (Stats NZ 2023){hint}")

    def _run(self, sql, params, names=False):
        """Run a query with a time limit; database errors become a plain message (the details stay in the server)."""
        return self._run_all([(sql, params, names)])[0]

    def _run_all(self, statements):
        """Run statements one after another with one deadline for them all. One request at a time holds the database (a
        request's timer must never interrupt another's query, T-59); one that cannot get it within QUERY_SECONDS is
        told the service is busy instead of queueing behind slow requests (service review, 16 Nov)."""
        if not self._lock.acquire(timeout=QUERY_SECONDS):
            raise QueryError("the service is busy with other queries: retry in a few seconds")
        # the interrupt lands only while this request holds the database: a timer already firing when the request
        # ends (cancel cannot stop it) must not interrupt the next request's query (review follow-up, 3 Dec)
        guard, done = threading.Lock(), []
        def stop():
            with guard:
                if not done: self.db.interrupt()
        timer = threading.Timer(QUERY_SECONDS, stop); timer.start()
        try:
            out = []
            for sql, params, names in statements:
                res = self.db.execute(sql, params)
                rows = res.fetchall()
                out.append(([d[0] for d in res.description], rows) if names else rows)
            return out
        except duckdb.Error as e:
            if "INTERRUPT" in type(e).__name__.upper() or "interrupt" in str(e).lower():
                raise QueryError(f"query took longer than {QUERY_SECONDS} s: narrow it") from None
            raise QueryError("the query could not be run: check each condition's column, op and value type") from None
        finally:
            with guard: done.append(True)
            timer.cancel(); self._lock.release()

    def inverse_query(self, qid):
        if not os.path.exists(os.path.join(self.dir, "inverse_queries.json")): raise QueryError("no precomputed queries for these results")
        with open(os.path.join(self.dir, "inverse_queries.json")) as fh: iq = json.load(fh)
        q = next((x for x in iq["queries"] if x["id"] == qid), None)
        if q is None: raise QueryError(f"unknown query {qid!r}; available: {[x['id'] for x in iq['queries']]}")
        used = {k for r in q["rows"] for k in r if k not in ("unit_id", "appellation", "block_id", "sources")}
        # judged by every source the query draws on, not only the columns it returns: a query can filter on a
        # withheld column, or rename one, without returning it (T-52)
        blocked = sorted(k for k in q.get("provenance", {}) if not self.sources.get(k, {}).get("licence_cleared"))
        # and by the columns it returns: a source left out of its provenance must not let a withheld column through
        blocked += sorted(c for c in used if c in cat.PUBLIC_EXCLUDE or c in self.withheld)
        # a withheld column named anywhere in the SQL (a filter or the order) can be read back from the rows (T-70)
        blocked += sorted(c for c in cat.PUBLIC_EXCLUDE if re.search(rf"\b{c}\b", q.get("sql") or ""))
        if self.audience == "public" and (blocked or not q.get("provenance")):
            return dict(id=q["id"], name=q["name"], withheld=True,
                        reason="draws on sources whose licence is not yet confirmed in writing (T-35)" if blocked else "no source list recorded")
        return dict(id=q["id"], name=q["name"], question=q["question"], sql=q["sql"], count=q["count"],
                    columns={c: self.meta[c] for c in sorted(used) if c in self.meta},
                    sources=q["provenance"], rows=q["rows"], run=self.run)

    # ---- helpers ----
    def _why(self, c):
        """Why a column is withheld in public mode."""
        return cat.PUBLIC_EXCLUDE.get(c, "a source's licence is not yet confirmed" if self.national
                                      else "licence not yet confirmed in writing (T-35)")

    def _columns(self, columns, parcel=False):
        if not columns: return [c for c in self.columns if parcel or c not in PARCEL_ONLY]
        if not isinstance(columns, (list, tuple)) or not all(isinstance(c, str) for c in columns): raise QueryError("columns is a list of column names")
        bad = [c for c in columns if c not in self.all_columns]
        if bad: raise QueryError(f"unknown columns: {bad}")
        held = [c for c in columns if c in self.withheld]
        if held: raise QueryError(f"withheld in public mode: {[(c, self._why(c)) for c in held]}")
        only = [c for c in columns if c in PARCEL_ONLY]
        if only and not parcel: raise QueryError(f"shown with one parcel at a time (the parcel tool), never in a search: {only}")
        return list(columns)

    def _condition(self, cond):
        if not isinstance(cond, dict): raise QueryError("each condition is an object: {column, op, value}")
        c, op, v = cond.get("column"), cond.get("op", "="), cond.get("value")
        if not isinstance(op, str): raise QueryError("op is a string such as '=' or 'in'")
        if not isinstance(c, str): raise QueryError("column is a column name (see the columns tool)")
        if isinstance(v, (dict, list)) and op not in ("in", "has_class"): raise QueryError(f"op {op!r} takes a single value")
        if v is None and op not in ("is_null", "not_null"): raise QueryError(f"op {op!r} needs a value; for empty values use is_null or not_null")
        if isinstance(v, float) and not math.isfinite(v): raise QueryError("values must be finite numbers")
        if op in OPS or op == "in":
            k = self.column_kinds.get(c)
            for w in (v if op == "in" and isinstance(v, list) else [v]):
                if w is not None and k is not None and _kind(w) != k: raise QueryError(f"{c} holds {k} values: compare it with {k}, not {_kind(w)}")
        if c not in self.all_columns: raise QueryError(f"unknown column {c!r}")
        if c in self.withheld: raise QueryError(f"{c} is withheld in public mode, so it cannot be filtered on ({self._why(c)})")
        if c in NOT_FILTERABLE: raise QueryError(f"{c} is shown with each parcel but cannot be a search condition: it describes the neighbourhood, and searching by it would list addresses by deprivation")
        if c in NOTE_ONLY: raise QueryError(f"{c} is a note to read with each parcel, not a search condition: filter on {NOTE_ONLY[c]}")
        q = f'"{c}"'
        if op in OPS: return f"{q} {OPS[op]} ?", [v]
        if op == "in":
            if not isinstance(v, list) or not v or len(v) > 1000: raise QueryError("'in' takes a list of 1 to 1000 values")
            return f"{q} IN ({', '.join('?' * len(v))})", list(v)
        if op == "is_null": return f"{q} IS NULL", []
        if op == "not_null": return f"{q} IS NOT NULL", []
        if op == "contains":   # the text itself: % and _ escaped, not dropped (dropping them found nothing that holds one)
            # text columns only: a number's text is DuckDB's (3.0), which the free Worker cannot repeat, and no use
            if c not in self.text_columns: raise QueryError(f"op 'contains' is for text columns; {c} is not text")
            return f"CAST({q} AS VARCHAR) ILIKE ? ESCAPE '\\'", ["%" + re.sub(r"([\\%_])", r"\\\1", str(v)) + "%"]
        if op == "has_class":
            # an overlay column: class name, optionally with a minimum share of the parcel ({"class": ..., "min_pct": ...})
            cls, mn = (v.get("class"), v.get("min_pct", 0)) if isinstance(v, dict) else (v, 0)
            try: mn = float(mn)
            except (TypeError, ValueError): raise QueryError("min_pct must be a number") from None
            if not math.isfinite(mn): raise QueryError("min_pct must be a finite number")
            if not isinstance(cls, str) or not SAFE_CLASS.match(cls) or '"' in cls: raise QueryError("class name has unexpected characters")
            return f"coalesce(json_extract({q}, ?)::DOUBLE, -1) >= ?", ['$."' + cls + '"', max(float(mn), 0.000001)]
        raise QueryError(f"unknown op {op!r}; use one of {sorted(OPS) + ['in', 'is_null', 'not_null', 'contains', 'has_class']}")

    WHOLE = {"ww_pipe_year", "ww_pipe_condition_grade", "ww_pipe_dia_mm", "ws_pipe_dia_mm", "title_count", "easements_n",
             "land_covenants_n", "lidar_cells", "rbl_in_parcel_n"}

    def _value(self, c, v):
        if c in self.WHOLE and isinstance(v, float) and v.is_integer(): return int(v)  # stored as decimals where a column has gaps
        if isinstance(v, str) and v[:1] in "[{":
            try: return json.loads(v)
            except ValueError: return v
        return v

    def _envelope(self, rows, cols, total, offset):
        keys = {k for c in cols for k in self.meta[c]["sources"]}
        if self.council.PARCELS_COPY and any(r.get("geometry_source") == self.council.PARCELS_COPY for r in rows): keys.add(self.council.PARCELS_KEY)  # on the mirror polygon
        keys = sorted(keys)
        blocks = sorted({r["block_id"] for r in rows})
        sources = {}
        for k in keys:
            s = self.sources.get(k, {})
            alias = {"sea_mask": "district_flow"} if not self.national else {"lakes": "lakes_rivers", "rivers": "lakes_rivers"}
            p = self.prov.get(alias.get(k, k), {})
            sources[k] = dict(dataset=s.get("dataset"), url=p.get("url"), licence=s.get("licence"),
                              licence_status=s.get("licence_status"), fit=s.get("fit"),
                              by_block={b: p.get("by_block", {}).get(b) for b in blocks} if p else None)
        return dict(run=self.run, audience=self.audience, total=total, offset=offset, count=len(rows), rows=rows,
                    columns={c: self.meta[c] for c in cols}, sources=sources,
                    withheld=self.withheld if self.audience == "public" else [])
