"""Tests for the query service (T-36). Run: python3 test_service.py"""
import json, os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import duckdb
import catalogue as cat
from landquery import LandQuery, QueryError

B1, B2 = "1765000_5465000_5000", "1770000_5470000_5000"



def kapiti_only(f):
    """A test of Kāpiti's own columns, sources or fixture: skipped for another council (T-87)."""
    def run():
        if cat.COUNCIL.NAME != "kapiti": print("SKIPPED for", cat.COUNCIL.NAME + ":", f.__name__); return
        return f()
    run.__name__ = f.__name__
    return run

def fixture(extra_rows=0, mirror=False):
    d = tempfile.mkdtemp()
    rows = [
        (1, "Lot 1 DP 1", B1, '{"General Residential Zone": 100.0}', 5.2, 800.0, 1765100, 5465100, 1765150, 5465150),
        (2, "Lot 2 DP 1", B1, '{"Open Space Zone": 100.0}', 6.1, 1200.0, 1765200, 5465200, 1765260, 5465260),
        (3, "Lot 3 DP 2", B2, None, 12.0, 300.0, 1770100, 5470100, 1770120, 5470120),
    ]
    db = duckdb.connect()
    rows += [(100 + i, f"Lot {100 + i} DP 9", B2, None, 3.0, 500.0, 1770000, 5470000, 1770010, 5470010) for i in range(extra_rows)]
    db.execute("""CREATE TABLE units (unit_id BIGINT, appellation VARCHAR, block_id VARCHAR, zones VARCHAR, ground_mean_m DOUBLE,
                  area_m2 DOUBLE, bbox_xmin DOUBLE, bbox_ymin DOUBLE, bbox_xmax DOUBLE, bbox_ymax DOUBLE)""")
    db.executemany("INSERT INTO units VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    db.execute(f"ALTER TABLE units ADD COLUMN geometry_source VARCHAR DEFAULT 'LINZ'")
    if mirror: db.execute(f"UPDATE units SET geometry_source = '{cat.COUNCIL.PARCELS_COPY}' WHERE unit_id = 3")
    db.execute(f"COPY units TO '{os.path.join(d, 'units.parquet')}' (FORMAT PARQUET)")
    prov = {k: dict(url=f"https://example/{k}", by_block={B1: dict(sha256=k + "1", fetched="t1"), B2: dict(sha256=k + "2", fetched="t2")})
            for k in ("parcels", "dem_2025", "zones", cat.COUNCIL.PARCELS_KEY)}
    json.dump(prov, open(os.path.join(d, "provenance.json"), "w"))
    open(os.path.join(d, "RUN.txt"), "w").write("Run 1 from commit abc")
    P = lambda *ks: {k: dict(url="u", licence="CC BY 4.0") for k in ks}
    json.dump(dict(queries=[dict(id="Q1", name="n", question="q", sql="s", count=1, provenance=P("parcels", "zones"), rows=[dict(unit_id=1, zones="{}", sources={})]),
                            dict(id="Q4", name="n", question="q", sql="s", count=1, provenance=P("parcels", "dem_2025"), rows=[dict(unit_id=3, area_m2=300.0, sources={})]),
                            # filters on a withheld column but returns only cleared ones (T-52 finding 7)
                            dict(id="W1", name="n", question="q", sql="SELECT unit_id FROM units WHERE zones IS NOT NULL", count=1,
                                 provenance=P("parcels", "zones"), rows=[dict(unit_id=1, sources={})])]),
              open(os.path.join(d, "inverse_queries.json"), "w"))
    return d


@kapiti_only
def test_catalogue_reads_licence_and_fit_from_sources_md():
    assert cat.SOURCES["zones"]["licence_cleared"] is False            # portal-wide statement only
    assert cat.SOURCES["dem_2025"]["licence_cleared"] is True
    assert cat.SOURCES["gw_liquefaction"]["fit"] == "not fit for parcel use"
    m = cat.column_meta("ww_head_ground_min_minus_invert_m")
    assert m["kind"] == "derived" and set(m["sources"]) == {"parcels", "ww_node", "dem_2025", "sea_mask"}


def test_every_published_column_is_catalogued():
    p = os.environ.get("LANDQ_RESULTS")
    if not p: print("SKIPPED: set LANDQ_RESULTS to check the published columns (the district workflow does)"); return
    cols = [r[0] for r in duckdb.connect().execute("DESCRIBE SELECT * FROM read_parquet(?)", [os.path.join(p, "units.parquet")]).fetchall()]
    assert [c for c in cols if cat.column_meta(c) is None] == []


@kapiti_only
def test_public_mode_withholds_portal_statement_columns_and_refuses_filters_on_them():
    lq = LandQuery(fixture(), "public")
    assert "zones" in lq.withheld and "ground_mean_m" in lq.columns
    r = lq.parcel(unit_id=1)
    assert "zones" not in r["rows"][0]["values"] and r["rows"][0]["values"]["ground_mean_m"] == 5.2
    for bad in (lambda: lq.search(where=[dict(column="zones", op="has_class", value="Open Space Zone")]),
                lambda: lq.search(columns=["zones"])):
        try: bad(); assert False, "should refuse"
        except QueryError as e: assert "T-35" in str(e)
    assert lq.inverse_query("Q1")["withheld"] is True and lq.inverse_query("Q4")["count"] == 1


@kapiti_only
def test_internal_mode_filters_overlay_classes_and_returns_provenance_per_block():
    lq = LandQuery(fixture(), "internal")
    r = lq.search(where=[dict(column="zones", op="has_class", value={"class": "General Residential Zone", "min_pct": 90})])
    assert [x["unit_id"] for x in r["rows"]] == [1] and r["rows"][0]["values"]["zones"] == {"General Residential Zone": 100.0}
    assert r["columns"]["ground_mean_m"]["kind"] == "derived"
    assert r["sources"]["dem_2025"]["by_block"] == {B1: dict(sha256="dem_20251", fetched="t1")}
    assert r["sources"]["dem_2025"]["licence_status"] == "dataset licence"


def test_area_and_value_filters():
    lq = LandQuery(fixture(), "internal")
    assert [x["unit_id"] for x in lq.search(bbox=[1765000, 5465000, 1766000, 5466000])["rows"]] == [1, 2]
    assert [x["unit_id"] for x in lq.search(where=[dict(column="area_m2", op=">=", value=800)])["rows"]] == [1, 2]
    assert lq.search(where=[dict(column="appellation", op="contains", value="DP 2")])["total"] == 1
    assert lq.search(limit=10_000)["count"] == 3


def test_injection_attempts_are_rejected():
    lq = LandQuery(fixture(), "internal")
    for cond in (dict(column='unit_id"; DROP TABLE units; --', op="=", value=1),
                 dict(column="zones", op="has_class", value='x"); DROP TABLE units; --'),
                 dict(column="unit_id", op="OR 1=1 --", value=1)):
        try: lq.search(where=[cond]); assert False, cond
        except QueryError: pass
    assert lq.search(where=[dict(column="appellation", op="=", value="x' OR '1'='1")])["total"] == 0  # values are parameters


def test_mcp_server_answers_over_stdio():
    import asyncio
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    d = fixture()
    params = StdioServerParameters(command=sys.executable, args=[os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")],
                                   env=dict(os.environ, LANDQ_RESULTS=d, LANDQ_AUDIENCE="public"))

    async def run():
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                names = {t.name for t in (await s.list_tools()).tools}
                assert names >= {"about", "columns", "parcel", "search", "query"}, names
                res = await s.call_tool("parcel", {"unit_id": 2})
                body = json.loads(res.content[0].text)
                assert body["rows"][0]["appellation"] == "Lot 2 DP 1" and "zones" in body["withheld"]
    asyncio.run(run())



def test_limits_stop_one_request_exhausting_the_server():
    lq = LandQuery(fixture(extra_rows=600), "internal")
    for bad in (dict(where=[dict(column="appellation", op="contains", value=str(i)) for i in range(21)]),
                dict(where=[dict(column="unit_id", op="in", value=list(range(600))), dict(column="unit_id", op="in", value=list(range(600)))]),
                dict(offset=10**19), dict(where=["not an object"]), dict(where=[dict(column="area_m2", op=">", value=[1, 2])])):
        try: lq.search(**bad); assert False, bad
        except QueryError: pass
    assert lq.search(columns=["area_m2"], limit=10_000)["count"] == 500 and lq.search(limit=10_000)["count"] == 100


def test_database_errors_become_plain_messages():
    lq = LandQuery(fixture(), "internal")
    try: lq.search(where=[dict(column="appellation", op="<", value=5)]); assert False
    except QueryError as e: assert "Lot" not in str(e)


@kapiti_only
def test_precomputed_query_is_judged_by_every_source_it_draws_on():
    lq = LandQuery(fixture(), "public")
    assert lq.inverse_query("W1")["withheld"] is True and "rows" not in lq.inverse_query("W1") and "sql" not in lq.inverse_query("W1")
    assert lq.inverse_query("Q4")["count"] == 1


def test_withheld_columns_are_not_described_in_public_mode():
    d = LandQuery(fixture(), "public").describe_columns()
    assert "meaning" not in d["zones"] and d["zones"]["served"] is False and "meaning" in d["ground_mean_m"]


def test_parcel_on_mirror_geometry_names_the_mirror_as_a_source():
    r = LandQuery(fixture(mirror=True), "internal").parcel(unit_id=3)
    assert r["rows"][0]["geometry_source"] == cat.COUNCIL.PARCELS_COPY and cat.COUNCIL.PARCELS_KEY in r["sources"]   # the council's own copy (twelfth review)


@kapiti_only
def test_column_metadata_matches_the_pipeline():
    m = cat.column_meta
    assert "obstruction" in m("wind_obstruction_pct")["meaning"] and "stormwater" not in m("ws_pipe_dia_mm")["meaning"]
    assert "JSON list" in m("ovl_heritage_places")["meaning"]
    for col in ("wind_obstruction_pct", "wind_rel_height_m", "roof_pitch_p50_deg", "roof_solar_rel_pct", "open_ground_m2"):
        assert "buildings_2021" in m(col)["sources"] and not m(col)["licence_cleared"], col
    for col in ("upslope_area_truncated", "flow_path_m", "lidar_coverage_pct", "catchment_area_max_m2", "wind_rel_height_m"):
        assert "district_flow" in m(col)["sources"], col
    assert m("ww_pipe_condition_grade")["fit"] == "use with caution"     # the weakest source counts, not the strongest
    assert m("gw_liquefaction")["fit"] == "not fit for parcel use"
    assert m("ww_mh_id")["kind"] == "published" and m("ww_mh_dist_m")["kind"] == "derived"
    assert m("lidar_epoch_offset_block_m")["licence_cleared"]          # LiDAR only, so the dz correction can be served (T-54)


def test_every_column_has_one_kind_and_public_mode_serves_only_cleared_sources():
    p = os.environ.get("LANDQ_RESULTS")
    if not p: print("SKIPPED: set LANDQ_RESULTS to check kinds and the public licence rule on the published columns"); return
    lq = LandQuery(p, "public")
    assert {cat.column_meta(c)["kind"] for c in lq.all_columns} <= {"published", "derived", "modelled"}
    for c in lq.columns:
        assert all(cat.SOURCES[k]["licence_cleared"] for k in cat.column_meta(c)["sources"]), c
    for c in lq.columns:  # a served column's meaning should not name or describe a withheld column
        named = set(re.findall(r"`([a-z0-9_]+)`", cat.column_meta(c)["meaning"])) & set(lq.withheld)
        assert not named, (c, named)


def test_title_references_are_not_served_publicly():
    import catalogue
    assert "titles" in catalogue.PUBLIC_EXCLUDE
    p = os.environ.get("LANDQ_RESULTS")
    if not p: print("SKIPPED: set LANDQ_RESULTS to check titles on the published columns"); return
    lq = LandQuery(p, "public")
    assert "titles" in lq.withheld and "title_types" in lq.withheld and "title_count" in lq.columns
    try: lq.search(where=[dict(column="titles", op="contains", value="WN")]); assert False
    except QueryError as e: assert "T-55" in str(e)
    try: lq.search(where=[dict(column="title_types", op="contains", value="Life Estate")]); assert False
    except QueryError as e: assert "T-67" in str(e)
    assert "title_types" in LandQuery(p, "internal").columns


@kapiti_only
def test_whole_number_columns_are_served_as_integers():
    p = os.environ.get("LANDQ_RESULTS")
    if not p: print("SKIPPED: set LANDQ_RESULTS to check whole-number columns"); return
    r = LandQuery(p, "public").search(where=[dict(column="ww_pipe_year", op="not_null")], columns=["ww_pipe_year", "ww_pipe_condition_grade"], limit=5)
    assert all(isinstance(x["values"]["ww_pipe_year"], int) for x in r["rows"]), r["rows"][0]


@kapiti_only
def test_t59_service_limits_and_sources():
    lq = LandQuery(fixture(extra_rows=600), "internal")
    for bad in (dict(bbox=[0, 0, 1e9, 1e9]), dict(where=[dict(column="zones", op="has_class", value={"class": "A", "min_pct": "x"})])):
        try: lq.search(**bad); assert False, bad
        except QueryError: pass
    import landquery
    many = ["area_m2", "ground_mean_m", "zones", "bbox_xmin", "bbox_ymin", "bbox_xmax", "bbox_ymax", "geometry_source"]
    saved, landquery.WIDE_COLUMNS = landquery.WIDE_COLUMNS, 5        # the fixture has fewer than 20 distinct columns
    try: assert lq.search(columns=many, limit=10_000)["count"] == 100  # listing many distinct columns does not lift the cap
    finally: landquery.WIDE_COLUMNS = saved
    import threading
    out = []
    ts = [threading.Thread(target=lambda: out.append(lq.search(columns=["area_m2"], limit=50)["count"])) for _ in range(8)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert out == [50] * 8                                            # concurrent requests do not interrupt each other
    errs = []
    def mixed():
        try: lq.about(); lq.search(columns=["area_m2"], limit=5)
        except Exception as e: errs.append(e)
    ts = [threading.Thread(target=mixed) for _ in range(12)]; [t.start() for t in ts]; [t.join() for t in ts]
    assert not errs, errs[:2]                                         # about() runs under the lock too (T-62)
    m = cat.column_meta
    for col in ("ground_min_m", "slope_p90_deg", "dz_2021_2025_mean_m", "lidar_cells"):
        assert "sea_mask" in m(col)["sources"] and m(col)["fit"] == "fit", col
    for col in ("winter_sun_hours_open_mean", "horizon_mean_deg", "sky_view_pct"):
        assert "buildings_2021" in m(col)["sources"] and not m(col)["licence_cleared"], col
    assert "ws_pipe" in m("ws_pipe_dia_mm")["sources"]


def test_title_references_in_a_precomputed_query_withhold_it():
    d = fixture()
    iq = json.load(open(os.path.join(d, "inverse_queries.json")))
    iq["queries"].append(dict(id="T1", name="n", question="q", sql="s", count=1, provenance={"parcels": dict(url="u")},
                              rows=[dict(unit_id=1, titles="WN1/1", sources={})]))
    json.dump(iq, open(os.path.join(d, "inverse_queries.json"), "w"))
    assert LandQuery(d, "public").inverse_query("T1")["withheld"] is True


def test_a_precomputed_query_ordered_or_filtered_on_a_withheld_column_is_withheld():
    # the rows' order could reveal title types even if the column is not returned (sixth review, T-70)
    d = fixture()
    iq = json.load(open(os.path.join(d, "inverse_queries.json")))
    iq["queries"].append(dict(id="T2", name="n", question="q", sql="SELECT unit_id FROM units ORDER BY (title_types = 'Life Estate') DESC",
                              count=1, provenance={"parcels": dict(url="u")}, rows=[dict(unit_id=1, sources={})]))
    iq["queries"].append(dict(id="T3", name="n", question="q", sql="SELECT unit_id FROM units ORDER BY title_count",
                              count=1, provenance={"parcels": dict(url="u")}, rows=[dict(unit_id=1, sources={})]))
    json.dump(iq, open(os.path.join(d, "inverse_queries.json"), "w"))
    lq = LandQuery(d, "public")
    assert lq.inverse_query("T2")["withheld"] is True
    assert lq.inverse_query("T3").get("withheld") is not True
    b = lq.about()["boundary"]
    assert "1,000 m2" in b and "representative point" in b and "unmapped_structure_m2" in b
    if cat.COUNCIL.NAME == "kapiti": assert "buildings_coverage_pct" in b and "railway" in b and "miss some houses" in b
    else: assert "Plimmerton Farm" in b and "Three waters are not included" in b and "Kāpiti" not in b + lq.about()["licence_note"]
    assert "withheld" in lq.about()["empty_values"] and "not mapped" in lq.about()["empty_values"]
    assert "cover only its flood models" in lq.about()["empty_values"] or "Horokiri" in lq.about()["empty_values"]
    iq = json.load(open(os.path.join(d, "inverse_queries.json")))
    iq["queries"].append(dict(id="T4", name="n", question="q", sql="SELECT unit_id FROM units ORDER BY titles_n",  # not a withheld name
                              count=1, provenance={"parcels": dict(url="u")}, rows=[dict(unit_id=1, sources={})]))
    json.dump(iq, open(os.path.join(d, "inverse_queries.json"), "w"))
    assert LandQuery(d, "public").inverse_query("T4").get("withheld") is not True


def test_published_building_values_are_empty_where_the_outlines_do_not_cover_the_parcel():
    # a publishing check (eighth review, T-76): the rule is applied in the compiler, so test it on the results
    p = os.environ.get("LANDQ_RESULTS")
    if not p: print("SKIPPED: set LANDQ_RESULTS to check building columns on the published results"); return
    import duckdb, sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
    import overlays as ov
    f = os.path.join(p, "units.parquet")
    bcols = [cat.COUNCIL.RENAME_COLUMNS.get(c, c) for c in ov.BUILDING_COLUMNS]   # the council's names (T-87)
    bad = duckdb.sql(f"SELECT count(*) FROM '{f}' WHERE buildings_coverage_pct IS NULL OR ((buildings_coverage_pct < 99 OR coverage_pct < 99"
                     ") AND NOT ("
                     + " AND ".join(f"{c} IS NULL" for c in bcols) + "))").fetchall()[0][0]
    assert bad == 0, f"{bad} parcels have building values where the outlines do not cover them"
    have = set(duckdb.sql(f"DESCRIBE SELECT * FROM '{f}'").df()["column_name"])
    zero = [c for c in ("rbl_in_parcel_n", "ww_pipe_condition_grade") if c in have]
    if zero: assert duckdb.sql(f"SELECT count(*) FROM '{f}' WHERE " + " OR ".join(f"{c} = 0" for c in zero)).fetchall()[0][0] == 0
    flow = [c for c in ov.LIDAR_FLOW_COLUMNS if c in set(duckdb.sql(f"DESCRIBE SELECT * FROM '{f}'").df()["column_name"])]
    assert duckdb.sql(f"SELECT count(*) FROM '{f}' WHERE (lidar_coverage_pct IS NULL OR lidar_coverage_pct < 99) AND NOT ("
                      + " AND ".join(f"{c} IS NULL" for c in flow) + ")").fetchall()[0][0] == 0, "flow values under 99% LiDAR (T-81)"


def test_results_from_another_council_are_refused():
    d = fixture()
    other = "pcc_parcels" if cat.COUNCIL.NAME == "kapiti" else "kcdc_parcels"
    pr = json.load(open(os.path.join(d, "provenance.json"))); pr[other] = pr.pop(cat.COUNCIL.PARCELS_KEY)
    json.dump(pr, open(os.path.join(d, "provenance.json"), "w"))
    try: LandQuery(d, "public"); assert False, "another council's results must be refused"
    except RuntimeError as e: assert "another council" in str(e)
    import subprocess   # and Porirua's catalogue gives its own sources for its own columns
    out = subprocess.run([sys.executable, "-c", "import catalogue as c; print(c.column_sources('buildings_coverage_pct'), c.column_sources('building_m2'))"],
                         cwd=os.path.dirname(os.path.abspath(__file__)), env=dict(os.environ, COUNCIL="porirua"), capture_output=True, text=True).stdout
    assert "district_outline" in out and "pcc_buildings" in out and "buildings_capture_area" not in out, out


def test_pending_columns_may_be_missing_only_from_finished_results():
    have = [pat.pattern[1:-1] for pat, _, _ in cat._COLUMNS if "\\w" not in pat.pattern and pat.pattern[1:-1] not in cat.PENDING_COLUMNS]
    assert cat.missing_columns(have, "Run 1 ... (row rules only, finish.py)") == []
    defined = {p.pattern[1:-1] for p, _, _ in cat._COLUMNS}
    assert cat.missing_columns(have, "Run 1 merged at commit x") == sorted(c for c in cat.PENDING_COLUMNS if c in defined)
    assert cat.missing_columns([c for c in have if c != "flow_path_m"], "finish.py") == ["flow_path_m"]


def test_porirua_register_and_columns_read_from_sources_md():
    src, cols = cat.load(council="porirua")
    assert src["dem_2023"]["licence_cleared"] and src["pcc_parcels"]["licence_cleared"]
    assert not src["zones"]["licence_cleared"] and not src["pdp_tsunami_100yr"]["licence_cleared"]   # PCC portal statement: ◐
    assert "ww_node" not in src and "dem_2025" not in src and "titles" in src
    meaning = {}
    for p, _, m in cols: meaning.setdefault(p.pattern, m)   # the first row for a column is the one used
    assert "PCC" in meaning["^building_m2$"] and "2023" in meaning["^ground_mean_m$"]
    first = [p.pattern for p, _, _ in cols]
    assert first.index("^ground_mean_m$") < len(first) - 1    # Porirua's row comes first, so it wins


def test_every_column_defined_in_sources_md_is_published():
    p = os.environ.get("LANDQ_RESULTS")
    if not p: print("SKIPPED: set LANDQ_RESULTS to check that no defined column has gone missing"); return
    have = LandQuery(p, "internal").all_columns
    run = open(os.path.join(p, "RUN.txt")).read() if os.path.exists(os.path.join(p, "RUN.txt")) else ""
    missing = cat.missing_columns(have, run)
    assert not missing, f"defined in SOURCES.md but not in the results: {missing}"


def national_index_dir():
    """A two-parcel national index built by the real tile code (index.parquet, provenance.json): its folder."""
    import pandas as pd
    from shapely.geometry import box
    sys.path.insert(0, os.path.join(cat.ROOT, "pipeline"))
    import test_national as TN
    rows = TN.run_tile({"parcels": [(box(0, 0, 20, 30), dict(id=7, parcel_intent="DCDB", appellation="Lot 1 DP 1", titles="T1")),
                                    (box(500, 500, 540, 540), dict(id=8, parcel_intent="DCDB", appellation="Lot 2 DP 1", titles="T2"))]})
    d = tempfile.mkdtemp()
    pd.DataFrame(list(rows.values())).assign(titles="T1").to_parquet(os.path.join(d, "index.parquet"))
    json.dump(dict(tiles=[dict(tile=[0.0, 0.0, 40000.0, 40000.0], parcels=dict(url="https://example/parcels", fetched="2026-11-16", features=2))],
                   built="2026-11-16", commit="abc"), open(os.path.join(d, "provenance.json"), "w"))
    return d


def area_dir(areas, areas_meta=None):
    """pipeline/areas.py's output for national_index_dir: parcel_areas.parquet from these rows (made-up codes and
    names) and its areas.json (with areas_meta added)."""
    import pandas as pd
    a = tempfile.mkdtemp()
    pd.DataFrame(areas).to_parquet(os.path.join(a, "parcel_areas.parquet"))
    json.dump(dict(meshblocks=dict(url="https://datafinder.stats.govt.nz/layer/111225/", licence="Stats NZ, CC BY 4.0",
                                   sha256="mbsha", fetched="2026-12-03", count=3),
                   nzdep=dict(title="NZDep2023 Index of Deprivation", publisher="University of Otago", licence="CC BY 4.0",
                              citation="Atkinson J et al. (2026)", file="nzdep.txt", level="meshblock", areas=3),
                   **(areas_meta or {})),
              open(os.path.join(a, "areas.json"), "w"))
    return a


def national_fixture(areas=None, areas_meta=None):
    """national_index_dir prepared for the service: its results folder. areas: rows for parcel_areas.parquet,
    prepared in with its areas.json (area_dir)."""
    from prepare_national import prepare
    d, out = national_index_dir(), tempfile.mkdtemp()
    prepare(d, out, area_dir(areas, areas_meta) if areas is not None else None)
    return out


AREA_ROWS = dict(parcel_id=[7, 99], mb2023=["0000001", "0000002"], sa2_2023=["100100", "100200"], sa2_name=["Testvale North", "Elsewhere"],
                 urban_rural_name=["Testtown", "Other rural Test"], nzdep_decile=[9, 2], placed_by=["inside", "inside"], ta_name=["A", "B"])


def test_the_parcel_answer_gives_its_area_in_plain_words_with_source_and_licence():
    """T-132 step 2b: prepared with the area files, the service serves the area columns, and each parcel row carries
    `area` (SA2, town, district, NZDep2023 decile and what it means, credit); the sources say where they come from and
    under which licence. Parcel 8 is missing from the area files: its columns are empty and it has no `area`."""
    try: out = national_fixture(AREA_ROWS)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import area_text
    q = LandQuery(out, "public")
    assert set(area_text.AREA_COLS) <= set(q.columns) and not q.withheld   # cleared: both sources CC BY 4.0
    r = q.parcel(7)
    row = r["rows"][0]
    assert row["values"]["sa2_name"] == "Testvale North" and row["values"]["nzdep_decile"] == 9
    a = row["area"]
    assert (a["sa2"], a["town"], a["nzdep_decile"]) == ("Testvale North", "Testtown", 9)
    assert a["district"] == row["values"]["territorial_authority"]
    assert a["nzdep_meaning"] == area_text.nzdep_meaning(9) and "Decile 9 of 10 (1 least, 10 most deprived)" in a["nzdep_meaning"]
    assert a["licence"] == "CC BY 4.0" and "Stats NZ" in a["credit"] and "University of Otago" in a["credit"]
    assert a["sources"] == ["meshblocks", "nzdep"]
    for k in ("meshblocks", "nzdep"):
        s = r["sources"][k]
        assert s["licence_status"] == "dataset licence" and "CC BY 4.0" in s["licence"], s
        assert s["by_block"]["0_0"], s
    assert r["sources"]["meshblocks"]["by_block"]["0_0"]["sha256"] == "mbsha"
    assert r["columns"]["nzdep_decile"]["sources"] == ["parcels", "meshblocks", "nzdep"]
    assert "University of Otago" in q.about()["licence_note"] and "Stats NZ" in q.about()["licence_note"]
    assert "NZDep2023" in q.about()["dataset"]
    r8 = q.parcel(8)["rows"][0]
    assert r8["values"]["sa2_name"] is None and r8["values"]["nzdep_decile"] is None and "area" not in r8
    # a parcel asked for with only some columns: the summary from those, never values it was not asked for
    a = q.parcel(7, columns=["nzdep_decile"])["rows"][0]["area"]
    assert a["nzdep_decile"] == 9 and a["sa2"] is None and a["district"] is None
    assert "area" not in q.parcel(7, columns=["area_m2"])["rows"][0]
    # the area columns can be searched on like any other, except the decile
    assert q.search(bbox=[0, 0, 600, 600], where=[dict(column="sa2_name", op="=", value="Testvale North")])["total"] == 1   # the decile itself is never a condition (finding 6)


def with_area_stats(a):
    """pipeline/area_stats.py's files, for pipeline/test_area_stats.py's stand-in ladder and tables, in the areas folder
    a (SA2 100100, parcel 7's, is "Alpha" there: 120 employees, 36 new dwellings)."""
    sys.path.insert(0, os.path.join(cat.ROOT, "pipeline"))
    import test_area_stats as TS, area_stats as AS
    mb = tempfile.mkdtemp(); TS.mbs().to_parquet(os.path.join(mb, "meshblocks.parquet"))
    AS.build(mb, TS.write(mb, "geographic-units-t.csv", TS.business_rows()),
             TS.write(mb, "New dwellings consented by 2023 statistical area 2 (Monthly).csv", TS.dwelling_rows()), a)
    return a


def test_the_parcel_answer_gives_its_sa2_jobs_and_new_dwellings_with_each_credit_once():
    """T-139: with pipeline/area_stats.py's files in the areas folder, prepare writes OUT/area_stats.json and the
    `business` and `dwellings` provenance; a parcel's `area` has its SA2's jobs (Stats NZ's figure, period, the five
    years before, top industries, rounded) and new dwellings (two 12-month periods by kind, per 1,000 dwellings not
    given), each shown source's credit once (stats_credits), not per figure."""
    try:
        from prepare_national import prepare
        d, out = national_index_dir(), tempfile.mkdtemp()
        a = with_area_stats(area_dir(AREA_ROWS))
        prepare(d, out, a)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import area_text
    q = LandQuery(out, "public")
    r = q.parcel(7); area = r["rows"][0]["area"]
    j, w = area["jobs"], area["new_dwellings"]
    assert (j["period"], j["employees"], j["business_units"], j["before"]) == ("February 2026", 120, 30, dict(period="February 2021", employees=100, business_units=30))
    assert j["top_industries"][0] == dict(industry="Retail trade", employees=60, share_pct=50.0) and j["rounded"] is True
    assert j["basis"] == "Stats NZ's figure for this area" and "120 employees in 30 business units (February 2026)" in j["text"]
    assert (w["period"], w["total"], w["houses"], w["apartments"], w["per_1000_dwellings"]) == ("November 2025 to October 2026", 36, 24, 12, None)
    assert w["before"]["period"] == "November 2024 to October 2025" and w["before"]["total"] == 24
    assert area["sources"] == ["meshblocks", "nzdep", "business", "dwellings"]
    assert set(area["stats_credits"]) == {"business", "dwellings"}
    assert "Source: Stats NZ" in area["stats_credits"]["business"] and "At February 2026" in area["stats_credits"]["business"]
    assert "Per 1,000 dwellings is not given" in area["stats_credits"]["dwellings"]
    assert json.dumps(r).count("Source: Stats NZ, New Zealand business demography") == 1   # once per answer
    prov = json.load(open(os.path.join(out, "provenance.json")))
    assert prov["business"]["by_block"]["0_0"]["sha256"] and "CC BY 4.0" in prov["business"]["licence"] and prov["dwellings"]["period"].startswith("November 2025")
    assert "Stats NZ business demography" in q.about()["dataset"] and "new dwellings consented" in q.about()["dataset"]
    # parcel 99's SA2 (100200) has jobs but its parcel is not in the index; asked without sa2_2023: no figures, no credit
    a2 = q.parcel(7, columns=["sa2_name"])["rows"][0]["area"]
    assert a2["jobs"] is None and a2["new_dwellings"] is None and a2["stats_credits"] == {} and a2["sources"] == ["meshblocks"]
    assert area == area_text.area_summary(r["rows"][0]["values"], q.area_stats)
    # prepared again without them: the old OUT/area_stats.json goes, and parcels' area has no jobs keys
    os.remove(os.path.join(a, "area_stats.json")); prepare(d, out, a)
    assert not os.path.exists(os.path.join(out, "area_stats.json")) and "jobs" not in LandQuery(out, "public").parcel(7)["rows"][0]["area"]


def test_the_free_build_cuts_the_sa2_table_into_small_files_with_the_credits_in_meta():
    """T-139: build_cells.py writes area_stats/<SA2 code % files>.json (together exactly prepare's SA2 table) and
    meta.json's area_stats (the credits once, the file count); none of it without the area stats."""
    try:
        from prepare_national import prepare
        d, out = national_index_dir(), tempfile.mkdtemp()
        prepare(d, out, with_area_stats(area_dir(AREA_ROWS)))
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import contextlib, io
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "free")); import build_cells
    for with_stats in (True, False):
        if not with_stats: os.remove(os.path.join(out, "area_stats.json"))
        cells = tempfile.mkdtemp()
        with contextlib.redirect_stdout(io.StringIO()): build_cells.main(out, cells)
        meta = json.load(open(os.path.join(cells, "meta.json")))
        if with_stats:
            table = json.load(open(os.path.join(out, "area_stats.json")))
            got = {}
            for f in os.listdir(os.path.join(cells, "area_stats")):
                part = json.load(open(os.path.join(cells, "area_stats", f)))
                assert all(int(c) % build_cells.AREA_STATS_FILES == int(f[:-5]) for c in part)
                got.update(part)
            assert got == table["sa2"] and meta["area_stats"] == dict(credits=table["credits"], files=build_cells.AREA_STATS_FILES)
        else:
            assert meta["area_stats"] is None and not os.path.exists(os.path.join(cells, "area_stats"))


def test_the_free_publish_notices_new_area_stats():
    """T-139: a new Stats NZ release (area_stats.py build into the areas folder) or a change to its wording code
    republishes the free service."""
    sh = open(os.path.join(cat.ROOT, "service", "free", "publish_free_if_changed.sh")).read()
    assert '"$AREAS_DIR/area_stats.parquet" "$AREAS_DIR/area_stats.json"' in sh and "pipeline/area_stats.py SOURCES.md)" in sh


def test_area_stats_files_that_do_not_match_stop_the_preparation():
    try:
        from prepare_national import prepare
        import pandas as pd
        d, out = national_index_dir(), tempfile.mkdtemp()
        a = with_area_stats(area_dir(AREA_ROWS))
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    pd.read_parquet(os.path.join(a, "area_stats.parquet")).head(2).to_parquet(os.path.join(a, "area_stats.parquet"))
    try: prepare(d, out, a); assert False, "area stats files area_stats.json does not describe must stop"
    except SystemExit as e: assert "not the file area_stats.json describes" in str(e)
    assert not os.path.exists(os.path.join(out, "units.parquet"))   # stopped before writing anything


def test_without_the_area_files_the_parcel_answer_has_no_area():
    try: out = national_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    q = LandQuery(out, "public")
    assert "nzdep_decile" not in q.all_columns and "area" not in q.parcel(7)["rows"][0]
    assert "meshblocks" not in q.parcel(7)["sources"] and "University of Otago" not in q.about()["licence_note"]


def test_area_files_built_without_nzdep_give_names_and_no_decile():
    rows = {k: v for k, v in AREA_ROWS.items() if k != "nzdep_decile"}
    try: out = national_fixture(rows)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    a = LandQuery(out, "public").parcel(7)["rows"][0]["area"]
    assert a["sa2"] == "Testvale North" and a["nzdep_decile"] is None and a["nzdep_meaning"] is None and a["sources"] == ["meshblocks"]


def test_the_free_worker_gives_the_same_area_summary():
    """free/test_area_worker.py (node, hand-made assets): run here too, so the national build's check covers it."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "free"))
    import test_area_worker as W
    for name, f in list(vars(W).items()):
        if name.startswith("test_"): f()


def test_area_files_naming_a_parcel_twice_are_refused():
    rows = {k: v + v[:1] for k, v in AREA_ROWS.items()}
    try: national_fixture(rows); assert False, "a parcel twice in the area files must stop the preparation"
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e)
    except SystemExit as e: assert "twice" in str(e)


def test_the_decile_is_shown_but_never_a_search_condition():
    """T-132 review finding 6 (4 Dec): searching by nzdep_decile would list addresses by how deprived their
    neighbourhood is. It stays in each parcel's answer; as a condition it is refused, in both audiences."""
    try: out = national_fixture(AREA_ROWS)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    for audience in ("public", "internal"):
        lq = LandQuery(out, audience)
        assert lq.parcel(7)["rows"][0]["area"]["nzdep_decile"] is not None
        for cond in (dict(column="nzdep_decile", op="=", value=9), dict(column="nzdep_decile", op="not_null")):
            try: lq.search(where=[cond]); assert False, f"{cond} must be refused"
            except QueryError as e: assert "cannot be a search condition" in str(e)


def test_a_search_neither_returns_the_decile_nor_filters_by_meshblock():
    """Free-service review 5 Dec, finding 4: a page of a search's rows is the same list as a decile filter, sorted by the
    caller; and a meshblock has one decile, so its code is one too. `parcel` still shows the decile."""
    try: out = national_fixture(AREA_ROWS)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    lq = LandQuery(out, "public")
    assert lq.parcel(7)["rows"][0]["values"]["nzdep_decile"] == 9
    assert all("nzdep_decile" not in r["values"] for r in lq.search(bbox=[0, 0, 1000, 1000])["rows"])
    assert lq.search(bbox=[0, 0, 1000, 1000], columns=[])["rows"] and "nzdep_decile" not in lq.search(columns=[])["rows"][0]["values"]
    for kw in (dict(columns=["nzdep_decile"]), dict(columns=["area_m2", "nzdep_decile"]),
               dict(where=[dict(column="mb2023", op="=", value="0000001")]), dict(where=[dict(column="mb2023", op="in", value=["0000001"])])):
        try: lq.search(**kw); assert False, f"{kw} must be refused"
        except QueryError as e: assert "never in a search" in str(e) or "cannot be a search condition" in str(e), e
    assert lq.search(where=[dict(column="sa2_name", op="=", value="Testvale North")])["total"] == 1   # SA2: many deciles, fine


def test_a_condition_value_of_another_kind_is_refused():
    """Re-review 5 Dec: DuckDB read '7' as 7 where the free Worker found nothing; both now refuse it, in `in` too."""
    try: out = national_fixture(AREA_ROWS)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    lq = LandQuery(out, "public")
    for cond in (dict(column="unit_id", op="=", value="7"), dict(column="appellation", op="in", value=["Lot 1 DP 1", 5]),
                 dict(column="area_m2", op=">", value=True)):
        try: lq.search(where=[cond]); assert False, cond
        except QueryError as e: assert "holds" in str(e) and "values: compare it with" in str(e), e
    assert lq.search(where=[dict(column="unit_id", op="=", value=7)])["total"] == 1
    assert lq.parcel(7)["rows"][0]["values"]["mb2023"] == "0000001"          # the parcel tool shows the meshblock
    assert "mb2023" not in lq.search(where=[dict(column="unit_id", op="=", value=7)])["rows"][0]["values"]


def test_contains_is_for_text_columns_only():
    """Free-service review 5 Dec: DuckDB reads 3.0 where the free Worker would read 3; contains on a number is refused."""
    try: out = national_fixture(AREA_ROWS)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    lq = LandQuery(out, "public")
    try: lq.search(where=[dict(column="area_m2", op="contains", value=".")]); assert False
    except QueryError as e: assert "for text columns" in str(e)
    assert lq.search(where=[dict(column="appellation", op="contains", value="lot 1")])["total"] == 1
    assert "not advice" in lq.about()["caution"] and "github.com/sidnetski-org/land-query" in lq.about()["contact"]


def test_area_files_from_another_build_of_the_index_are_refused():
    """Review 4 Dec: area files made from an older index were joined silently. areas.json now names its index build;
    another build stops the preparation, the same build passes, and the parcels the files lack are counted."""
    try:
        national_fixture(AREA_ROWS, dict(index_built="2026-11-03", index_commit="old"))
        assert False, "area files from another build must stop the preparation"
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    except SystemExit as e: assert "rebuild them" in str(e) and "2026-11-03" in str(e)
    out = national_fixture(AREA_ROWS, dict(index_built="2026-11-16", index_commit="abc"))   # the fixture's own build
    prov = json.load(open(os.path.join(out, "provenance.json")))
    assert prov["meshblocks"]["index"] == dict(built="2026-11-16", commit="abc", parcels_lacking=1)   # parcel 8
    assert LandQuery(out, "public").parcel(7)["rows"][0]["area"]["sa2"] == "Testvale North"


def test_the_national_index_is_served_with_its_own_sources_and_columns():
    """T-102: prepare_national.py turns a national build into results the service reads; every column the build makes is
    described in SOURCES.md and title references never reach it."""
    try: out = national_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages (the national build runs it):", e); return
    for audience in ("public", "internal"):
        q = LandQuery(out, audience)
        assert q.national and not [c for c, m in q.meta.items() if m is None]   # every column described
        assert not {"titles", "title_types", "geometry_wkb", "parcel_id"} & set(q.all_columns)
    q = LandQuery(out, "public")
    assert not q.withheld and {"water_pct", "coast_distance_m", "territorial_authority"} <= set(q.columns)   # T-104
    r = q.parcel(7)
    assert r["total"] == 1 and r["rows"][0]["block_id"] == "0_0" and r["sources"]["parcels"]["by_block"]["0_0"]["features"] == 2
    assert q.search(bbox=[490, 490, 600, 600])["total"] == 1
    assert q.search(where=[dict(column="water_pct", op=">=", value=0)])["total"] == 2
    assert "New Zealand" in q.about()["dataset"]


def test_the_hosted_service_limits_each_address_and_answers_only_its_own_host_names():
    """T-26: over HTTP, at most LANDQ_RATE requests a minute per address (429 after), /health for the host, and a request
    naming another host is refused (DNS rebinding)."""
    import asyncio, importlib
    try: out = national_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    os.environ.update(LANDQ_RESULTS=out, LANDQ_RATE="3", LANDQ_ALLOWED_HOSTS="lq.example")
    import server; importlib.reload(server)
    app = server.http_app()
    body = json.dumps(dict(jsonrpc="2.0", id=1, method="tools/list")).encode()
    async def call(path="/mcp", host="lq.example", ip="1.2.3.4"):
        sent = []
        scope = dict(type="http", method="POST" if path == "/mcp" else "GET", path=path, raw_path=path.encode(), query_string=b"",
                     root_path="", scheme="http", http_version="1.1", client=(ip, 5000), server=("lq.example", 80),
                     headers=[(b"host", host.encode()), (b"content-type", b"application/json"), (b"accept", b"application/json, text/event-stream"),
                              (b"content-length", str(len(body)).encode())])
        msgs = [dict(type="http.request", body=body, more_body=False)]
        async def receive(): return msgs.pop(0) if msgs else dict(type="http.disconnect")
        async def send(m): sent.append(m)
        await app(scope, receive, send)
        return next(m["status"] for m in sent if m["type"] == "http.response.start"), b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    async def run():
        async with server.mcp.session_manager.run():   # what the app's lifespan does when a host starts it
            out = [await call("/health"), await call(), await call(host="evil.example", ip="5.6.7.8")]
            out.append([(await call())[0] for _ in range(3)])
            out.append(await call(ip="9.9.9.9"))
            return out
    health, ok, evil, three, other = asyncio.run(run())
    assert health == (200, b"ok")
    assert ok[0] == 200 and b"search" in ok[1], ok
    assert evil[0] in (400, 403, 421), evil                       # another host name: refused
    assert three == [200, 200, 429], three                        # 3 a minute from one address
    assert other[0] == 200                                        # another address is not held back




def test_the_service_review_fixes_hold():
    """Service review (16 Nov): a request waiting too long for the database is told it is busy; a search's count and
    rows share one deadline; bad arguments get a clear message; the national sources and attribution come from what
    the build recorded; behind a proxy the address is the one the proxy added; old addresses are dropped first."""
    import asyncio, threading, landquery as LQm
    try: out = national_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    q = LandQuery(out, "public")
    # busy: the database held by another request for longer than the wait
    keep = LQm.QUERY_SECONDS; LQm.QUERY_SECONDS = 0.2
    try:
        q._lock.acquire()
        try: q.search(bbox=[0, 0, 100, 100]); assert False
        except QueryError as e: assert "busy" in str(e)
        finally: q._lock.release()
        calls = []
        real = q._run_all
        q._run_all = lambda st: (calls.append(len(st)), real(st))[1]
        q.search(bbox=[0, 0, 100, 100]); assert calls == [2]                  # count and rows: one call, one deadline
    finally: LQm.QUERY_SECONDS = keep
    for bad in ([dict(column="unit_id", op=["="], value=1)], [dict(column="unit_id", op="=", value=None)],
                [dict(column=["unit_id"], op="=", value=1)], [dict(column="area_m2", op=">", value=float("nan"))]):
        try: q.search(where=bad); assert False, bad
        except QueryError: pass
    for bad in (dict(bbox=[True, True, True, True]), dict(columns="area_m2"), dict(limit=float("inf"))):
        try: q.search(**bad); assert False, bad
        except QueryError: pass
    try: q.parcel(unit_id="abc"); assert False
    except QueryError: pass
    # sources and attribution: only those recorded (this fixture records parcels only)
    assert q.dataset_sources() == "LINZ parcels" and "Stats NZ" not in q.licence_note()
    q.prov["districts"] = {"by_block": {}}; assert "Stats NZ" in q.dataset_sources() and "Stats NZ" in q.licence_note()
    # the rate limiter behind a proxy, and its memory of addresses
    import server
    seen = []
    async def app(scope, receive, send): seen.append(1); await server.RateLimit._send(send, 200, b"ok")
    rl = server.RateLimit(app, per_minute=2, trust_proxy=True)
    def call(xff):
        sent = []
        async def send(m): sent.append(m)
        asyncio.run(rl(dict(type="http", path="/mcp", headers=[(b"x-forwarded-for", xff.encode())], client=("10.0.0.1", 1)), None, send))
        return sent[0]["status"]
    assert [call(f"9.9.9.{i}, 1.2.3.4") for i in range(3)] == [200, 200, 429]   # the caller's own entries do not help
    rl.MAX_ADDRESSES = 3
    for i in range(5): call(f"5.5.5.{i}")
    assert len(rl.buckets) == 3 and "1.2.3.4" not in rl.buckets and "5.5.5.4" in rl.buckets


def test_behind_a_proxy_the_limit_reads_the_last_forwarded_for_line():
    """Review, 3 Dec: a caller can send its own X-Forwarded-For line ahead of the one the proxy adds or appends to; the
    limit read the first line, so a caller changing it each time was never limited."""
    import asyncio
    os.environ.setdefault("LANDQ_RESULTS", fixture())
    import server
    async def app(scope, receive, send): await server.RateLimit._send(send, 200, b"ok")
    rl = server.RateLimit(app, per_minute=2, trust_proxy=True)
    def call(own):
        sent = []
        async def send(m): sent.append(m)
        headers = [(b"x-forwarded-for", own.encode()), (b"x-forwarded-for", b"1.2.3.4")]   # the caller's line, then the proxy's
        asyncio.run(rl(dict(type="http", path="/mcp", headers=headers, client=("10.0.0.1", 1)), None, send))
        return sent[0]["status"]
    assert [call(f"9.9.9.{i}") for i in range(3)] == [200, 200, 429]
    assert list(rl.buckets) == ["1.2.3.4"]


@kapiti_only
def test_a_precomputed_query_returning_a_withheld_column_is_withheld_whatever_its_provenance_says():
    """Review, 3 Dec: the public check trusted the query's provenance, which the pipeline builds only from sources the run
    recorded, and looked only at the first row's columns. A withheld column in any row now withholds the query."""
    d = fixture()
    iq = json.load(open(os.path.join(d, "inverse_queries.json")))
    iq["queries"].append(dict(id="Z1", name="n", question="q", sql="s", count=2, provenance={"parcels": dict(url="u")},
                              rows=[dict(unit_id=1, sources={}), dict(unit_id=2, zones='{"Open Space Zone": 100.0}', sources={})]))
    json.dump(iq, open(os.path.join(d, "inverse_queries.json"), "w"))
    r = LandQuery(d, "public").inverse_query("Z1")
    assert r.get("withheld") is True and "rows" not in r, r
    assert LandQuery(d, "internal").inverse_query("Z1")["count"] == 2


def test_contains_looks_for_percent_and_underscore_as_text():
    """Review, 3 Dec: `contains` dropped % and _ from the text, so "_" matched every row and text holding either could
    never be found."""
    lq = LandQuery(fixture(), "internal")
    assert lq.search(where=[dict(column="appellation", op="contains", value="_")])["total"] == 0
    assert lq.search(where=[dict(column="appellation", op="contains", value="1%")])["total"] == 0
    assert lq.search(where=[dict(column="appellation", op="contains", value="\\")])["total"] == 0
    assert lq.search(where=[dict(column="appellation", op="contains", value="lot 1 dp")])["total"] == 1   # still case-blind


def test_has_class_refuses_a_minimum_that_is_not_finite():
    """Review, 3 Dec: min_pct "nan" or "inf" was taken and silently matched nothing."""
    lq = LandQuery(fixture(), "internal")
    for mn in ("nan", float("inf"), "-inf"):
        try: lq.search(where=[dict(column="zones", op="has_class", value={"class": "Open Space Zone", "min_pct": mn})]); assert False, mn
        except QueryError as e: assert "finite" in str(e)


def test_parcel_refuses_ids_that_are_not_whole_numbers():
    """Review, 3 Dec: int() made True and 1.5 into parcel 1, and returned it."""
    lq = LandQuery(fixture(), "internal")
    for bad in (True, 1.5, float("nan")):
        try: lq.parcel(unit_id=bad); assert False, bad
        except QueryError: pass
    assert lq.parcel(unit_id=1.0)["total"] == 1 and lq.parcel(unit_id="2")["total"] == 1


def test_ipv6_callers_are_limited_by_their_64():
    """Review follow-up, 3 Dec: one IPv6 host is usually given a /64 and can take a new address in it for each request,
    so the limit counted per address never held it. IPv4 stays per address."""
    import asyncio
    os.environ.setdefault("LANDQ_RESULTS", fixture())
    import server
    async def app(scope, receive, send): await server.RateLimit._send(send, 200, b"ok")
    rl = server.RateLimit(app, per_minute=2)
    def call(ip):
        sent = []
        async def send(m): sent.append(m)
        asyncio.run(rl(dict(type="http", path="/mcp", headers=[], client=(ip, 1)), None, send))
        return sent[0]["status"]
    assert [call(f"2001:db8:1:2::{i:x}") for i in range(1, 4)] == [200, 200, 429]   # one /64, new address each time
    assert call("2001:db8:1:3::1") == 200                                           # the next /64 is another caller
    assert [call(f"9.9.9.{i}") for i in range(3)] == [200, 200, 200]                 # IPv4: each address its own
    assert "2001:db8:1:2::/64" in rl.buckets and "9.9.9.0" in rl.buckets


def test_a_late_timer_does_not_interrupt_the_next_request():
    """Review follow-up, 3 Dec: the deadline timer could fire just as a request finished (cancel cannot stop a timer
    already running) and interrupt the next request's query, which then wrongly reported a timeout."""
    import threading, landquery as LQm
    timers, interrupts = [], []
    class Timer:   # holds the deadline callback so the test can fire it when it likes
        def __init__(self, seconds, fn): self.fn = fn; timers.append(self)
        def start(self): pass
        def cancel(self): pass
    class Result:
        description = [("n",)]
        def fetchall(self): return [(1,)]
    class DB:
        def execute(self, sql, params): return Result()
        def interrupt(self): interrupts.append(1)
    lq = LandQuery.__new__(LandQuery); lq._lock, lq.db = threading.Lock(), DB()
    keep = LQm.threading.Timer; LQm.threading.Timer = Timer
    try:
        assert lq._run("SELECT 1", []) == [(1,)]
        timers[-1].fn()                                  # fires after the request has let the database go
        assert interrupts == [], "a finished request's timer interrupted the database"
        DB.execute = lambda self, sql, params: (timers[-1].fn(), Result())[1]   # fires while the request holds it
        lq._run("SELECT 1", [])
        assert interrupts == [1]
    finally: LQm.threading.Timer = keep


def test_unexpected_errors_reach_the_caller_as_a_plain_message():
    """Review follow-up, 3 Dec: an exception other than a bad request (a bug, a missing file) reached the caller with
    its text, which can name paths and internals; it is now a plain message, with the detail in the server's log."""
    import logging
    os.environ.setdefault("LANDQ_RESULTS", fixture())
    import server
    logged = []
    class Catch(logging.Handler):
        def emit(self, record): logged.append(record)
    h = Catch(); logging.getLogger("land-query").addHandler(h)
    def broken(): raise RuntimeError("secret detail /srv/results/units.parquet")
    try: out = server._call(broken)
    finally: logging.getLogger("land-query").removeHandler(h)
    assert set(out) == {"error"} and "secret" not in out["error"] and "parquet" not in out["error"]
    assert any(r.exc_info and "secret detail" in str(r.exc_info[1]) for r in logged)
    assert server._call(lambda: 1 / 0)["error"] == out["error"]


def test_precomputed_queries_file_is_closed():
    """Review follow-up, 3 Dec: inverse_query left inverse_queries.json open (closed only when collected)."""
    import landquery as LQm
    d = tempfile.mkdtemp()
    with open(os.path.join(d, "inverse_queries.json"), "w") as fh:
        json.dump(dict(queries=[dict(id="Q1", name="n", question="q", sql="s", count=0, provenance={}, rows=[])]), fh)
    lq = LandQuery.__new__(LandQuery)
    lq.dir, lq.audience, lq.sources, lq.withheld, lq.meta, lq.run = d, "internal", {}, [], {}, None
    opened = []
    def tracking_open(*a, **k): f = open(*a, **k); opened.append(f); return f
    LQm.open = tracking_open   # the module's name for open, ahead of the builtin
    try: assert lq.inverse_query("Q1")["count"] == 0
    finally: del LQm.open
    assert opened and all(f.closed for f in opened)


def test_area_files_are_taken_only_as_a_whole_set():
    """T-132 "Left" (5 Dec): the services pass the area files when present. Both files: joined. Neither: skipped, with a
    warning, only where the caller says --areas-if-present; given plainly, a folder without them is an error. One file
    alone (a set cut short) always stops the preparation."""
    import contextlib, io
    from prepare_national import area_files
    assert area_files(None) is None and area_files("", True) is None
    a = tempfile.mkdtemp()
    for if_present in (False, True):
        try: area_files(os.path.join(a, "nope"), False); assert False, "a missing folder given plainly must stop"
        except SystemExit as e: assert "parcel_areas.parquet, areas.json missing" in str(e)
    err = io.StringIO()
    with contextlib.redirect_stderr(err): assert area_files(a, if_present=True) is None
    assert "warning: no area files" in err.getvalue() and "without the area columns" in err.getvalue()
    for only in ("parcel_areas.parquet", "areas.json"):
        open(os.path.join(a, only), "w").write("x")
        for if_present in (False, True):
            try: area_files(a, if_present); assert False, f"{only} alone must stop the preparation"
            except SystemExit as e: assert "incomplete" in str(e) and "rebuild them" in str(e)
        os.remove(os.path.join(a, only))
    for n in ("parcel_areas.parquet", "areas.json"): open(os.path.join(a, n), "w").write("x")
    assert area_files(a) == a and area_files(a, True) == a


def test_the_decile_comes_through_the_publish_path_for_a_parcel_and_never_for_a_search():
    """T-132 "Left" (5 Dec): with the area files passed (prepare_national.py's command line, as the free service's
    publish runs it), the decile is in a parcel's answer only: not a search condition, not a search column, in no
    search row, in both audiences (finding 6 stays the owner's question; nothing here makes it searchable)."""
    import subprocess
    try: d, a = national_index_dir(), area_dir(AREA_ROWS)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    out = tempfile.mkdtemp()
    r = subprocess.run([sys.executable, os.path.join(cat.ROOT, "service", "prepare_national.py"), d, out, a, "--areas-if-present"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    import landquery
    assert {"nzdep_decile"} <= landquery.NOT_FILTERABLE and {"nzdep_decile"} <= landquery.PARCEL_ONLY
    for audience in ("public", "internal"):
        lq = LandQuery(out, audience)
        assert lq.parcel(7)["rows"][0]["values"]["nzdep_decile"] == 9 and lq.parcel(7)["rows"][0]["area"]["nzdep_decile"] == 9
        assert all("nzdep_decile" not in row["values"] for row in lq.search(bbox=[0, 0, 1000, 1000])["rows"])
        for kw in (dict(where=[dict(column="nzdep_decile", op=op, value=9)]) for op in ("=", ">=", "<", "in")):
            if kw["where"][0]["op"] == "in": kw["where"][0]["value"] = [9]
            try: lq.search(bbox=[0, 0, 1000, 1000], **kw); assert False, f"{kw} must be refused"
            except QueryError as e: assert "cannot be a search condition" in str(e)
        try: lq.search(bbox=[0, 0, 1000, 1000], columns=["nzdep_decile"]); assert False
        except QueryError as e: assert "never in a search" in str(e)


def test_prepare_on_the_command_line_stops_on_area_files_of_another_index_build():
    """Stale area files (areas.json names another build of the index) stop the preparation with a message and a
    non-zero exit, with or without --areas-if-present, and nothing is prepared."""
    import subprocess
    try: d, a = national_index_dir(), area_dir(AREA_ROWS, dict(index_built="2026-11-01", index_commit="old"))
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    for extra in ([], ["--areas-if-present"]):
        out = os.path.join(tempfile.mkdtemp(), "res")
        r = subprocess.run([sys.executable, os.path.join(cat.ROOT, "service", "prepare_national.py"), d, out, a] + extra,
                           capture_output=True, text=True)
        assert r.returncode != 0 and "rebuild them" in r.stderr and not os.path.exists(os.path.join(out, "units.parquet")), r.stderr


def run_publish_free(areas, nat=None, tsunami=None, liq=None, t=None, cons=None, tracks=None):
    """service/free/publish_free_if_changed.sh run as it is, in a stand-in checkout (the real prepare_national.py and
    pipeline, a deploy.sh that only notes what it was given), over national_index_dir (or `nat`), `areas` (a folder or
    None), and the tsunami and liquefaction folders `tsunami`, `liq` (None: a folder holding nothing). `t`: a folder
    of an earlier run to run again in (its state, so its fingerprint). Returns (exit code, output, the prepared
    results folder's columns or None if nothing was deployed)."""
    import subprocess, pyarrow.parquet as pq
    again = t is not None and os.path.isdir(os.path.join(t, "lq"))
    t = t or tempfile.mkdtemp(); lq = os.path.join(t, "lq"); home = os.path.join(t, "home")
    if not again:
        for sub in ("service/free/worker", ".venv/bin"): os.makedirs(os.path.join(lq, sub))
        os.makedirs(home)
        for f in ("prepare_national.py", "area_text.py"):
            os.symlink(os.path.join(cat.ROOT, "service", f), os.path.join(lq, "service", f))
        os.symlink(os.path.join(cat.ROOT, "pipeline"), os.path.join(lq, "pipeline"))
        open(os.path.join(lq, ".venv/bin/python"), "w").write(f"#!/bin/sh\nexec {sys.executable} \"$@\"\n")
        open(os.path.join(lq, "service/free/worker/deploy.sh"), "w").write('echo "$1" > "$HOME/deployed"\n')
        os.chmod(os.path.join(lq, ".venv/bin/python"), 0o755)
        git = ["git", "-C", lq, "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(git + ["init", "-q"], check=True); subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-qm", "t"], check=True)
    if os.path.exists(os.path.join(home, "deployed")): os.remove(os.path.join(home, "deployed"))
    nat = nat or national_index_dir(); open(os.path.join(nat, "RUN_ID"), "w").write("123\n")
    env = dict(os.environ, HOME=home, LQ=lq, LQ_NATIONAL=nat, LQ_AREAS_DIR=areas or os.path.join(t, "no-areas"),
               LQ_TSUNAMI=os.path.join(tsunami or os.path.join(t, "no-tsunami"), "parcel_tsunami.parquet"),
               LQ_LIQUEFACTION=os.path.join(liq or os.path.join(t, "no-liquefaction"), "parcel_liquefaction.parquet"),
               LQ_CONSERVATION=os.path.join(cons or os.path.join(t, "no-conservation"), "parcel_conservation.parquet"),
               LQ_TRACKS=os.path.join(tracks or os.path.join(t, "no-tracks"), "parcel_tracks.parquet"),
               LQ_FREE_RESULTS=os.path.join(t, "res"))
    r = subprocess.run(["bash", os.path.join(cat.ROOT, "service", "free", "publish_free_if_changed.sh")], env=env,
                       capture_output=True, text=True)
    dep = os.path.join(home, "deployed")
    cols = pq.read_schema(os.path.join(open(dep).read().strip(), "units.parquet")).names if os.path.exists(dep) else None
    return r.returncode, r.stdout + r.stderr, cols


def test_the_free_services_publish_passes_the_area_files_when_present_and_stops_on_bad_ones():
    """T-132 "Left" (5 Dec): the free service's nightly publish joins the area files when they are there, goes on
    without them (saying so) when they are not, and stops before deploying on a half set or files of another index
    build. Before, a missing area folder stopped the script with no message (a failing stat under set -e)."""
    import shutil
    if not shutil.which("git"): print("SKIPPED without git"); return
    try: good = area_dir(AREA_ROWS)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    code, log, cols = run_publish_free(good)
    assert code == 0 and cols and "nzdep_decile" in cols and "sa2_name" in cols, log
    code, log, cols = run_publish_free(None)
    assert code == 0 and cols and "nzdep_decile" not in cols and "warning: no area files" in log, log
    stale = area_dir(AREA_ROWS, dict(index_built="2026-11-01", index_commit="old"))
    code, log, cols = run_publish_free(stale)
    assert code != 0 and cols is None and "rebuild them" in log, log
    half = area_dir(AREA_ROWS); os.remove(os.path.join(half, "areas.json"))
    code, log, cols = run_publish_free(half)
    assert code != 0 and cols is None and "areas.json missing" in log, log
    changed = area_dir(AREA_ROWS)   # a parquet file areas.json does not describe (finding 16's check)
    meta = json.load(open(os.path.join(changed, "areas.json"))); meta["files"] = {"parcel_areas.parquet": "0" * 64}
    json.dump(meta, open(os.path.join(changed, "areas.json"), "w"))
    code, log, cols = run_publish_free(changed)
    assert code != 0 and cols is None and "not the file areas.json describes" in log, log


def test_the_hosted_service_prepares_with_the_area_files_when_present():
    """service/host/start.py: LANDQ_AREAS_DIR's files are joined; new area files beside the same release prepare again
    (TAG.txt names them); no files: prepared without, as before; stale files stop the start."""
    import importlib, shutil
    try: d, good = national_index_dir(), area_dir(AREA_ROWS)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    sys.path.insert(0, os.path.join(cat.ROOT, "service", "host"))
    import start
    t = tempfile.mkdtemp(); start.OUT = os.path.join(t, "results")
    assets = {n: "file://" + os.path.join(d, n) for n in ("index.parquet", "provenance.json")}
    json.dump({}, open(os.path.join(d, "run.json"), "w")); assets["run.json"] = "file://" + os.path.join(d, "run.json")
    start.prepare_release("national-x", assets, None)
    assert open(os.path.join(start.OUT, "TAG.txt")).read() == "national-x"
    assert "nzdep_decile" not in LandQuery(start.OUT, "public").all_columns
    start.prepare_release("national-x", assets, good)
    assert open(os.path.join(start.OUT, "TAG.txt")).read().startswith("national-x areas ")
    assert LandQuery(start.OUT, "public").parcel(7)["rows"][0]["area"]["nzdep_decile"] == 9
    stale = area_dir(AREA_ROWS, dict(index_built="2026-11-01", index_commit="old"))
    try: start.prepare_release("national-x", assets, stale); assert False, "stale area files must stop the start"
    except SystemExit as e: assert "rebuild them" in str(e)


def test_the_host_image_holds_every_pipeline_module_the_service_imports():
    """The Dockerfile copied pipeline/provenance.py only, but prepare_national.py imports pipeline/areas.py (the area
    files' check, 5 Dec), so the image's start failed on the import."""
    import re
    docker = open(os.path.join(cat.ROOT, "service", "host", "Dockerfile")).read()
    pipeline = {f[:-3] for f in os.listdir(os.path.join(cat.ROOT, "pipeline")) if f.endswith(".py")}
    for f in ("prepare_national.py", "landquery.py", "server.py", "catalogue.py", "area_text.py", "host/start.py"):
        src = open(os.path.join(cat.ROOT, "service", f)).read()
        used = {m for m in re.findall(r"^\s*(?:from|import) (\w+)", src, re.M) if m in pipeline}
        for m in used: assert f"COPY pipeline/{m}.py /app/pipeline/{m}.py" in docker, f"{f} imports pipeline/{m}.py, not in the image"


def test_about_and_get_slash_carry_the_terms_of_use():
    """T-138: the query services link the terms of use from `about` and from GET / (the hosted service had no GET /)."""
    import asyncio, importlib, landquery
    assert landquery.TERMS_URL == "https://landquery.sidnetski.com/terms.html"
    lq = LandQuery(fixture(), "public")
    assert lq.about()["terms"] == landquery.TERMS_URL and "not advice" in lq.about()["caution"]
    try: out = national_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    assert LandQuery(out, "public").about()["terms"] == landquery.TERMS_URL
    os.environ.update(LANDQ_RESULTS=out, LANDQ_RATE="60", LANDQ_ALLOWED_HOSTS="lq.example")
    import server; importlib.reload(server)
    app = server.http_app()
    async def get(method="GET", path="/"):
        sent = []
        scope = dict(type="http", method=method, path=path, raw_path=path.encode(), query_string=b"", root_path="", scheme="http",
                     http_version="1.1", client=("1.2.3.4", 5000), server=("lq.example", 80), headers=[(b"host", b"lq.example")])
        async def receive(): return dict(type="http.request", body=b"", more_body=False)
        async def send(m): sent.append(m)
        await app(scope, receive, send)
        start = next(m for m in sent if m["type"] == "http.response.start")
        return start["status"], dict(start["headers"]), b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body").decode()
    status, headers, text = asyncio.run(get())
    assert status == 200 and headers[b"content-type"].startswith(b"text/plain") and landquery.TERMS_URL in text, (status, text)
    assert "information only, not advice" in text and "without warranty" in text
    assert asyncio.run(get("HEAD"))[:1] == (200,) and asyncio.run(get("HEAD"))[2] == ""


# ---- T-134: the tsunami and liquefaction columns in the query services (5 Dec) ----

def hazard_index_dir(extra=False):
    """national_index_dir with districts: parcel 7 in "A District" (where both made-up sources map), 8 in "B District"
    (no source); extra: a third parcel, 9, in A District (another index)."""
    import pandas as pd
    d = national_index_dir()
    df = pd.read_parquet(os.path.join(d, "index.parquet"))
    df["territorial_authority"] = ["A District", "B District"]
    if extra:
        r = df.iloc[[0]].copy(); r["parcel_id"] = 9; r["appellation"] = "Lot 9 DP 1"; df = pd.concat([df, r], ignore_index=True)
    df.to_parquet(os.path.join(d, "index.parquet"))
    return d


TS_SOURCE = dict(region="A region", districts=["A District"], url="https://example/tsunami/0", field="Zone",
                 licence="CC BY 3.0 NZ (the A councils)", note="A region tsunami evacuation zones (A councils)")
LIQ_SOURCE = dict(council="A Council", districts=["A District"], enabled=True, url="https://example/liq/8", field="Cat",
                  date_field="Date", level="Level A (basic desktop) assessment", licence="CC BY 4.0 (A Council)",
                  credit="Contains data from A Council, licensed under CC BY 4.0", note="A Council, Liquefaction Vulnerability Assessment (Level A)")


def hazard_dirs(index_dir, now="2026-12-05T02:00:00Z"):
    """The real pipeline steps over index_dir: tsunami.py and liquefaction.py fetch (from made-up areas: Red and
    "damage is possible" over the south half of parcel 7) and build. Returns (tsunami folder, liquefaction folder)."""
    from shapely.geometry import box
    sys.path.insert(0, os.path.join(cat.ROOT, "pipeline"))
    import tsunami as T, liquefaction as L
    ts, lq = tempfile.mkdtemp(), tempfile.mkdtemp()
    T.fetch(ts, [TS_SOURCE], read=lambda s: [("Red", box(-10, -10, 30, 15))], now=now)
    L.fetch(lq, [LIQ_SOURCE], read=lambda s: ([("Possible", "Liquefaction Damage is Possible", box(-10, -10, 30, 15))], ["2021-11-28"]), now=now)
    idx = os.path.join(index_dir, "index.parquet")
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()): T.build(idx, ts); L.build(idx, lq)
    return ts, lq


def hazard_fixture():
    """(index folder, tsunami folder, liquefaction folder, prepared results folder) with both hazards joined."""
    import contextlib, io
    from prepare_national import prepare
    d = hazard_index_dir(); ts, lq = hazard_dirs(d); out = tempfile.mkdtemp()
    with contextlib.redirect_stdout(io.StringIO()): prepare(d, out, hazards=dict(tsunami=ts, liquefaction=lq))
    return d, ts, lq, out


def test_tsunami_and_liquefaction_are_served_searchable_with_their_notes_sources_and_credits():
    """T-134 into the query services: prepared with --tsunami and --liquefaction, the six columns are served (licence
    cleared), the classes are search conditions, the notes come back with every row but are never a condition, each
    row's sources name the council source with its licence and credit for its tile, and `about` lists the sources and
    credits."""
    try: d, ts, lq_dir, out = hazard_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import landquery
    for audience in ("public", "internal"):
        lq = LandQuery(out, audience)
        assert {"tsunami_zone_note", "liq_note", "tsunami_zone", "tsunami_zone_pct", "liq_class", "liq_pct"} <= set(lq.columns)
        v7, v8 = (lq.parcel(i)["rows"][0]["values"] for i in (7, 8))
        assert v7["tsunami_zone"] == "Red" and v7["tsunami_zone_pct"] == 50.0 and "A region tsunami evacuation zones" in v7["tsunami_zone_note"]
        assert v7["liq_class"] == "Possible" and v7["liq_pct"] == 50.0
        assert "Contains data from A Council, licensed under CC BY 4.0" in v7["liq_note"] and "not a substitute for a geotechnical investigation" in v7["liq_note"]
        assert all(v8[c] is None for c in ("tsunami_zone", "tsunami_zone_pct", "tsunami_zone_note", "liq_class", "liq_pct", "liq_note"))
        box_ = [0, 0, 1000, 1000]
        ids = lambda where: [r["unit_id"] for r in lq.search(bbox=box_, where=where)["rows"]]
        assert ids([dict(column="liq_class", op="=", value="Possible")]) == [7]
        assert ids([dict(column="tsunami_zone", op="in", value=["Red", "Orange"])]) == [7]
        assert ids([dict(column="tsunami_zone", op="is_null")]) == [8]
        assert ids([dict(column="liq_pct", op=">=", value=50)]) == [7]
        rows = lq.search(bbox=box_)["rows"]   # the notes come back in a search's rows too
        assert rows[0]["values"]["liq_note"] == v7["liq_note"] and rows[0]["values"]["tsunami_zone_note"] == v7["tsunami_zone_note"]
        for c, op, v in [("liq_note", "contains", "Possible"), ("tsunami_zone_note", "=", "x"), ("liq_note", "not_null", None),
                         ("tsunami_zone_note", "in", ["x"])]:
            try: lq.search(bbox=box_, where=[dict(column=c, op=op, value=v)]); assert False, f"{c} {op} must be refused"
            except QueryError as e: assert f"not a search condition: filter on {landquery.NOTE_ONLY[c]}" in str(e), str(e)
        p = lq.parcel(7, columns=["tsunami_zone", "liq_class", "liq_note"])
        assert {"parcels", "tsunami", "liquefaction"} <= set(p["sources"])
        (t_blk,), (l_blk,) = p["sources"]["tsunami"]["by_block"]["0_0"], p["sources"]["liquefaction"]["by_block"]["0_0"]
        assert t_blk["source"] == "A region" and t_blk["licence"] == "CC BY 3.0 NZ (the A councils)" and t_blk["fetched"] == "2026-12-05T02:00:00Z"
        assert l_blk["source"] == "A Council" and l_blk["credit"] == LIQ_SOURCE["credit"]
        assert p["sources"]["liquefaction"]["licence"].startswith("✅") and p["sources"]["liquefaction"]["fit"] == "use with caution"
        a = lq.about()
        assert "council tsunami evacuation zones" in a["dataset"] and "council liquefaction assessments" in a["dataset"]
        assert {(c["source"], c["council"]) for c in a["credits"]} == {("tsunami", "A region"), ("liquefaction", "A Council")}
        assert LIQ_SOURCE["credit"] in a["licence_note"] and "A region (CC BY 3.0 NZ (the A councils))" in a["licence_note"]
        cm = lq.describe_columns()
        assert cm["liq_class"]["kind"] == "derived" and cm["liq_note"]["kind"] == "published" and cm["liq_class"]["licence_cleared"]
        assert "geotechnical" in cm["liq_class"]["meaning"] and "never a search condition" in cm["liq_note"]["meaning"]
    # without the hazard files: no such columns, no credits
    assert "credits" not in LandQuery(national_fixture(), "public").about()


def test_an_undetermined_liquefaction_class_is_served_searchable_and_never_unlikely():
    """T-134, Auckland: "Undetermined" (the category could not be determined) is a class of its own, served and
    searchable like the others, named in the column's meaning, and never matched by a search for Unlikely; the note
    names the polygon's level and says the date is not stated."""
    import contextlib, io
    from shapely.geometry import box
    try:
        sys.path.insert(0, os.path.join(cat.ROOT, "pipeline"))
        import liquefaction as L
        from prepare_national import prepare
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    d = hazard_index_dir(); lq_dir, out = tempfile.mkdtemp(), tempfile.mkdtemp()
    src = dict(LIQ_SOURCE, date_field=None, level=None, level_field="Lvl", levels={"B": "Level B (calibrated desktop) assessment"})
    L.fetch(lq_dir, [src], read=lambda s: ([("Undetermined", "Undetermined", box(-10, -10, 30, 15), "Level B (calibrated desktop) assessment")], []),
            now="2026-12-05T02:00:00Z")
    with contextlib.redirect_stdout(io.StringIO()):
        L.build(os.path.join(d, "index.parquet"), lq_dir); prepare(d, out, hazards=dict(liquefaction=lq_dir))
    lq = LandQuery(out, "public")
    v7 = lq.parcel(7)["rows"][0]["values"]
    assert v7["liq_class"] == "Undetermined" and v7["liq_pct"] == 50.0
    assert "Level B (calibrated desktop) assessment, date not stated" in v7["liq_note"] and "Undetermined (50% of the parcel)" in v7["liq_note"]
    ids = lambda where: [r["unit_id"] for r in lq.search(bbox=[0, 0, 1000, 1000], where=where)["rows"]]
    assert ids([dict(column="liq_class", op="=", value="Undetermined")]) == [7]
    assert ids([dict(column="liq_class", op="in", value=["Unlikely", "Very low"])]) == []
    m = lq.describe_columns()["liq_class"]["meaning"]
    assert "Undetermined" in m and "neither Unlikely nor Outside" in m


def test_hazard_files_are_taken_only_as_a_whole_set():
    """As the area files: all three files joined; none skipped with a warning only with --*-if-present; a set cut short
    (a fetch never built, a parcel file without its record) always stops."""
    import contextlib, io
    from prepare_national import hazard_files, HAZARDS
    for kind, h in HAZARDS.items():
        need = (h["file"], "build.json", h["record"])
        assert hazard_files(kind, None) is None
        a = tempfile.mkdtemp()
        try: hazard_files(kind, a); assert False, "an empty folder given plainly must stop"
        except SystemExit as e: assert "missing" in str(e) and h["builder"] in str(e)
        err = io.StringIO()
        with contextlib.redirect_stderr(err): assert hazard_files(kind, a, True) is None
        assert f"warning: no {kind} files" in err.getvalue() and f"without the {kind} columns" in err.getvalue()
        for only in need:
            for n in need:
                if n != only: open(os.path.join(a, n), "w").write("x")
            for if_present in (False, True):
                try: hazard_files(kind, a, if_present); assert False, f"{kind} without {only} must stop"
                except SystemExit as e: assert f"{only} missing" in str(e) and "rebuild them" in str(e)
            for n in need:
                if os.path.exists(os.path.join(a, n)): os.remove(os.path.join(a, n))
        for n in need: open(os.path.join(a, n), "w").write("x")
        assert hazard_files(kind, a) == a and hazard_files(kind, a, True) == a


def refused(index_dir, **hazards):
    """prepare's message when it refuses these hazard folders (and that it wrote nothing), else None."""
    import contextlib, io
    from prepare_national import prepare
    out = os.path.join(tempfile.mkdtemp(), "res")
    try:
        with contextlib.redirect_stdout(io.StringIO()): prepare(index_dir, out, hazards=hazards)
    except SystemExit as e:
        assert not os.path.exists(os.path.join(out, "units.parquet")), "refused files must stop before anything is written"
        return str(e)
    return None


def test_stale_or_mismatched_hazard_files_are_refused_loudly():
    """Each check: a parcel named twice, a parcel file build.json does not describe, a refetch since the parcels were
    placed, another build of the index, and (whatever build.json says) parcels that are not exactly the index's in the
    districts the sources cover. An older build.json (no index, sources or sha256) passes on the last check alone."""
    import pandas as pd
    try: d, ts, lq, _ = hazard_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import shutil
    def copy(src): t = tempfile.mkdtemp(); shutil.rmtree(t); shutil.copytree(src, t); return t
    assert refused(d, tsunami=ts, liquefaction=lq) is None
    # a parcel twice
    t = copy(ts); f = os.path.join(t, "parcel_tsunami.parquet"); df = pd.read_parquet(f); pd.concat([df, df]).to_parquet(f)
    assert "appear more than once" in refused(d, tsunami=t)
    # a file build.json does not describe (copied in by hand, or a build cut short)
    t = copy(lq); f = os.path.join(t, "parcel_liquefaction.parquet"); df = pd.read_parquet(f); df["liq_class"] = "High"; df.to_parquet(f)
    assert "not the file build.json describes" in refused(d, liquefaction=t)
    # refetched since the parcels were placed (the map's publish places them again; until then, refused)
    t = copy(ts); z = json.load(open(os.path.join(t, "zones.json"))); z["A region"]["fetched"] = "2027-01-05T02:00:00Z"
    json.dump(z, open(os.path.join(t, "zones.json"), "w"))
    m = refused(d, tsunami=t); assert "placed with other fetches" in m and "zones.json" in m and "pipeline/tsunami.py build" in m
    # a source failing this month has no parcels any more (its districts go empty): the file still names them
    t = copy(lq); a = json.load(open(os.path.join(t, "areas.json"))); a["A Council"]["failed"] = "down"
    json.dump(a, open(os.path.join(t, "areas.json"), "w"))
    assert "placed with other fetches" in refused(d, liquefaction=t)
    # another build of the index
    t = copy(ts); b = json.load(open(os.path.join(t, "build.json"))); b["index_commit"] = "old"
    json.dump(b, open(os.path.join(t, "build.json"), "w"))
    assert "placed on the index commit old, this index is commit abc" in refused(d, tsunami=t)
    # an older build.json (before 5 Dec: counts only) passes on this index, and is refused on another one
    for src in (ts, lq):
        t = copy(src); b = json.load(open(os.path.join(t, "build.json")))
        json.dump({k: b[k] for k in ("counts", "stale", "seconds")}, open(os.path.join(t, "build.json"), "w"))
        kind = "tsunami" if src == ts else "liquefaction"
        assert refused(d, **{kind: t}) is None
        m = refused(hazard_index_dir(extra=True), **{kind: t})
        assert "is not this index's" in m and "1 of those are not in it" in m, m


def test_prepare_on_the_command_line_takes_the_hazard_folders():
    """--tsunami DIR --tsunami-if-present (and --liquefaction): joined when there, skipped with a warning when the
    folder holds nothing, refused when stale, and a flag without its folder is a usage error."""
    import subprocess
    try: d = hazard_index_dir(); ts, lq = hazard_dirs(d)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import pyarrow.parquet as pq
    run = lambda *a: subprocess.run([sys.executable, os.path.join(cat.ROOT, "service", "prepare_national.py"), d, *a], capture_output=True, text=True)
    out = tempfile.mkdtemp()
    r = run(out, "--tsunami", ts, "--tsunami-if-present", "--liquefaction", lq, "--liquefaction-if-present")
    assert r.returncode == 0 and "tsunami: 1 parcels joined" in r.stdout, r.stderr
    assert {"tsunami_zone", "tsunami_zone_note", "liq_class", "liq_note"} <= set(pq.read_schema(os.path.join(out, "units.parquet")).names)
    out = tempfile.mkdtemp()
    r = run(out, "--tsunami", tempfile.mkdtemp(), "--tsunami-if-present")
    assert r.returncode == 0 and "warning: no tsunami files" in r.stderr and "tsunami_zone" not in pq.read_schema(os.path.join(out, "units.parquet")).names
    r = run(tempfile.mkdtemp(), "--liquefaction-if-present")
    assert r.returncode != 0 and "--liquefaction-if-present needs --liquefaction DIR" in r.stderr
    b = json.load(open(os.path.join(lq, "build.json"))); b["index_built"] = "2026-01-01"; json.dump(b, open(os.path.join(lq, "build.json"), "w"))
    out = os.path.join(tempfile.mkdtemp(), "res")
    r = run(out, "--liquefaction", lq, "--liquefaction-if-present")
    assert r.returncode != 0 and "placed on the index built 2026-01-01" in r.stderr and not os.path.exists(os.path.join(out, "units.parquet"))


def test_the_free_services_publish_passes_the_hazard_files_and_republishes_when_they_change():
    """The nightly publish: both parcel files joined (through prepare_national.py's command line), its fingerprint
    covers them (a new build of either publishes again; nothing new does not), and stale files stop it before deploying."""
    import shutil
    if not shutil.which("git"): print("SKIPPED without git"); return
    try: d = hazard_index_dir(); ts, lq = hazard_dirs(d)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    t = tempfile.mkdtemp()
    code, log, cols = run_publish_free(None, nat=d, tsunami=ts, liq=lq, t=t)
    assert code == 0 and cols and {"tsunami_zone", "tsunami_zone_note", "liq_class", "liq_pct", "liq_note"} <= set(cols), log
    code, log, cols = run_publish_free(None, nat=d, tsunami=ts, liq=lq, t=t)
    assert code == 0 and cols is None and "nothing changed" in log, log
    f = os.path.join(lq, "parcel_liquefaction.parquet"); os.utime(f, (os.path.getmtime(f) + 5,) * 2)   # placed again
    code, log, cols = run_publish_free(None, nat=d, tsunami=ts, liq=lq, t=t)
    assert code == 0 and cols and "liq_class" in cols, log
    z = json.load(open(os.path.join(ts, "zones.json"))); z["A region"]["fetched"] = "2027-01-05T02:00:00Z"   # refetched, not placed
    json.dump(z, open(os.path.join(ts, "zones.json"), "w"))
    code, log, cols = run_publish_free(None, nat=d, tsunami=ts, liq=lq, t=t)
    assert code != 0 and cols is None and "placed with other fetches" in log, log
    code, log, cols = run_publish_free(None, nat=d)   # no hazard files: published without them, saying so
    assert code == 0 and cols and "tsunami_zone" not in cols and "warning: no tsunami files" in log and "warning: no liquefaction files" in log, log


def test_the_hosted_service_prepares_with_the_hazard_files_when_present():
    """service/host/start.py: LANDQ_TSUNAMI_DIR and LANDQ_LIQUEFACTION_DIR are joined; a new build of either prepares
    again (TAG.txt names their build.json); stale files stop the start."""
    try: d = hazard_index_dir(); ts, lq = hazard_dirs(d)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    sys.path.insert(0, os.path.join(cat.ROOT, "service", "host"))
    import start
    t = tempfile.mkdtemp(); start.OUT = os.path.join(t, "results")
    assets = {n: "file://" + os.path.join(d, n) for n in ("index.parquet", "provenance.json")}
    json.dump({}, open(os.path.join(d, "run.json"), "w")); assets["run.json"] = "file://" + os.path.join(d, "run.json")
    start.prepare_release("national-x", assets, None)
    assert "liq_class" not in LandQuery(start.OUT, "public").all_columns
    start.prepare_release("national-x", assets, None, ts, lq)
    tag = open(os.path.join(start.OUT, "TAG.txt")).read()
    assert tag.startswith("national-x liquefaction ") and " tsunami " in tag
    v = LandQuery(start.OUT, "public").parcel(7)["rows"][0]["values"]
    assert v["liq_class"] == "Possible" and v["tsunami_zone"] == "Red"
    b = json.load(open(os.path.join(ts, "build.json"))); b["index_commit"] = "old"; json.dump(b, open(os.path.join(ts, "build.json"), "w"))
    try: start.prepare_release("national-x", assets, None, ts, lq); assert False, "stale tsunami files must stop the start"
    except SystemExit as e: assert "placed on the index commit old" in str(e)
    assert "LANDQ_TSUNAMI_DIR" in open(os.path.join(cat.ROOT, "service", "host", "Dockerfile")).read()
    assert "LANDQ_LIQUEFACTION_DIR" in open(os.path.join(cat.ROOT, "service", "host", "Dockerfile")).read()

# ---- T-139: DOC's public conservation land in the query services ----

def conservation_dir(index_dir, now="2026-12-05T02:00:00Z"):
    """pipeline/conservation.py's fetch (a made-up marginal strip along parcel 7's east side, a reserve 300 m east of
    parcel 8) and build over index_dir: its folder."""
    from shapely.geometry import box, mapping
    sys.path.insert(0, os.path.join(cat.ROOT, "pipeline"))
    import conservation as C
    feats = [dict(type="Feature", geometry=mapping(g), properties=dict(NaPALIS_ID=n, Type=t, Name=name, Legislation="CONSERVATION_ACT",
                                                                       Section="S24", Start_Date=0, End_Date=None))
             for n, t, name, g in [(1, "MARGINAL_STRIP", "Marginal Strip - A Stream", box(20, -10, 30, 40)),
                                    (2, "RESERVE", "B Reserve", box(840, 500, 900, 540))]]
    c = tempfile.mkdtemp()
    C.fetch(c, read=lambda s, now: C.features_to_lands(feats, now) + ("2026-12-04",), now=now)
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()): C.build(os.path.join(index_dir, "index.parquet"), c)
    return c


