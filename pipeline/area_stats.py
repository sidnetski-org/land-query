"""Jobs, industry and new dwellings consented by area, on the area ladder (T-139 "jobs and industry by area"; T-132).

Two Stats NZ tables, both "Source: Stats NZ", CC BY 4.0 ("Unless noted otherwise, all content on stats.govt.nz is
licensed under the Creative Commons 4.0 International Licence"):
- Business demography, geographic units by industry and statistical area (annual, as at February): per area and
  ANZSIC06 industry, business units (geo_count) and employees (ec_count). Area codes: A + SA2 2023 code, T + district
  (territorial authority) code, R + region code, C + Auckland local board (not used: the ladder has no local boards).
  The metadata's area list is exactly the 2,395 SA2 2023 codes (with 363700, which the 2026 boundaries split), so the A
  codes are SA2 2023, the ladder's SA2s. Stats NZ randomly rounds every count (the February 2026 file: business
  units to a multiple of 3; employees to a multiple of 3 below 20, then 5, then 10 or more, as the figures show) and
  says the figures are provisional. Nothing is suppressed in the February 2026 file; a cell that is not a whole
  number (a symbol such as "..", "C" or "S", or empty) is read as suppressed: no figure, never a zero.
- New dwellings consented by statistical area 2 (monthly): per SA2 and month, new dwelling units consented, split
  houses, apartments, retirement village units, townhouses, flats and other units. Stats NZ publishes it on 2023 and
  on 2026 SA2 boundaries; the ladder is SA2 2023, so the 2023 file is read (a 2026 code stops the build). These are
  counts of units, not rounded (the total is the sum of the four kinds in every row), so sums are exact.

What is worked out (one row per area at each level: sa2, sa3, district, region, nz):
- jobs: employees and business units in the latest year (February), the same five years before, the change; the three
  industries (ANZSIC06 divisions, in plain words) with the most employees and each one's share of all employees.
  SA2: Stats NZ's own figure. District, region and New Zealand: Stats NZ's own figure for that area (T and R rows,
  RTotal), never a sum of rounded SA2 figures. SA3 (no Stats NZ figure): the sum of its SA2s' rounded figures, said so
  in jobs_basis and the text; no sum when any of its SA2s' totals is suppressed. An SA2 without a row for the year
  (February 2026: 99 of 2,395, 49 never listed and 50 listed in earlier years only; inlets, inland water, oceanic areas,
  islands, forest parks) has no figure, never an assumed 0, and adds nothing to its SA3's sum (jobs_sa2s_missing counts
  them).
- dwellings: units consented in the last 12 months of the file and the 12 months before, by kind; summed exactly over
  SA2s for the higher levels. Per 1,000 dwellings is not given: the ladder has no dwelling count (it counts parcels,
  building outlines and addresses), and it says so (DWELLINGS_PER_1000_NOTE).
Every code in either table must be one of the ladder's SA2s: one that is not stops the build (the tables and the
ladder are on different boundaries; never joined silently).

Usage:
  area_stats.py fetch SOURCE OUT_DIR     # SOURCE: a stats.govt.nz https URL to the release's zip, or a local .zip/.csv;
                                         # OUT_DIR/<zip name> and <zip name>.json (url, sha256, fetched); one per release
  area_stats.py build MB_DIR BUSINESS DWELLINGS OUT_DIR
      MB_DIR: the ladder's meshblocks (meshblocks.parquet); BUSINESS, DWELLINGS: the CSVs, or the zips as fetched
      (the dwellings zip's 2023-boundary CSV is taken). Writes OUT_DIR/area_stats.parquet and area_stats.json
      (sources, periods, credits, counts, sha256 of the parquet file).
"""
import datetime as dt, hashlib, json, os, re, shutil, sys, tempfile, urllib.parse, urllib.request, zipfile
import numpy as np, pandas as pd

