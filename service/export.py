"""CSV export of a condition search, for professionals screening sites (T-136 step 2).

One file of parcels (the chosen columns, after unit_id, appellation and block_id) and a sidecar text file that goes with
it: the query, the data's build, each column's kind, meaning and sources, each source's dataset, licence and the dates
of the data the rows come from, each credit once, and the fixed notices (information only, not advice; check the
district plan and the title; the hazard, conservation and tracks caveats as the map gives them, for the columns the
file holds). The same query on the same results gives the same bytes: rows ordered by parcel id, no clock, no
randomness.

What an export never holds, in either audience: a column whose source is not licence-cleared or that is never served
publicly (title references, title types), the deprivation decile or the meshblock code (shown with one parcel only,
never in a search's rows), and no condition on them. The district or region scope is the area ladder's (landquery
`_scope`).

Cap: MAX_EXPORT_ROWS rows a file (MAX_EXPORT_ROWS_WIDE with more than WIDE_COLUMNS columns or any note column); a larger result comes in
parts with `offset` (the sidecar says which rows and the next offset), up to landquery's MAX_OFFSET. Anything bigger is
a bulk extract from the national index, made by the owner, not through the service.

Run (from service/):
  python -m export RESULTS OUT.csv --columns zone_class,area_m2 [--district NAME_OR_CODE | --region NAME_OR_CODE]
                   [--where JSON] [--bbox XMIN,YMIN,XMAX,YMAX] [--offset N]
  writes OUT.csv and OUT.csv.txt (the sidecar); prints the counts. Audience: public rules always.
"""
import csv, hashlib, io, json, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalogue as cat
from landquery import QueryError, PARCEL_ONLY, NOT_FILTERABLE, NOTE_ONLY, MAX_OFFSET, WIDE_COLUMNS, TERMS_URL, HAZARD_KEYS
from area_text import NZDEP_CREDIT

# 5,000 rows: a district screen with a couple of conditions is hundreds to a few thousand parcels (Kāpiti Coast holds
# about 25,000 in all); 5,000 rows of 20 columns is about 1 MB of CSV, made in well under QUERY_SECONDS on the national
# index, and small enough to return in one MCP answer. It also keeps one file from being a copy of a whole region.
MAX_EXPORT_ROWS = 5_000
# more than WIDE_COLUMNS columns, or any note column (NOTE_ONLY: 300+ characters each; on the 2.47M stand-in, 5,000 rows
# with the four notes made 6.5 MB of CSV, 1,000 rows make about 1.3 MB)
MAX_EXPORT_ROWS_WIDE = 1_000
MAX_EXPORT_COLUMNS = 60

NOTICE = ("Information only, not advice; check the district plan and the title. Derived and modelled values are "
          "estimates from public data; check them against the sources (and with the council) before relying on them. "
          f"Provided as is, without warranty of any kind. Terms of use: {TERMS_URL}")
EMPTY = "An empty value means not known (not mapped, not measured, or outside the source's coverage), never zero or none."

# the map's caveats, per group of columns (the same words as the pipeline's: test_service.py checks them)
LIQ_CAVEAT = "Council-scale screening, not site-specific; not a substitute for a geotechnical investigation"   # liquefaction.CAVEAT
CONS_CAVEAT = "Indicative boundaries; check with DOC and the title"                                            # conservation.CAVEAT
TRACKS_CAVEAT = "DOC's asset record, not track status: check doc.govt.nz before going"                         # tracks.CAVEAT
CAVEATS = [
    (("zone", "zone_share_pct", "zone_class", "zone_standard", "zone_plan"),
     "Zoning: a zone map, not the plan's rules: check the council's district plan before relying on it. Only councils "
     "publishing zones under an open licence are covered; elsewhere the zone is empty, not 'no zone'."),
    (("flood_area", "flood_area_pct", "coastal_area", "coastal_area_pct"),
     "Flood and coastal hazard areas: where that council has drawn its line, not risk, and not comparable between "
     "councils; empty where the council publishes no such map under an open licence."),
    (("tsunami_zone", "tsunami_zone_pct", "tsunami_zone_note"),
     "Tsunami: evacuation zones show where to go in a warning, not inundation depth or risk. A zone names the parcel when "
     "it covers 10% of it (or 1,000 m2), so Outside can still mean a small part lies in a zone (see the share); empty "
     "where the region publishes no open zones."),
    (("liq_class", "liq_pct", "liq_note"), f"Liquefaction: {LIQ_CAVEAT}. An unassessed parcel is empty, never Unlikely."),
    (("cons_type", "cons_dist_m", "cons_name", "cons_pct", "cons_strip_m", "cons_note"), f"Conservation land: {CONS_CAVEAT}."),
    (("track_type", "track_dist_m", "track_name", "track_note"),
     f"DOC tracks: {TRACKS_CAVEAT}. Distances are straight lines, not walking distances. The data was acquired from DOC "
     "on the date under Sources (tracks) and may now be out of date."),
]