def test_conservation_land_is_served_searchable_with_its_note_source_and_credit():
    """Prepared with --conservation: the six columns are served (licence cleared), the class and distances are search
    conditions (cons_strip_m = 0: parcels beside a marginal strip), the note comes back but is never a condition, each
    row's sources name DOC with its licence and credit, and `about` lists the credit."""
    try: d = hazard_index_dir(); cd = conservation_dir(d)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import contextlib, io
    from prepare_national import prepare
    out = tempfile.mkdtemp()
    with contextlib.redirect_stdout(io.StringIO()): prepare(d, out, hazards=dict(conservation=cd))
    credit = "Contains DOC Public Conservation Land data from the Department of Conservation, licensed CC BY 4.0"
    for audience in ("public", "internal"):
        lq = LandQuery(out, audience)
        assert {"cons_type", "cons_dist_m", "cons_name", "cons_pct", "cons_strip_m", "cons_note"} <= set(lq.columns)
        v7, v8 = (lq.parcel(i)["rows"][0]["values"] for i in (7, 8))
        assert v7["cons_type"] == "Marginal strip" and v7["cons_dist_m"] == 0 and v7["cons_strip_m"] == 0 and v7["cons_pct"] == 0
        assert v7["cons_name"] == "Marginal Strip - A Stream" and "Touches a marginal strip" in v7["cons_note"] and credit in v7["cons_note"]
        assert v8["cons_type"] == "Reserve" and v8["cons_dist_m"] == 300 and v8["cons_strip_m"] == 658   # to (30, 40)
        box_ = [0, 0, 1000, 1000]
        ids = lambda where: [r["unit_id"] for r in lq.search(bbox=box_, where=where)["rows"]]
        assert ids([dict(column="cons_strip_m", op="=", value=0)]) == [7]
        assert ids([dict(column="cons_type", op="=", value="Reserve")]) == [8]
        assert ids([dict(column="cons_dist_m", op="<=", value=100)]) == [7]
        try: lq.search(bbox=box_, where=[dict(column="cons_note", op="contains", value="strip")]); assert False
        except QueryError as e: assert "not a search condition: filter on cons_type" in str(e), str(e)
        p = lq.parcel(7, columns=["cons_type", "cons_note"])
        (blk,) = p["sources"]["conservation"]["by_block"]["0_0"]
        assert blk["source"] == "Department of Conservation" and blk["credit"] == credit and blk["fetched"] == "2026-12-05T02:00:00Z"
        a = lq.about()
        assert "DOC public conservation land" in a["dataset"]
        assert ("conservation", "Department of Conservation") in {(c["source"], c["council"]) for c in a["credits"]}
        assert credit in a["licence_note"] and "Conservation land: " in a["licence_note"]
        cm = lq.describe_columns()
        assert cm["cons_type"]["licence_cleared"] and cm["cons_note"]["kind"] == "published" and "never a search condition" in cm["cons_note"]["meaning"]