LICENCE_URL = "https://creativecommons.org/licenses/by/4.0/"
LEVELS = ("sa2", "sa3", "district", "region", "nz")
DIVISIONS = {   # ANZSIC06 divisions in plain words (Stats NZ's names, sentence case)
    "A": "Agriculture, forestry and fishing", "B": "Mining", "C": "Manufacturing",
    "D": "Electricity, gas, water and waste services", "E": "Construction", "F": "Wholesale trade",
    "G": "Retail trade", "H": "Accommodation and food services", "I": "Transport, postal and warehousing",
    "J": "Information media and telecommunications", "K": "Financial and insurance services",
    "L": "Rental, hiring and real estate services", "M": "Professional, scientific and technical services",
    "N": "Administrative and support services", "O": "Public administration and safety", "P": "Education and training",
    "Q": "Health care and social assistance", "R": "Arts and recreation services", "S": "Other services"}
KINDS = [("houses", "houses"), ("townhouses", "townhouses, flats and other units"), ("apartments", "apartments"),
         ("retirement", "retirement village units")]
DW_COLS = dict(total="total_dwelling_units", houses="houses", apartments="apartments",
               retirement="retirement_village_units", townhouses="townhouses_flats_units_other")
BUSINESS_COLS = ["anzsic06", "Area", "year", "geo_count", "ec_count"]
YEARS_BACK = 5
PCT_FROM = 100   # a change in percent only from at least this many employees: below it, random rounding swamps it
DWELLINGS_PER_1000_NOTE = ("Per 1,000 dwellings is not given: the area ladder has no dwelling count (it counts parcels, "
                           "building outlines and addresses, which are not dwellings).")
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
FETCH_HOSTS = ("www.stats.govt.nz", "stats.govt.nz")


# ---- fetch: one release's zip, by the URL the chief of staff passes (no scraping of the listing page) ----
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def fetch(source, out):
    """SOURCE (a stats.govt.nz https URL, or a local .zip or .csv) -> OUT/<its file name> and OUT/<name>.json (the
    URL or local path, sha256, size, when fetched, the zip's members). An existing file of the same name is kept and the
    new one refused when they differ: a release is fetched once (a changed file under the same name is news)."""
    os.makedirs(out, exist_ok=True)
    remote = source.startswith(("http://", "https://"))
    if remote:
        u = urllib.parse.urlparse(source)
        if u.scheme != "https" or u.hostname not in FETCH_HOSTS:
            raise RuntimeError(f"{source}: only https addresses on stats.govt.nz are fetched")
        name = os.path.basename(urllib.parse.unquote(u.path))
    else:
        name = os.path.basename(source)
    if not re.fullmatch(r"[\w .()\-]+\.(zip|csv)", name, re.I): raise RuntimeError(f"{name}: expected a .zip or .csv file")
    dest = os.path.join(out, name)
    tmp = dest + ".part"
    if remote:
        req = urllib.request.Request(source, headers={"User-Agent": "land-query area_stats.py"})
        with urllib.request.urlopen(req, timeout=300) as r, open(tmp, "wb") as fh: shutil.copyfileobj(r, fh)
    else:
        shutil.copyfile(source, tmp)
    members = None
    if name.lower().endswith(".zip"):
        with zipfile.ZipFile(tmp) as z: members = [i.filename for i in z.infolist()]
    h = sha256(tmp)
    if os.path.exists(dest) and sha256(dest) != h:
        os.remove(tmp)
        raise RuntimeError(f"{dest} exists with other contents: this release was fetched before and has changed; "
                           "move the old file aside to take the new one")
    os.replace(tmp, dest)
    rec = dict(source=source if remote else os.path.abspath(source), file=name, sha256=h, bytes=os.path.getsize(dest),
               fetched=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), members=members,
               licence="Stats NZ, CC BY 4.0")
    json.dump(rec, open(dest + ".json", "w"), indent=1)
    print(json.dumps(rec, indent=1))
    return dest


# ---- reading ----
def _csv_from(path, want, tmpdir):
    """A CSV path from PATH (a CSV, or a zip holding it). want(member name) picks the member; exactly one must match.
    Members are written under tmpdir by their base name only (never a path from inside the zip)."""
    if not path.lower().endswith(".zip"): return path
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.lower().endswith(".csv") and want(os.path.basename(n))]
        if len(names) != 1: raise RuntimeError(f"{path}: expected one matching CSV, found {names or 'none'}")
        dest = os.path.join(tmpdir, re.sub(r"[^\w .()\-]", "_", os.path.basename(names[0])))
        with z.open(names[0]) as src, open(dest, "wb") as fh: shutil.copyfileobj(src, fh)
    return dest