# credits for the national index's own sources; the hazard, conservation and tracks sources carry theirs in the
# provenance (each council or DOC source, for the tiles the rows lie in)
LINZ_CREDIT = "Sourced from the LINZ Data Service and licensed for reuse under the CC BY 4.0 licence (Land Information New Zealand)"
STATS_CREDIT = ("This work is based on Stats NZ's data which are licensed by Stats NZ for reuse under the Creative Commons "
                "Attribution 4.0 International licence (https://creativecommons.org/licenses/by/4.0/). Changed by land-query: "
                "areas placed on parcels by each parcel's point")
CREDITS = {**{k: LINZ_CREDIT for k in ("parcels", "titles", "buildings", "addresses", "roads", "coast", "land", "lakes",
                                       "rivers", "localities", "nonprimary")},
           "elevation": LINZ_CREDIT + "; gaps filled from the 8 m DEM by Geographx (CC BY 4.0)",
           "districts": STATS_CREDIT, "meshblocks": STATS_CREDIT, "nzdep": NZDEP_CREDIT,
}


FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def _cell(v):
    """A value as CSV text: empty for unknown, JSON for lists and objects, repr-exact numbers, true/false."""
    if v is None: return ""
    if isinstance(v, bool): return "true" if v else "false"
    if isinstance(v, float):
        if not math.isfinite(v): return ""
        return str(int(v)) if v.is_integer() and abs(v) < 1e15 else repr(v)
    if isinstance(v, (list, dict)): return json.dumps(v, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    s = str(v)
    # a text cell a spreadsheet would read as a formula (=, +, -, @, tab, CR first) gets a leading apostrophe
    # (OWASP CSV injection; chief-of-staff review 5 Dec): names come from councils and DOC, not from us. Numbers never
    return "'" + s if isinstance(v, str) and s[:1] in FORMULA_START else s


def _dates(x, out):
    """Every fetch or as-of date (YYYY-MM-DD) in a provenance block entry, whatever its shape."""
    if isinstance(x, dict):
        for k, v in x.items():
            if k in ("fetched", "as_of") and isinstance(v, str) and v: out.add(v[:10])
            else: _dates(v, out)
    elif isinstance(x, list):
        for v in x: _dates(v, out)
    return out


def check(lq, columns, where):
    """The export's own refusals, before any query: columns chosen, served publicly, never parcel-only; conditions
    never on a withheld, never-public or neighbourhood column (landquery refuses the rest)."""
    if not columns or not isinstance(columns, (list, tuple)) or not all(isinstance(c, str) for c in columns):
        raise QueryError("columns: the list of columns the file holds (see the columns tool); unit_id, appellation and "
                         "block_id always come first")
    if len(columns) > MAX_EXPORT_COLUMNS: raise QueryError(f"at most {MAX_EXPORT_COLUMNS} columns")
    if len(set(columns)) != len(columns): raise QueryError("a column is named twice")
    def public(c): return c in lq.meta and lq.meta[c]["licence_cleared"] and c not in cat.PUBLIC_EXCLUDE
    only = [c for c in columns if c in PARCEL_ONLY]
    if only: raise QueryError(f"shown with one parcel at a time (the parcel tool), never in a search or an export: {only}")
    held = [c for c in columns if c in lq.all_columns and not public(c)]
    if held: raise QueryError(f"not exported (a source's licence is not cleared, or never served publicly): {held}")
    for cond in where or []:
        c = cond.get("column") if isinstance(cond, dict) else None
        if c in NOT_FILTERABLE: continue   # landquery's own message (the decile is never a search condition)
        if isinstance(c, str) and c in lq.all_columns and not public(c):
            raise QueryError(f"{c} is not served publicly, so an export cannot be filtered on it")


def export(lq, columns, where=None, district=None, region=None, bbox=None, offset=0):
    """{csv, sidecar, total, count, offset, next_offset, cap, name}: the rows matching the query (public rules, whatever
    lq's audience), at most the cap from offset, and the sidecar text that goes with them."""
    check(lq, columns, where)
    cols = lq._columns(list(columns))   # unknown, withheld and parcel-only columns refused as in a search
    sql_where, params, scope = lq._where(bbox, where, district, region)
    if isinstance(offset, bool): raise QueryError("offset must be a whole number")
    try: offset = int(offset)
    except (TypeError, ValueError, OverflowError): raise QueryError("offset must be a whole number") from None
    if not 0 <= offset <= MAX_OFFSET: raise QueryError(f"offset must be between 0 and {MAX_OFFSET}")
    cap = MAX_EXPORT_ROWS if len(cols) <= WIDE_COLUMNS and not any(c in NOTE_ONLY for c in cols) else MAX_EXPORT_ROWS_WIDE
    fixed = ["unit_id", "appellation", "block_id"]
    head = list(dict.fromkeys(fixed + cols))
    sel = ", ".join(f'"{c}"' for c in head)
    count, res = lq._run_all([(f"SELECT count(*) FROM units{sql_where}", params, False),
                              (f"SELECT {sel} FROM units{sql_where} ORDER BY unit_id LIMIT {cap} OFFSET {offset}", params, True)])
    total = count[0][0]
    names, data = res
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")   # RFC 4180
    w.writerow(head)
    for r in data:
        w.writerow([_cell(lq._value(c, v)) for c, v in zip(names, r)])
    text = buf.getvalue()
    n = len(data)
    nxt = offset + n if offset + n < total else None
    blocks = sorted({r[names.index("block_id")] for r in data})
    side = sidecar(lq, head, cols, dict(columns=list(columns), where=where or [], district=district, region=region,
                                        bbox=bbox, offset=offset), scope, total, offset, n, nxt, cap, blocks, text)
    return dict(csv=text, sidecar=side, total=total, count=n, offset=offset, next_offset=nxt, cap=cap,
                scope=scope, sha256=hashlib.sha256(text.encode("utf-8")).hexdigest())


def _sources(lq, cols, scope):
    keys = []
    for c in cols: keys += lq.meta[c]["sources"]
    if scope: keys.append("meshblocks")
    return list(dict.fromkeys(["parcels"] + keys))


def sidecar(lq, head, cols, query, scope, total, offset, n, nxt, cap, blocks, text):
    """The sidecar's text: everything a reader of the CSV needs to know where each value came from, and the notices."""
    L = []
    build = lq.prov.get("build") or {}
    L.append("land-query export (CSV with this sidecar)")
    L.append("")
    L.append(f"File: {n:,} parcel{'' if n == 1 else 's'}, rows {offset + 1 if n else 0:,} to {offset + n:,} of {total:,} matching"
             + (f"; the rest: the same query with offset {nxt:,}" if nxt is not None else "") + f" (at most {cap:,} rows a file).")
    L.append("Format: UTF-8, comma-separated, one row per parcel, ordered by LINZ parcel id (unit_id); NZTM2000 metres. "
             "Lists and objects are JSON text. A text value that would start with =, +, -, @, a tab or a carriage return "
             "has an apostrophe put in front, so a spreadsheet shows it as text, not a formula.")
    L.append(f"CSV sha256: {hashlib.sha256(text.encode('utf-8')).hexdigest()}")
    L.append("Query: " + json.dumps(query, ensure_ascii=False, sort_keys=True))
    if scope:
        L.append(f"Scope: {scope['level']} {scope['name']} (code {scope['code']}), Stats NZ 2023 areas: the meshblock holding "
                 "each parcel's point decides (meshblocks).")
    L.append(f"Data: {lq.run or 'run not recorded'}"
             + (f" (index built {build.get('built')}, commit {build.get('commit')})" if build else ""))
    L.append("")
    L.append("Notices")
    L.append(f"- {NOTICE}")
    L.append(f"- {EMPTY}")
    for group, words in CAVEATS:
        if any(c in group for c in cols): L.append(f"- {words}")
    L.append("")
    L.append("Columns")
    for c in head:
        m = lq.meta[c]
        L.append(f"- {c}: {m['kind']}; {m['meaning'].rstrip('.')}. Sources: {', '.join(m['sources'])}; fit for parcel use: {m['fit']}.")
    L.append("")
    L.append("Sources (the fetch dates of the data these rows were built from; SOURCES.md's register has each in full)")
    credits = []
    alias = {"lakes": "lakes_rivers", "rivers": "lakes_rivers"}
    names = dict(lq.NATIONAL_NAMES) if lq.national else {}   # short names; SOURCES.md's register has the full record
    for k in _sources(lq, cols, scope):
        s = lq.sources.get(k, {})
        p = lq.prov.get(alias.get(k, k), {})
        bb = p.get("by_block") or {}
        dates = sorted(_dates([bb.get(b) for b in blocks], set()))
        name = names.get(alias.get(k, k)) or s.get("dataset")
        lic = (s.get("licence") or "not recorded").lstrip("✅◐ ").rstrip(".")
        if k in ("zoning", "hazards"):   # each council whose layer covers the rows' tiles, with its own licence words
            each = {}
            for b in blocks:
                for e in (bb.get(b) or []):
                    if isinstance(e, dict) and e.get("source"): each.setdefault((e["source"], e.get("kind") or ""), e)
            lic = "; ".join(f"{n}{' (' + kd + ')' if kd else ''}: {e.get('licence')}" for (n, kd), e in sorted(each.items())) or "no council's layer among these rows"
            what = "district plan zones" if k == "zoning" else "hazard areas"
            for (n, kd), e in sorted(each.items()):
                l = str(e.get("licence") or "CC BY 4.0")
                said = re.search(r'say: "([^"]+)"', l)   # a council that asks derived work to carry its own words (Taupō)
                credits.append(f"Contains {what} from {n}{' (' + (e.get('plan') or e.get('label')) + ')' if (e.get('plan') or e.get('label')) else ''}, "
                               f"licensed under {l.split(';')[0].strip()}" + (f'. {said.group(1)}' if said else "")
                               + (", and is not the authoritative source" if said and "not the authoritative source" in l else ""))
        elif k in HAZARD_KEYS:   # each council (or DOC) source whose parcels lie in the rows' tiles, as prepare recorded
            each = {e["source"]: e for b in blocks for e in (bb.get(b) or []) if isinstance(e, dict) and e.get("source")}
            lic = "; ".join(f"{n}: {e.get('licence')}" for n, e in sorted(each.items())) or "no source's parcels among these rows"
            credits += [e["credit"] for _, e in sorted(each.items()) if e.get("credit")]
        elif CREDITS.get(k): credits.append(CREDITS[k])
        L.append(f"- {k}: {name}. Licence: {lic}." + (f" Fetched: {', '.join(dates)}." if dates else ""))
    L.append("")
    L.append("Credits (each once)")
    for c in dict.fromkeys(credits): L.append(f"- {c}")
    L.append("")
    return "\n".join(L)


def main(argv):
    import argparse
    from landquery import LandQuery
    ap = argparse.ArgumentParser(prog="python -m export", description=__doc__.split("\n\n")[0])
    ap.add_argument("results"); ap.add_argument("out")
    ap.add_argument("--columns", required=True, help="comma-separated column names")
    g = ap.add_mutually_exclusive_group(); g.add_argument("--district"); g.add_argument("--region")
    ap.add_argument("--where", help='JSON list of {column, op, value}, e.g. [{"column": "zone_class", "op": "=", "value": "residential"}]')
    ap.add_argument("--bbox", help="xmin,ymin,xmax,ymax (NZTM2000 metres, at most 20 km across)")
    ap.add_argument("--offset", type=int, default=0)
    a = ap.parse_args(argv)
    try:
        where = json.loads(a.where) if a.where else None
        bbox = [float(x) for x in a.bbox.split(",")] if a.bbox else None
    except ValueError as e: sys.exit(f"--where must be JSON and --bbox four numbers: {e}")
    lq = LandQuery(a.results, "public")
    try: r = export(lq, [c.strip() for c in a.columns.split(",") if c.strip()], where, a.district, a.region, bbox, a.offset)
    except QueryError as e: sys.exit(f"refused: {e}")
    for path, body in ((a.out, r["csv"]), (a.out + ".txt", r["sidecar"])):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="") as fh: fh.write(body)
        os.replace(tmp, path)
    print(f"{r['count']:,} of {r['total']:,} parcels -> {a.out} (+ {a.out}.txt)"
          + (f"; next part: --offset {r['next_offset']}" if r["next_offset"] is not None else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