def test_conservation_files_must_hold_every_index_parcel_once_and_match_their_fetch():
    """National (no districts): a file missing an index parcel (another index), a parcel twice, or a refetch since
    placing is refused; with tsunami and liquefaction beside it all three join."""
    try: d = hazard_index_dir(); cd = conservation_dir(d); ts, lq = hazard_dirs(d)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import pandas as pd, shutil
    def copy(src): t = tempfile.mkdtemp(); shutil.rmtree(t); shutil.copytree(src, t); return t
    assert refused(d, conservation=cd) is None and refused(d, tsunami=ts, liquefaction=lq, conservation=cd) is None
    m = refused(hazard_index_dir(extra=True), conservation=cd)
    assert "is not this index's" in m and "are not the index" in m and "1 of those are not in it" in m, m
    t = copy(cd); f = os.path.join(t, "parcel_conservation.parquet"); df = pd.read_parquet(f); pd.concat([df, df]).to_parquet(f)
    assert "appear more than once" in refused(d, conservation=t)
    t = copy(cd); r = json.load(open(os.path.join(t, "lands.json"))); r["Department of Conservation"]["fetched"] = "2027-01-05T02:00:00Z"
    json.dump(r, open(os.path.join(t, "lands.json"), "w"))
    m = refused(d, conservation=t); assert "placed with other fetches" in m and "lands.json" in m and "pipeline/conservation.py build" in m