def _count(s):
    """Text counts -> float, NaN where suppressed (anything not a whole number >= 0)."""
    v = pd.to_numeric(s.astype("string").str.strip(), errors="coerce")
    return v.where((v >= 0) & (v == v.round()))


def read_business(path):
    """The business demography CSV -> DataFrame[anzsic06, area, year, geo, ec] (geo, ec float; NaN = suppressed) for the
    total and the divisions, every year, areas A, T and R (and RTotal). Columns found by name (case-insensitive)."""
    import duckdb
    with tempfile.TemporaryDirectory() as d:
        f = _csv_from(path, lambda n: "geographic-units" in n.lower() or "geographic units" in n.lower(), d)
        con = duckdb.connect()
        head = [c[0] for c in con.execute("SELECT * FROM read_csv(?, all_varchar=true, header=true) LIMIT 0", [f]).description]
        low = {c.lower(): c for c in head}
        missing = [c for c in BUSINESS_COLS if c.lower() not in low]
        if missing: raise RuntimeError(f"{path}: not the business demography table, no {missing} among {head}")
        q = lambda c: '"' + low[c.lower()].replace('"', '""') + '"'
        df = con.execute(f"""SELECT trim({q("anzsic06")}) AS anzsic06, trim({q("Area")}) AS area, trim({q("year")}) AS "year",
                                    {q("geo_count")} AS geo, {q("ec_count")} AS ec
                             FROM read_csv(?, all_varchar=true, header=true)
                             WHERE (trim({q('anzsic06')}) = 'Total' OR length(trim({q('anzsic06')})) = 1)
                               AND (trim({q('Area')}) = 'RTotal' OR regexp_matches(trim({q('Area')}), '^[ATR][0-9]+$'))""",
                          [f]).df()
    df["year"] = pd.to_numeric(df.year, errors="raise").astype(int)
    df["geo"], df["ec"] = _count(df.geo), _count(df.ec)
    if df.duplicated(["anzsic06", "area", "year"]).any(): raise RuntimeError(f"{path}: an area, industry and year appears twice")
    return df


def read_dwellings(path):
    """New dwellings consented by SA2 2023 -> DataFrame[month (Timestamp), sa2, total, houses, ...]. The 2026-boundary
    file has a 2026 code the ladder lacks, so it stops at the vintage check, as any other non-2023 file."""
    with tempfile.TemporaryDirectory() as d:
        f = _csv_from(path, lambda n: "2023 statistical area 2" in n.lower(), d)
        df = pd.read_csv(f, dtype=str)
    cols = {c.lower(): c for c in df.columns}
    need = ["month", "sa2_code"] + list(DW_COLS.values())
    missing = [c for c in need if c not in cols]
    if missing: raise RuntimeError(f"{path}: not the new dwellings consented table, no {missing}")
    out = pd.DataFrame(dict(month=pd.to_datetime(df[cols["month"]].str.strip(), format="%Y-%m-%d"),
                            sa2=df[cols["sa2_code"]].str.strip()))
    for k, c in DW_COLS.items(): out[k] = _count(df[cols[c]])
    if out.duplicated(["month", "sa2"]).any(): raise RuntimeError(f"{path}: an SA2 and month appears twice")
    return out


def ladder(mb):
    """The ladder's SA2s from its meshblocks -> DataFrame indexed by SA2 code: sa2_name, sa3, sa3_name, district,
    ta_name, region, region_name. An SA2 in meshblocks of more than one SA3, district or region (none
    expected in 2023: they nest) takes the one with most meshblocks; sa2_split counts them."""
    m = mb[["sa2_2023", "sa2_name", "sa3_2023", "sa3_name", "ta2023", "ta_name", "regc2023", "region_name"]].dropna(subset=["sa2_2023"]).copy()
    # codes as the ladder has them (so area_stats.parquet joins area_figures.parquet on level and code); the business
    # table's T and R codes are padded to 3 and 2 digits when looked up (jobs)
    for c, f in (("sa2", "sa2_2023"), ("sa3", "sa3_2023"), ("district", "ta2023"), ("region", "regc2023")):
        m[c] = m[f].astype(str).str.strip()
    split = int((m.groupby("sa2")[["sa3", "district", "region"]].nunique() > 1).any(axis=1).sum())
    keys = ["sa2", "sa2_name", "sa3", "sa3_name", "district", "ta_name", "region", "region_name"]
    t = m.groupby(keys, dropna=False).size().reset_index(name="_n").sort_values(["sa2", "_n"], ascending=[True, False])
    t = t.drop_duplicates("sa2").set_index("sa2").drop(columns="_n")
    t.attrs["split"] = split
    return t