def test_prepare_the_free_publish_and_the_host_take_the_conservation_folder():
    import subprocess, shutil
    try: d = hazard_index_dir(); cd = conservation_dir(d)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import pyarrow.parquet as pq
    out = tempfile.mkdtemp()
    r = subprocess.run([sys.executable, os.path.join(cat.ROOT, "service", "prepare_national.py"), d, out, "--conservation", cd,
                        "--conservation-if-present"], capture_output=True, text=True)
    assert r.returncode == 0 and "conservation: 2 parcels joined" in r.stdout, r.stderr
    assert "cons_strip_m" in pq.read_schema(os.path.join(out, "units.parquet")).names
    if shutil.which("git"):
        t = tempfile.mkdtemp()
        code, log, cols = run_publish_free(None, nat=d, cons=cd, t=t)
        assert code == 0 and cols and {"cons_type", "cons_note", "cons_strip_m"} <= set(cols), log
        code, log, cols = run_publish_free(None, nat=d, cons=cd, t=t)
        assert code == 0 and cols is None and "nothing changed" in log, log
        f = os.path.join(cd, "parcel_conservation.parquet"); os.utime(f, (os.path.getmtime(f) + 5,) * 2)   # placed again
        code, log, cols = run_publish_free(None, nat=d, cons=cd, t=t)
        assert code == 0 and cols and "cons_type" in cols, log
        code, log, cols = run_publish_free(None, nat=d)
        assert code == 0 and "cons_type" not in cols and "warning: no conservation files" in log, log
    sys.path.insert(0, os.path.join(cat.ROOT, "service", "host"))
    import start
    t = tempfile.mkdtemp(); start.OUT = os.path.join(t, "results")
    assets = {n: "file://" + os.path.join(d, n) for n in ("index.parquet", "provenance.json")}
    json.dump({}, open(os.path.join(d, "run.json"), "w")); assets["run.json"] = "file://" + os.path.join(d, "run.json")
    start.prepare_release("national-x", assets, None, None, None, cd)
    assert " conservation " in open(os.path.join(start.OUT, "TAG.txt")).read()
    assert LandQuery(start.OUT, "public").parcel(7)["rows"][0]["values"]["cons_type"] == "Marginal strip"
    assert "LANDQ_CONSERVATION_DIR" in open(os.path.join(cat.ROOT, "service", "host", "Dockerfile")).read()


# ---- T-139: DOC tracks in the query services ----

def tracks_dir(index_dir, now="2026-12-05T02:00:00Z"):
    """pipeline/tracks.py's fetch (a made-up Great Walk crossing parcel 7, a route 300 m east of parcel 8, a pavement
    path left out) and build over index_dir: its folder."""
    from shapely.geometry import LineString, mapping
    sys.path.insert(0, os.path.join(cat.ROOT, "pipeline"))
    import tracks as T
    feats = [dict(type="Feature", geometry=mapping(g), properties=dict(OBJECTID=n, TechObjectName=name, FlocID=f"A-TK0{n}",
                                                                       ObjectType="Track Visitor", SubObjectType=t, SubObjectTypeKey=None,
                                                                       CharName2="USER_STATUS", CharValue2="OPEN"))   # DOC's record status: only OPEN is placed
             for n, t, name, g in [(1, "Great Walk", "A Great Walk", LineString([(10, -50), (10, 100)])),
                                    (2, "Route", "B Route", LineString([(840, 450), (840, 600)])),
                                    (3, "Pavement", "School Path", LineString([(0, -5), (20, -5)]))]]
    c = tempfile.mkdtemp()
    T.fetch(c, read=lambda s, now: T.features_to_tracks(feats) + ("2026-12-04",), now=now)
    import contextlib, io
    with contextlib.redirect_stdout(io.StringIO()): T.build(os.path.join(index_dir, "index.parquet"), c)
    return c