def check_vintage(codes, lad, what):
    """Stop when a table's SA2 code is not one of the ladder's: the two are on different boundaries."""
    bad = sorted(set(codes) - set(lad.index))
    if bad:
        raise RuntimeError(f"{what}: {len(bad)} SA2 codes not in the area ladder's SA2 2023 list, for example {bad[:5]}: "
                           "the table is on other boundaries (a 2026-boundary file?); use the SA2 2023 table")


# ---- working out ----
def month_label(ts): return f"{MONTHS[ts.month - 1]} {ts.year}"


def _jobs_frame(b, year):
    """One row per area for one year: geo_total, ec_total, ec_A..ec_S. A division with no row for an area that has a
    total is 0 (Stats NZ lists the industries an area has); a suppressed cell is NaN (unknown, never 0)."""
    y = b[b.year == year]
    tot = y[y.anzsic06 == "Total"].set_index("area")[["geo", "ec"]].rename(columns=dict(geo="geo_total", ec="ec_total"))
    dv = y[y.anzsic06.isin(list(DIVISIONS))].assign(ec=lambda x: x.ec.fillna(-1))
    div = dv.pivot(index="area", columns="anzsic06", values="ec").reindex(index=tot.index, columns=list(DIVISIONS)).fillna(0)
    div = div.where(div >= 0)
    div.columns = [f"ec_{c}" for c in div.columns]
    return tot.join(div)


def _top(row):
    """[(division, employees, share %)] of the three divisions with most employees (ties: by letter), from a row of
    ec_total and ec_A..; shares of the total, both rounded by Stats NZ. Suppressed divisions are left out of the ranking."""
    tot = row.get("ec_total")
    vals = sorted(((-row[f"ec_{c}"], c) for c in DIVISIONS if pd.notna(row.get(f"ec_{c}")) and row[f"ec_{c}"] > 0))
    out = []
    for neg, c in vals[:3]:
        share = round(100 * -neg / tot, 1) if pd.notna(tot) and tot > 0 else None
        out.append((c, int(-neg), share))
    return out