def test_doc_tracks_are_served_searchable_with_their_note_source_and_credit():
    """Prepared with --tracks: the four columns are served (licence cleared), the class and distance are search
    conditions, the note comes back (with the acquisition date and "may now be out of date") but is never a condition,
    each row's sources name DOC with its licence and credit, and `about` lists the credit."""
    try: d = hazard_index_dir(); td = tracks_dir(d)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import contextlib, io
    from prepare_national import prepare
    out = tempfile.mkdtemp()
    with contextlib.redirect_stdout(io.StringIO()): prepare(d, out, hazards=dict(tracks=td))
    credit = "Contains DOC Tracks data from the Department of Conservation, licensed CC BY 4.0"
    for audience in ("public", "internal"):
        lq = LandQuery(out, audience)
        assert {"track_type", "track_dist_m", "track_name", "track_note"} <= set(lq.columns) and "track_note_map" not in lq.columns
        v7, v8 = (lq.parcel(i)["rows"][0]["values"] for i in (7, 8))
        assert v7["track_type"] == "Great Walk" and v7["track_dist_m"] == 0 and v7["track_name"] == "A Great Walk"
        assert "DOC track at the parcel" in v7["track_note"] and credit in v7["track_note"] and "acquired from DOC on 2026-12-05" in v7["track_note"]
        assert "may now be out of date" in v7["track_note"] and "not track status: check doc.govt.nz" in v7["track_note"]
        assert v8["track_type"] == "Route" and v8["track_dist_m"] == 300
        box_ = [0, 0, 1000, 1000]
        ids = lambda where: [r["unit_id"] for r in lq.search(bbox=box_, where=where)["rows"]]
        assert ids([dict(column="track_type", op="=", value="Great Walk")]) == [7]
        assert ids([dict(column="track_dist_m", op="<=", value=500)]) == [7, 8]
        assert ids([dict(column="track_dist_m", op=">", value=0)]) == [8]
        try: lq.search(bbox=box_, where=[dict(column="track_note", op="contains", value="Walk")]); assert False
        except QueryError as e: assert "not a search condition: filter on track_type" in str(e), str(e)
        p = lq.parcel(7, columns=["track_type", "track_note"])
        (blk,) = p["sources"]["tracks"]["by_block"]["0_0"]
        assert blk["source"] == "Department of Conservation" and blk["credit"] == credit and blk["fetched"] == "2026-12-05T02:00:00Z"
        a = lq.about()
        assert "DOC tracks" in a["dataset"]
        assert ("tracks", "Department of Conservation") in {(c["source"], c["council"]) for c in a["credits"]}
        assert credit in a["licence_note"] and "DOC tracks: " in a["licence_note"]
        cm = lq.describe_columns()
        assert cm["track_type"]["licence_cleared"] and cm["track_note"]["kind"] == "published" and "never a search condition" in cm["track_note"]["meaning"]


def test_tracks_files_must_hold_every_index_parcel_once_and_match_their_fetch():
    try: d = hazard_index_dir(); td = tracks_dir(d); cd = conservation_dir(d)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import pandas as pd, shutil
    def copy(src): t = tempfile.mkdtemp(); shutil.rmtree(t); shutil.copytree(src, t); return t
    assert refused(d, tracks=td) is None and refused(d, conservation=cd, tracks=td) is None
    m = refused(hazard_index_dir(extra=True), tracks=td)
    assert "is not this index's" in m and "1 of those are not in it" in m, m
    t = copy(td); f = os.path.join(t, "parcel_tracks.parquet"); df = pd.read_parquet(f); pd.concat([df, df]).to_parquet(f)
    assert "appear more than once" in refused(d, tracks=t)
    t = copy(td); r = json.load(open(os.path.join(t, "tracks.json"))); r["Department of Conservation"]["fetched"] = "2027-01-05T02:00:00Z"
    json.dump(r, open(os.path.join(t, "tracks.json"), "w"))
    m = refused(d, tracks=t); assert "placed with other fetches" in m and "tracks.json" in m and "pipeline/tracks.py build" in m


def test_prepare_the_free_publish_and_the_host_take_the_tracks_folder():
    import subprocess, shutil
    try: d = hazard_index_dir(); td = tracks_dir(d)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import pyarrow.parquet as pq
    out = tempfile.mkdtemp()
    r = subprocess.run([sys.executable, os.path.join(cat.ROOT, "service", "prepare_national.py"), d, out, "--tracks", td,
                        "--tracks-if-present"], capture_output=True, text=True)
    assert r.returncode == 0 and "tracks: 2 parcels joined" in r.stdout, r.stderr
    assert "track_dist_m" in pq.read_schema(os.path.join(out, "units.parquet")).names
    if shutil.which("git"):
        t = tempfile.mkdtemp()
        code, log, cols = run_publish_free(None, nat=d, tracks=td, t=t)
        assert code == 0 and cols and {"track_type", "track_note", "track_dist_m"} <= set(cols), log
        code, log, cols = run_publish_free(None, nat=d, tracks=td, t=t)
        assert code == 0 and cols is None and "nothing changed" in log, log
        f = os.path.join(td, "parcel_tracks.parquet"); os.utime(f, (os.path.getmtime(f) + 5,) * 2)   # placed again
        code, log, cols = run_publish_free(None, nat=d, tracks=td, t=t)
        assert code == 0 and cols and "track_type" in cols, log
        code, log, cols = run_publish_free(None, nat=d)
        assert code == 0 and "track_type" not in cols and "warning: no tracks files" in log, log
    sys.path.insert(0, os.path.join(cat.ROOT, "service", "host"))
    import start
    t = tempfile.mkdtemp(); start.OUT = os.path.join(t, "results")
    assets = {n: "file://" + os.path.join(d, n) for n in ("index.parquet", "provenance.json")}
    json.dump({}, open(os.path.join(d, "run.json"), "w")); assets["run.json"] = "file://" + os.path.join(d, "run.json")
    start.prepare_release("national-x", assets, None, None, None, None, td)
    assert " tracks " in open(os.path.join(start.OUT, "TAG.txt")).read()
    assert LandQuery(start.OUT, "public").parcel(7)["rows"][0]["values"]["track_type"] == "Great Walk"
    assert "LANDQ_TRACKS_DIR" in open(os.path.join(cat.ROOT, "service", "host", "Dockerfile")).read()


# ---- T-136 step 2: a district or region scope (the area ladder's) and the CSV export ----
LADDER_ROWS = dict(AREA_ROWS, parcel_id=[7, 8], ta2023=["047", "999"], ta_name=["Kāpiti Coast District", "Area Outside Territorial Authority"],
                   regc2023=["09", "99"], region_name=["Wellington Region", "Area Outside Region"])


def ladder_fixture(hazards=None):
    """national_fixture with the ladder's district and region (parcel 7 in Kāpiti Coast District, Wellington Region;
    8 outside both); hazards: prepare's join folders (over hazard_index_dir then)."""
    import contextlib, io
    from prepare_national import prepare
    d, out = (hazard_index_dir() if hazards else national_index_dir()), tempfile.mkdtemp()
    hz = {k: f(d) for k, f in (hazards or {}).items()}
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        prepare(d, out, area_dir(LADDER_ROWS), hazards=hz)
    return out


def test_search_takes_a_district_or_region_of_the_ladder_by_name_or_code():
    try: out = ladder_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import area_text
    for audience in ("public", "internal"):
        q = LandQuery(out, audience)
        ids = lambda **kw: [r["unit_id"] for r in q.search(columns=["area_m2"], **kw)["rows"]]
        assert ids(district="Kāpiti Coast District") == [7] == ids(district="047") == ids(region="Wellington Region") == ids(region="09")
        assert ids(district="999") == [8] and ids(region="Area Outside Region") == [8]
        # Stats NZ's real names have no macrons: macrons and case alone never refuse a name (review 5 Dec regression)
        assert ids(district="Kapiti Coast District") == [7] == ids(district="kāpiti coast district") == ids(region="wellington region")
        r = q.search(district="047", columns=["area_m2"])
        assert r["scope"] == dict(level="district", code="047", name="Kāpiti Coast District", source="meshblocks") and r["total"] == 1
        # with a box and conditions: all must hold
        assert ids(district="047", bbox=[0, 0, 100, 100]) == [7] and ids(district="047", bbox=[400, 400, 600, 600]) == []
        assert ids(district="047", where=[dict(column="area_m2", op=">", value=1e9)]) == []
        try: q.search(district="047", region="09"); assert False
        except QueryError as e: assert "not both" in str(e)
        for bad in (47, ["047"], "", True):
            try: q.search(district=bad); assert False, bad
            except QueryError as e: assert "exact name" in str(e), e
        # a scope only: never a served column, a condition or a column of the rows, so current callers see nothing new
        assert not set(area_text.SCOPE_COLS) & set(q.all_columns) and not set(area_text.SCOPE_COLS) & set(q.describe_columns())
        assert set(q.scope_columns) == set(area_text.SCOPE_COLS)
        for c in area_text.SCOPE_COLS:
            for kw in (dict(where=[dict(column=c, op="=", value="047")]), dict(columns=[c])):
                try: q.search(**kw); assert False, kw
                except QueryError as e: assert "unknown column" in str(e), e
        plain = q.search(bbox=[0, 0, 1000, 1000])
        assert "scope" not in plain and set(plain["rows"][0]["values"]) == set(LandQuery(national_fixture(AREA_ROWS), audience).search(bbox=[0, 0, 1000, 1000])["rows"][0]["values"])


def test_an_unknown_district_or_region_is_refused_with_the_closest_names():
    try: out = ladder_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    q = LandQuery(out, "public")
    def msg(**kw):
        try: q.search(**kw); assert False, kw
        except QueryError as e: return str(e)
    for name in ("Kapiti", "Kapiti Coast", "Kāpiti Coast"):   # a part of a name is refused, the right one suggested (macrons and case alone are not: review 5 Dec)
        m = msg(district=name); assert "unknown district" in m and 'close matches: "Kāpiti Coast District" (047)' in m, m
    m = msg(district="Zzzz"); assert "unknown district 'Zzzz'" in m and "names look like" in m and "(047)" in m, m
    m = msg(district="Wellington Region"); assert "is a region of the area ladder, not a district: give it as region" in m, m
    m = msg(region="Kāpiti Coast District"); assert "not a region" in m, m
    m = msg(region="048"); assert "unknown region '048'" in m, m
    # results without the ladder's columns (area files from before them, no area files, a council's results): clear
    old = LandQuery(national_fixture(AREA_ROWS), "public")
    assert old.scope_columns == []
    for lq in (old, LandQuery(national_fixture(), "public"), LandQuery(fixture(), "public")):
        try: lq.search(district="047"); assert False
        except QueryError as e: assert "prepared without the area ladder's districts and regions" in str(e), e