def jobs(b, lad):
    """One row per area (level, code) with the jobs figures; see the module's docstring for each level's basis."""
    latest = int(b.year.max()); prev = latest - YEARS_BACK
    if prev not in set(b.year): raise RuntimeError(f"business table: no {prev} figures for the {YEARS_BACK}-year change")
    now, then = _jobs_frame(b, latest), _jobs_frame(b, prev)
    check_vintage([a[1:] for a in b.area.unique() if a.startswith("A")], lad, "business table")   # every year's codes
    rows = []

    def add(level, code, n, t, basis, nsa2=None, missing=None, suppressed=None):
        r = dict(level=level, code=code, jobs_basis=basis, jobs_sa2s=nsa2, jobs_sa2s_missing=missing,
                 jobs_sa2s_suppressed=suppressed)
        r["business_units"] = n.get("geo_total") if n is not None else np.nan
        r["employees"] = n.get("ec_total") if n is not None else np.nan
        r["business_units_prev"] = t.get("geo_total") if t is not None else np.nan
        r["employees_prev"] = t.get("ec_total") if t is not None else np.nan
        top = _top(n) if n is not None and pd.notna(n.get("ec_total")) else []
        for i in range(3):
            c, e, s = top[i] if i < len(top) else (None, np.nan, np.nan)
            r[f"top{i + 1}_industry"] = DIVISIONS.get(c); r[f"top{i + 1}_employees"] = e; r[f"top{i + 1}_share_pct"] = s
        r["industries_suppressed"] = int(sum(pd.isna(n.get(f"ec_{c}")) for c in DIVISIONS)) if n is not None and pd.notna(n.get("ec_total")) else None
        rows.append(r)

    get = lambda f, k: f.loc[k] if k in f.index else None
    for s in lad.index:
        add("sa2", s, get(now, "A" + s), get(then, "A" + s), "Stats NZ" if ("A" + s) in now.index else None)
    # SA3: the sum of its SA2s' rounded figures (no Stats NZ figure at SA3); none when any SA2's total is suppressed;
    # a division suppressed in any of its SA2s is left out of the ranking (NaN)
    for s3, members in lad.groupby("sa3").groups.items():
        sums, nsup = {}, 0
        for nm, f in (("now", now), ("then", then)):
            sub = f.loc[[k for k in ("A" + m for m in members) if k in f.index]]
            bad = int((sub.ec_total.isna() | sub.geo_total.isna()).sum())
            if nm == "now": nsup = bad
            sums[nm] = None if bad or sub.empty else sub.sum(skipna=False)
        missing = int(sum(("A" + m) not in now.index for m in members))
        add("sa3", s3, sums["now"], sums["then"], "sum of SA2s" if sums["now"] is not None else None,
            nsa2=len(members) - missing, missing=missing, suppressed=nsup)
    # district, region, NZ: Stats NZ's own figures
    for level, col, pre, width in (("district", "district", "T", 3), ("region", "region", "R", 2)):
        for code in sorted(set(lad[col])):
            k = pre + code.zfill(width)
            add(level, code, get(now, k), get(then, k), "Stats NZ" if k in now.index else None)
    add("nz", "NZ", get(now, "RTotal"), get(then, "RTotal"), "Stats NZ" if "RTotal" in now.index else None)
    out = pd.DataFrame(rows)
    for c in out:
        if c not in ("level", "code", "jobs_basis") and not c.endswith("_industry"): out[c] = pd.to_numeric(out[c]).astype(float)
    out["jobs_year"] = latest; out["jobs_prev_year"] = prev
    return out, dict(year=latest, prev_year=prev,
                     sa2_listed=int(sum(a.startswith("A") for a in now.index)),
                     sa2_not_listed=sorted(set(lad.index) - {a[1:] for a in now.index if a.startswith("A")}),
                     suppressed_cells=int(b[["geo", "ec"]].isna().sum().sum()),
                     sum_of_sa2_employees=int(now.loc[[a for a in now.index if a.startswith("A")], "ec_total"].sum()),
                     nz_employees=None if "RTotal" not in now.index else float(now.loc["RTotal", "ec_total"]))


def dwellings(d, lad):
    """One row per area (level, code) with units consented in the last 12 months of the file and the 12 before, by kind.
    An SA2 with a suppressed cell or without all 12 months in a period has no figure for it, nor have the areas above
    it (dw_sa2s_unknown); an SA2 the table does not list at all is left out of the sums above it (dw_sa2s_missing) and
    has no figure itself."""
    check_vintage(d.sa2.unique(), lad, "dwellings table")
    last = d.month.max()
    a0 = last - pd.DateOffset(months=11); a1 = last - pd.DateOffset(months=23); z1 = a0 - pd.DateOffset(months=1)
    listed = set(d.sa2)
    sa2 = lad[["sa3", "district", "region"]].copy(); sa2["nz"] = "NZ"
    sa2["_listed"] = sa2.index.isin(listed)
    for suf, (a, z) in (("", (a0, last)), ("_prev", (a1, z1))):
        sub = d[(d.month >= a) & (d.month <= z)]
        g = sub.groupby("sa2")
        s_ = g[list(DW_COLS)].sum()
        ok = (g.month.nunique() == 12) & ~g[list(DW_COLS)].apply(lambda x: x.isna().any().any())
        s_ = s_.where(ok, axis=0)
        sa2 = sa2.join(s_.add_prefix("dw_").add_suffix(suf))
        sa2["_unknown" + suf] = sa2["_listed"] & sa2["dw_total" + suf].isna()
    cols = {suf: [f"dw_{k}{suf}" for k in DW_COLS] for suf in ("", "_prev")}
    rows = [sa2[cols[""] + cols["_prev"]].assign(level="sa2", code=sa2.index, dw_sa2s_missing=(~sa2._listed).astype(int),
                                                  dw_sa2s_unknown=sa2._unknown.astype(int))]
    for level in ("sa3", "district", "region", "nz"):
        g = sa2.groupby(level)
        t = pd.DataFrame(index=g.size().index)
        for suf in ("", "_prev"):
            unk = g["_unknown" + suf].sum()
            t[cols[suf]] = g[cols[suf]].sum(min_count=1).where(unk == 0, axis=0)
        t["dw_sa2s_missing"] = g._listed.apply(lambda x: int((~x).sum()))
        t["dw_sa2s_unknown"] = g._unknown.sum().astype(int)
        rows.append(t.assign(level=level, code=t.index))
    out = pd.concat(rows, ignore_index=True)
    for c in out:
        if c.startswith("dw_"): out[c] = pd.to_numeric(out[c]).astype(float)
    out["dw_period"] = f"{month_label(a0)} to {month_label(last)}"
    out["dw_prev_period"] = f"{month_label(a1)} to {month_label(z1)}"
    return out, dict(last_month=month_label(last), first_month=month_label(d.month.min()),
                     dw_period=out.dw_period.iloc[0], dw_prev_period=out.dw_prev_period.iloc[0],
                     sa2_listed=len(listed), sa2_not_listed=sorted(set(lad.index) - listed),
                     suppressed_cells=int(d[list(DW_COLS)].isna().sum().sum()))


def names(lad):
    """(level, code) -> name for every area of the ladder above meshblocks."""
    out = [("sa2", c, n) for c, n in lad.sa2_name.items()]
    for level, code, name in (("sa3", "sa3", "sa3_name"), ("district", "district", "ta_name"), ("region", "region", "region_name")):
        t = lad[[code, name]].drop_duplicates(code)
        out += [(level, c, n) for c, n in zip(t[code], t[name])]
    out.append(("nz", "NZ", "New Zealand"))
    return pd.DataFrame(out, columns=["level", "code", "name"])


def area_stats(b, d, lad):
    j, jm = jobs(b, lad)
    w, wm = dwellings(d, lad)
    df = names(lad).merge(j, on=["level", "code"], how="left").merge(w, on=["level", "code"], how="left")
    df["level"] = pd.Categorical(df.level, LEVELS, ordered=True)
    df = df.sort_values(["level", "code"]).reset_index(drop=True)
    df["level"] = df.level.astype(str)
    return df, jm, wm


# ---- wording: one place, for the map's panel, the query services and the free Worker (area_text.py) ----
def _n(v): return f"{int(v):,}"


def credits(meta):
    """{"business": ..., "dwellings": ...}: each source's credit, period and caveats, once per page or answer."""
    j, w = meta["business"], meta["dwellings"]
    return dict(
        business=(f"Jobs and business units: Source: Stats NZ, New Zealand business demography statistics: At February "
                  f"{j['year']} (geographic units by industry and statistical area), licensed by Stats NZ for reuse under "
                  f"the Creative Commons Attribution 4.0 International licence ({LICENCE_URL}). Employees are a head count "
                  f"of salary and wage earners in February, by where the business unit is, not where people live. Stats "
                  f"NZ rounds every count randomly, so small figures are approximate and parts may not add to totals; the "
                  f"latest figures are provisional. Changed by land-query: the {YEARS_BACK}-year change, the industries "
                  f"ranked (ANZSIC06 divisions, in plain words), SA3s summed from their SA2s' rounded figures; the wording "
                  f"is land-query's."),
        dwellings=(f"New dwellings consented: Source: Stats NZ, Building consents issued: {w['last_month']} (new dwellings "
                   f"consented by 2023 statistical area 2), licensed by Stats NZ for reuse under the Creative Commons "
                   f"Attribution 4.0 International licence ({LICENCE_URL}). A consent is permission to build, not a "
                   f"dwelling built. Changed by land-query: months summed into 12-month periods, and SA2s into larger "
                   f"areas. {DWELLINGS_PER_1000_NOTE}"))