def test_export_cells_never_start_a_spreadsheet_formula():
    """Regression (chief-of-staff review 5 Dec): a source's text starting with =, +, -, @, tab or CR is written with a
    leading apostrophe, so a spreadsheet shows it as text; numbers (negative ones too) are written as they are."""
    import export as ex
    assert ex._cell("=HYPERLINK(\"x\")") == "'=HYPERLINK(\"x\")"
    for bad in ("+1", "-x", "@SUM(A1)", "\tx", "\rx"): assert ex._cell(bad) == "'" + bad, bad
    assert ex._cell(-5) == "-5" and ex._cell(-2.5) == "-2.5" and ex._cell("Lot 2 DP 58242") == "Lot 2 DP 58242"
    assert ex._cell("") == "" and ex._cell(None) == ""


def test_export_credits_each_council_whose_zoning_or_hazard_layer_covers_the_rows():
    """Regression (chief-of-staff review 5 Dec): prepare kept no council in the zoning and hazard provenance (their tile
    records are keyed by council), so an export credited "the councils named in each tile's provenance" and dropped
    words a council asks for (Taupō). Each council is now credited once, with its licence and its own words."""
    try: d = national_index_dir()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import contextlib, io, export as ex
    from prepare_national import prepare
    pv = json.load(open(os.path.join(d, "provenance.json")))
    pv["tiles"][0]["zoning"] = {"Marlborough District": dict(url="https://example/z", plan="Marlborough Plan", licence="CC BY 4.0", fetched="2026-12-02T21:59:31+00:00")}
    pv["tiles"][0]["hazards"] = {"Taupo District|flood": dict(district="Taupo District", kind="flood", label="Taupō District Plan: Flood Hazard Area",
                                 urls=["https://example/h"], licence='CC BY 4.0; Taupō asks derived work to say: "This work is a derivative of the Taupō District Plan" and that it is not the authoritative source',
                                 fetched="2026-12-02T22:00:54+00:00")}
    json.dump(pv, open(os.path.join(d, "provenance.json"), "w"))
    out = tempfile.mkdtemp()
    with contextlib.redirect_stdout(io.StringIO()): prepare(d, out)
    q = LandQuery(out, "public")
    (z,) = q.prov["zoning"]["by_block"]["0_0"]
    assert z["source"] == "Marlborough District" and z["plan"] == "Marlborough Plan" and z["url"] == "https://example/z", z
    (h,) = q.prov["hazards"]["by_block"]["0_0"]
    assert h["source"] == "Taupo District" and h["kind"] == "flood" and h["url"] == "https://example/h", h
    cols = [c for c in ("zone_class", "flood_area") if c in q.all_columns and q.meta[c]["licence_cleared"]]
    if len(cols) < 2: print("SKIPPED: zone_class/flood_area not served in this build"); return
    side = ex.export(q, cols)["sidecar"]
    credits = side.split("Credits (each once)")[1]
    assert credits.count("Contains district plan zones from Marlborough District (Marlborough Plan), licensed under CC BY 4.0") == 1, credits
    assert credits.count("This work is a derivative of the Taupō District Plan, and is not the authoritative source") == 1, credits
    assert "each tile's" not in side and "docs/" not in side, side


def test_the_export_writes_the_rows_and_a_sidecar_with_sources_credits_and_notices():
    try: out = ladder_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import csv as csv_, export as ex
    q = LandQuery(out, "public")
    r = ex.export(q, ["area_m2", "address", "territorial_authority", "sa2_name", "zone_class", "flood_area_pct"], region="Wellington Region")
    rows = list(csv_.reader(io_text(r["csv"])))
    assert rows[0] == ["unit_id", "appellation", "block_id", "area_m2", "address", "territorial_authority", "sa2_name", "zone_class", "flood_area_pct"]
    assert [x[0] for x in rows[1:]] == ["7"] and rows[1][6] == "Testvale North" and r["total"] == r["count"] == 1 and r["next_offset"] is None
    s = r["sidecar"]
    assert "Information only, not advice; check the district plan and the title." in s and landquery_terms() in s
    assert "never zero or none" in s
    assert "Zoning: a zone map, not the plan's rules: check the council's district plan" in s     # zone_class chosen
    assert "Flood and coastal hazard areas: where that council has drawn its line, not risk" in s
    assert "Tsunami:" not in s and "Liquefaction:" not in s and "Conservation land:" not in s     # columns not in the file
    assert "Scope: region Wellington Region (code 09)" in s and "index built 2026-11-16, commit abc" in s
    assert f"CSV sha256: {r['sha256']}" in s and '"region": "Wellington Region"' in s
    for k in ("parcels", "addresses", "districts", "localities", "meshblocks", "zoning", "hazards"): assert f"\n- {k}: " in s, k
    assert "\n- parcels: LINZ parcels. Licence: LINZ CC BY 4.0. Fetched: 2026-11-16." in s
    credits = s.split("Credits (each once)\n")[1].strip().splitlines()
    # LINZ once for parcels, addresses, localities; Stats NZ once; no council's zoning or hazard layer covers this
    # fixture's tile, so none is credited (each council is, by name, where one does: review 5 Dec, the test below)
    assert len(credits) == len(set(credits)) == 2, credits
    assert "no council's layer among these rows" in s and "each tile's" not in s
    assert sum(ex.LINZ_CREDIT in c for c in credits) == 1 and sum(ex.STATS_CREDIT in c for c in credits) == 1   # districts and meshblocks: once
    for c in r["csv"].split("\r\n")[0].split(","): assert f"\n- {c}: " in s   # every column described
    # a parcel-only column is never in a file, nor are the scope columns
    assert "nzdep" not in s and "mb2023" not in r["csv"] and "ta2023" not in r["csv"]


def io_text(t):
    import io
    return io.StringIO(t, newline="")


def landquery_terms():
    import landquery
    return landquery.TERMS_URL


def test_export_credits_each_hazard_and_doc_source_once_with_the_maps_caveats():
    try: out = ladder_fixture(dict(tsunami=lambda d: hazard_dirs(d)[0], liquefaction=lambda d: hazard_dirs(d)[1],
                                   conservation=conservation_dir, tracks=tracks_dir))
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import export as ex
    sys.path.insert(0, os.path.join(cat.ROOT, "pipeline"))
    import liquefaction, conservation, tracks
    assert (ex.LIQ_CAVEAT, ex.CONS_CAVEAT, ex.TRACKS_CAVEAT) == (liquefaction.CAVEAT, conservation.CAVEAT, tracks.CAVEAT)
    q = LandQuery(out, "public")
    cols = ["tsunami_zone", "liq_class", "liq_note", "cons_type", "cons_dist_m", "track_type", "track_dist_m"]
    r = ex.export(q, cols, bbox=[0, 0, 1000, 1000])
    s = r["sidecar"]
    assert r["total"] == 2 and r["cap"] == 1000                                # a note column: the smaller cap
    assert ex.export(q, [c for c in cols if c != "liq_note"], bbox=[0, 0, 1000, 1000])["cap"] == 5000
    for words in ("Tsunami: evacuation zones show where to go in a warning", f"Liquefaction: {liquefaction.CAVEAT}.",
                  f"Conservation land: {conservation.CAVEAT}.", f"DOC tracks: {tracks.CAVEAT}.", "may now be out of date"):
        assert s.count(words) == 1, words
    credits = s.split("Credits (each once)\n")[1].strip().splitlines()
    assert len(credits) == len(set(credits)), credits
    for c in ("Contains data from A Council, licensed under CC BY 4.0", "Contains DOC Public Conservation Land data from the Department of Conservation, licensed CC BY 4.0",
              "Contains DOC Tracks data from the Department of Conservation, licensed CC BY 4.0"):
        assert sum(c in x for x in credits) == 1, (c, credits)
    line = s.split("\n- tracks: ")[1].splitlines()[0]
    assert line == "DOC tracks (CC BY 4.0). Licence: Department of Conservation: CC BY 4.0 (Department of Conservation). Fetched: 2026-12-05.", line
    assert "Licence: A Council: CC BY 4.0 (A Council)." in s and "Licence: A region: CC BY 3.0 NZ (the A councils)." in s
    # the notes come through as text, each in one CSV cell
    import csv as csv_
    rows = list(csv_.reader(io_text(r["csv"])))
    assert all(len(x) == len(rows[0]) for x in rows) and "Contains data from A Council" in rows[1][rows[0].index("liq_note")]


def test_export_refuses_the_decile_meshblock_withheld_and_never_public_columns():
    try: out = ladder_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import export as ex
    for audience in ("public", "internal"):
        q = LandQuery(out, audience)
        def msg(*a, **kw):
            try: ex.export(q, *a, **kw); assert False, (a, kw)
            except QueryError as e: return str(e)
        for cond in (dict(column="nzdep_decile", op="=", value=9), dict(column="nzdep_decile", op="in", value=[9, 10]),
                     dict(column="nzdep_decile", op="not_null"), dict(column="mb2023", op="=", value="0000001")):
            assert "cannot be a search condition" in msg(["area_m2"], where=[cond], district="047")
        for cols in (["nzdep_decile"], ["area_m2", "mb2023"]):
            assert "never in a search or an export" in msg(cols)
        for cols in ([], None, "area_m2", ["area_m2", "area_m2"], ["nope"]): assert msg(cols)
        assert "at most" in msg(["area_m2"] * (ex.MAX_EXPORT_COLUMNS + 1))
        # a column whose source is not cleared: refused in a file and as a condition, even for the owner
        q.meta["zone"] = dict(q.meta["zone"], licence_cleared=False)
        if audience == "internal":
            assert "not exported" in msg(["zone"]) and "not served publicly" in msg(["area_m2"], where=[dict(column="zone", op="not_null")])
        else:
            q.withheld.append("zone"); q.columns.remove("zone")
            assert "withheld" in msg(["zone"]) or "not exported" in msg(["zone"])
            assert "not served publicly" in msg(["area_m2"], where=[dict(column="zone", op="not_null")])
    # never public whatever its licence (title references, title types): refused by name
    q = LandQuery(out, "internal")
    for c in cat.PUBLIC_EXCLUDE:
        q.all_columns.append(c); q.meta[c] = dict(kind="published", meaning="m", sources=["parcels"], fit="fit", licence_cleared=True)
        try: ex.export(q, ["area_m2", c]); assert False
        except QueryError as e: assert "not exported" in str(e)


def test_export_rows_are_capped_and_come_in_parts():
    try: out = ladder_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import export as ex
    q = LandQuery(out, "public")
    keep = ex.MAX_EXPORT_ROWS, ex.MAX_EXPORT_ROWS_WIDE
    try:
        ex.MAX_EXPORT_ROWS, ex.MAX_EXPORT_ROWS_WIDE = 1, 1
        a = ex.export(q, ["area_m2"])
        assert (a["total"], a["count"], a["offset"], a["next_offset"], a["cap"]) == (2, 1, 0, 1, 1)
        assert "rows 1 to 1 of 2 matching; the rest: the same query with offset 1 (at most 1 rows a file)" in a["sidecar"]
        b = ex.export(q, ["area_m2"], offset=1)
        assert (b["count"], b["next_offset"]) == (1, None) and b["csv"].split("\r\n")[1].startswith("8,")
        assert a["csv"].split("\r\n")[1].startswith("7,")
    finally: ex.MAX_EXPORT_ROWS, ex.MAX_EXPORT_ROWS_WIDE = keep
    assert ex.export(q, ["area_m2"])["cap"] == 5000 and ex.export(q, q.columns[:21])["cap"] == 1000
    for off in (-1, 10**9, "x", True):
        try: ex.export(q, ["area_m2"], offset=off); assert False, off
        except QueryError as e: assert "offset" in str(e)


def test_the_same_export_gives_the_same_bytes():
    """Two services over two preparations of the same files, and the command line twice: the same CSV and sidecar."""
    import subprocess, export as ex
    try: o1, o2 = ladder_fixture(), ladder_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    cols = ["area_m2", "territorial_authority", "zone_class", "sa2_name", "ground_mean_m"]
    a, b = (ex.export(LandQuery(o, "public"), cols, region="09") for o in (o1, o2))
    assert (a["csv"], a["sidecar"]) == (b["csv"], b["sidecar"])
    files = []
    for o in (o1, o2):
        f = os.path.join(tempfile.mkdtemp(), "sites.csv")
        r = subprocess.run([sys.executable, "-m", "export", o, f, "--columns", ",".join(cols), "--region", "Wellington Region",
                            "--where", '[{"column": "area_m2", "op": ">", "value": 1}]'],
                           capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(__file__)))
        assert r.returncode == 0 and "1 of 1 parcels" in r.stdout, r.stderr
        files.append((open(f, "rb").read(), open(f + ".txt", "rb").read()))
    assert files[0] == files[1] and files[0][0].startswith(b"unit_id,appellation,block_id,area_m2")
    r = subprocess.run([sys.executable, "-m", "export", o1, os.path.join(tempfile.mkdtemp(), "x.csv"), "--columns", "nzdep_decile"],
                       capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(__file__)))
    assert r.returncode != 0 and "refused:" in r.stderr, r.stderr
    r = subprocess.run([sys.executable, "-m", "export", o1, os.path.join(tempfile.mkdtemp(), "x.csv"), "--columns", "area_m2", "--district", "Kapiti"],
                       capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(__file__)))
    assert r.returncode != 0 and "Kāpiti Coast District" in r.stderr, r.stderr


def test_the_mcp_server_offers_export_and_the_scoped_search():
    import importlib
    try: out = ladder_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    os.environ["LANDQ_RESULTS"] = out
    import server; importlib.reload(server)
    import asyncio
    tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
    assert "export" in tools and "district" in tools["search"].description and "check the district plan" in tools["export"].description
    r = server.export(["area_m2"], district="Kāpiti Coast District")
    assert r["count"] == 1 and "Information only, not advice" in r["sidecar"] and r["csv"].startswith("unit_id,")
    assert "unknown district" in server.export(["area_m2"], district="Kapiti")["error"]
    assert "cannot be a search condition" in server.export(["area_m2"], where=[dict(column="nzdep_decile", op="=", value=1)])["error"]
    assert server.search(district="047", columns=["area_m2"])["total"] == 1
    assert "scope" not in server.search(bbox=[0, 0, 1000, 1000])                       # current callers: as before


def test_the_free_workers_files_do_not_take_the_scope_columns():
    """The ladder's district and region are a scope of this service only: the free Worker's build (cells, meta.json)
    is what it was without them."""
    try: out = ladder_fixture()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    import contextlib, io, area_text
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "free"))
    import build_cells
    free = tempfile.mkdtemp()
    with contextlib.redirect_stdout(io.StringIO()): build_cells.main(out, free)
    meta = json.load(open(os.path.join(free, "meta.json"), encoding="utf-8"))
    cell = open(os.path.join(free, "cells", sorted(os.listdir(os.path.join(free, "cells")))[0]), encoding="utf-8").readline()
    for c in area_text.SCOPE_COLS:
        assert c not in meta["all_columns"] and c not in meta["column_kinds"] and f'"{c}"' not in cell, c


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