def jobs_text(r):
    """One plain line for an area's jobs, or None when it has no figure."""
    if pd.isna(r.get("employees")) or pd.isna(r.get("business_units")): return None
    y, py = int(r["jobs_year"]), int(r["jobs_prev_year"])
    s = f"{_n(r['employees'])} employees in {_n(r['business_units'])} business units (February {y})"
    if pd.notna(r.get("employees_prev")) and pd.notna(r.get("business_units_prev")):
        s += f"; February {py}: {_n(r['employees_prev'])} employees in {_n(r['business_units_prev'])} units"
        if r["employees_prev"] >= PCT_FROM:
            pct = 100 * (r["employees"] - r["employees_prev"]) / r["employees_prev"]
            s += " (employees about the same)" if abs(pct) < 0.5 else f" (employees {'up' if pct > 0 else 'down'} {abs(pct):.0f}%)"
    s += "."
    tops = [(r[f"top{i}_industry"], r[f"top{i}_share_pct"]) for i in (1, 2, 3) if isinstance(r.get(f"top{i}_industry"), str)]
    if tops:
        s += " Most employees in: " + ", ".join(f"{n.lower() if k else n} ({p:.0f}%)" if pd.notna(p) else n
                                                 for k, (n, p) in enumerate(tops)) + "."
    if r.get("jobs_basis") == "sum of SA2s":
        n = int(r["jobs_sa2s"])
        s += f" Summed by land-query from {n} SA2 figure{'s' if n != 1 else ''}, each rounded by Stats NZ"
        m = r.get("jobs_sa2s_missing")
        s += (f"; {int(m)} SA2{'s' if m > 1 else ''} Stats NZ does not list left out." if pd.notna(m) and m > 0 else ".")
    return s


def dwellings_text(r):
    """One plain line for an area's new dwellings consented, or None when it has no figure."""
    if pd.isna(r.get("dw_total")): return None
    kinds = ", ".join(f"{n} {_n(r['dw_' + k])}" for k, n in KINDS if pd.notna(r.get("dw_" + k)) and r["dw_" + k] > 0)
    s = f"{_n(r['dw_total']) if r['dw_total'] else 'None'} consented {r['dw_period']}" + (f" ({kinds})" if kinds else "")
    if pd.notna(r.get("dw_total_prev")): s += f"; {_n(r['dw_total_prev'])} in the 12 months before ({r['dw_prev_period']})"
    s += "."
    m = r.get("dw_sa2s_missing")
    if r.get("level") != "sa2" and pd.notna(m) and m > 0:
        s += f" {int(m)} SA2{'s' if m > 1 else ''} not in Stats NZ's table left out."
    return s


def _num(v): return None if v is None or pd.isna(v) else (int(v) if float(v).is_integer() else float(v))


def summary(r):
    """An area's figures as the query services give them: {"jobs": {...}, "new_dwellings": {...}} (either None)."""
    jobs_ = None
    if jobs_text(r):
        jobs_ = dict(period=f"February {int(r['jobs_year'])}", employees=_num(r["employees"]),
                     business_units=_num(r["business_units"]),
                     before=dict(period=f"February {int(r['jobs_prev_year'])}", employees=_num(r.get("employees_prev")),
                                 business_units=_num(r.get("business_units_prev"))),
                     top_industries=[dict(industry=r[f"top{i}_industry"], employees=_num(r[f"top{i}_employees"]),
                                          share_pct=_num(r[f"top{i}_share_pct"]))
                                     for i in (1, 2, 3) if isinstance(r.get(f"top{i}_industry"), str)],
                     basis=("Stats NZ's figure for this area" if r.get("jobs_basis") == "Stats NZ" else
                            f"the sum of {int(r['jobs_sa2s'])} SA2 figures, each rounded by Stats NZ"),
                     rounded=True, source="business", text=jobs_text(r))
    dw = None
    if dwellings_text(r):
        dw = dict(period=r["dw_period"], total=_num(r["dw_total"]), **{k: _num(r.get("dw_" + k)) for k, _ in KINDS},
                  before=dict(period=r["dw_prev_period"], total=_num(r.get("dw_total_prev")),
                              **{k: _num(r.get(f"dw_{k}_prev")) for k, _ in KINDS}),
                  per_1000_dwellings=None, source="dwellings", text=dwellings_text(r))
    return dict(jobs=jobs_, new_dwellings=dw)


def build(mb_dir, business, dwellings_path, out):
    mb = pd.read_parquet(os.path.join(mb_dir, "meshblocks.parquet"),
                         columns=["sa2_2023", "sa2_name", "sa3_2023", "sa3_name", "ta2023", "ta_name", "regc2023", "region_name"])
    lad = ladder(mb)
    b = read_business(business); d = read_dwellings(dwellings_path)
    df, jm, wm = area_stats(b, d, lad)
    os.makedirs(out, exist_ok=True)
    f = os.path.join(out, "area_stats.parquet"); tmp = f + ".tmp"
    df.to_parquet(tmp, index=False); os.replace(tmp, f)

    def rec(p):
        j = p + ".json"   # fetch's record beside the zip, when fetched by this script
        r = json.load(open(j)) if os.path.exists(j) else {}
        return dict(file=os.path.basename(p), sha256=r.get("sha256") or sha256(p), source=r.get("source"), fetched=r.get("fetched"))
    meta = dict(task="T-139 jobs and industry by area; new dwellings consented", files={"area_stats.parquet": sha256(f)},
                ladder_sa2s=len(lad), ladder_sa2_split=lad.attrs.get("split", 0),
                business=dict(title="New Zealand business demography statistics: geographic units by industry and statistical area",
                              publisher="Stats NZ", licence="Stats NZ, CC BY 4.0", **rec(business), **jm),
                dwellings=dict(title="New dwellings consented by 2023 statistical area 2 (monthly)", publisher="Stats NZ",
                               licence="Stats NZ, CC BY 4.0", **rec(dwellings_path), **wm),
                areas={lv: int((df.level == lv).sum()) for lv in LEVELS},
                sa3_sums_from_rounded=True, per_1000_dwellings=DWELLINGS_PER_1000_NOTE)
    meta["credits"] = credits(meta)
    tmp = os.path.join(out, "area_stats.json.tmp")
    json.dump(meta, open(tmp, "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    os.replace(tmp, os.path.join(out, "area_stats.json"))
    j, w = meta["business"], meta["dwellings"]
    print(f"{out}: {meta['areas']} areas; jobs February {j['year']} (and {j['prev_year']}), {j['sa2_listed']} SA2s listed, "
          f"{len(j['sa2_not_listed'])} not, {j['suppressed_cells']} suppressed cells, SA2s sum to {j['sum_of_sa2_employees']:,} "
          f"employees against Stats NZ's {j['nz_employees'] or 0:,.0f} for NZ; new dwellings {w['dw_period']} and "
          f"{w['dw_prev_period']}, {w['sa2_listed']} SA2s listed, {len(w['sa2_not_listed'])} not, {w['suppressed_cells']} suppressed cells")
    return df, meta


def check_files(d, meta):
    """None if area_stats.json describes area_stats.parquet beside it, else why not (as areas.check_files)."""
    for n, want in (meta.get("files") or {}).items():
        f = os.path.join(d, n)
        if not os.path.exists(f): return f"{f} is missing: rebuild it (pipeline/area_stats.py build)"
        if sha256(f) != want: return f"{f} is not the file area_stats.json describes: rebuild it (pipeline/area_stats.py build)"
    return None


def load(d):
    """(DataFrame, meta) from area_stats.parquet and area_stats.json in D, checked; RuntimeError if they disagree."""
    meta = json.load(open(os.path.join(d, "area_stats.json")))
    bad = check_files(d, meta)
    if bad: raise RuntimeError(bad)
    return pd.read_parquet(os.path.join(d, "area_stats.parquet")), meta


def sa2_table(df, meta):
    """What the query services and the map need, small: {credits, periods, sa2: {code: summary}} (SA2s with a figure)."""
    out = {}
    for r in df[df.level == "sa2"].to_dict("records"):
        s = summary(r)
        if s["jobs"] or s["new_dwellings"]: out[str(r["code"])] = dict(name=r["name"], **s)
    return dict(credits=meta["credits"], business=dict(year=meta["business"]["year"], prev_year=meta["business"]["prev_year"],
                                                       sha256=meta["business"].get("sha256"), source=meta["business"].get("source")),
                dwellings=dict(period=meta["dwellings"]["dw_period"], prev_period=meta["dwellings"]["dw_prev_period"],
                               sha256=meta["dwellings"].get("sha256"), source=meta["dwellings"].get("source")),
                per_1000_dwellings=DWELLINGS_PER_1000_NOTE, sa2=out)


if __name__ == "__main__":
    if sys.argv[1:2] == ["fetch"] and len(sys.argv) == 4: fetch(*sys.argv[2:4])
    elif sys.argv[1:2] == ["build"] and len(sys.argv) == 6: build(*sys.argv[2:6])
    else: print(__doc__); sys.exit(2)
