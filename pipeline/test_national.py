import json
"""Tests for the national index (T-100) on small made-up parcels; no network. Run: python3 test_national.py"""
import os, sys
import numpy as np, pandas as pd
from rasterio.transform import from_origin
from shapely.geometry import box, Point, LineString, Polygon
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import national_index as N


def parcel(g, **p):
    return (g, dict(dict(id=1, titles=None, parcel_intent="DCDB"), **p), g.representative_point())


def test_tiles_cover_bounds_and_a_point_on_an_edge_belongs_to_one_tile():
    ts = N.tiles_for((1750000, 5420000, 1790000, 5430000))
    assert len(ts) == 2 and all(t[2] - t[0] == N.TILE for t in ts)
    edge = Point(ts[0][2], 5425000)
    assert sum(N.in_tile(edge, t) for t in ts) == 1


def test_selection_drops_roads_water_seabed_and_parcels_whose_point_is_elsewhere():
    t = (0, 0, 100, 100)
    f = lambda g, intent, i: dict(geometry=g.__geo_interface__, properties=dict(id=i, parcel_intent=intent))
    feats = [f(box(10, 10, 20, 20), "DCDB", 1), f(box(10, 30, 20, 40), "Road", 2), f(box(10, 50, 20, 60), "Hydro", 3),
             f(box(10, 70, 20, 80), "Common Marine and Coastal Area (Sec 237A(1)(b) RM Act)", 4),
             f(box(90, 10, 150, 20), "Fee Simple Title", 5)]           # most of it, and its point, in the next tile
    assert [p["id"] for _, p, _ in N.select_parcels(feats, t)] == [1]
    assert N.select_parcels(feats, t, region=box(50, 50, 60, 60)) == []


def test_vector_columns_measure_buildings_addresses_frontage_titles_and_coast():
    g = box(0, 0, 20, 30)                                               # 600 m², road along its south side
    p = parcel(g, titles="T1, T2, T9")
    roads = [(box(-50, -20, 70, 0), {})]
    bld = [(box(2, 2, 12, 12), dict(capture_source_to=1610582400000)),   # 100 m², inside
           (box(15, 25, 25, 35), dict(capture_source_to=1700000000000))]  # 100 m², a quarter inside: not counted
    adr = [(Point(5, 5), dict(full_address="3 A St", address_number=3, territorial_authority="X District")),
           (Point(6, 6), dict(full_address="1 A St", address_number=1, territorial_authority="X District")),
           (Point(50, 50), dict(full_address="far", address_number=0))]
    titles = {"T1": dict(type="Freehold"), "T2": dict(type="Cross lease")}
    coast = [(LineString([(0, -500), (100, -500)]), {})]
    r = N.vector_columns([p], roads, titles, bld, adr, coast)[0]
    assert r["area_m2"] == 600 and r["width_m"] == 20 and r["perimeter_m"] == 100
    assert r["building_count"] == 1 and r["building_m2"] == 125 and r["largest_building_m2"] == 100
    assert r["building_cover_pct"] == round(100 * 125 / 600, 1) and r["buildings_captured_to"] == "2023-11-14"
    assert r["address_count"] == 2 and r["address"] == "1 A St" and r["territorial_authority"] == "X District"
    assert 20 <= r["road_frontage_m"] <= 22                            # no neighbours given: up to 1 m up each side counts
    assert r["title_count"] == 3 and r["title_types"] == "Cross lease, Freehold" and r["titles_not_found"] == 1
    assert r["coast_distance_m"] == 500 and r["coast_over_10km"] is False
    far = N.vector_columns([p], [], {}, [], [], [(LineString([(0, -20000), (1, -20000)]), {})])[0]
    assert far["coast_distance_m"] is None and far["coast_over_10km"] is True and far["road_frontage_m"] == 0


def test_elevation_columns_from_cells_and_for_a_parcel_too_small_for_a_cell():
    T = from_origin(0, 100, 10, 10)                                    # 10 x 10 cells of 10 m
    Z = np.tile(np.arange(10, dtype=np.float32), (10, 1)) * 10 * np.tan(np.radians(10))   # a 10° slope to the east
    Z[:, :3] = 2.0                                                      # flat low ground on the west
    lid = np.ones(Z.shape, bool); lid[:, 8:] = False
    acc = np.arange(100, dtype=np.float32).reshape(10, 10) * 100; tr = np.zeros(Z.shape, bool); tr[9, 9] = True
    acc[3, 5] = 50000                                                   # the largest upslope area is not the highest cell
    big, east, tiny = box(0, 0, 20, 100), box(50, 0, 100, 100), box(41, 41, 44, 44)
    rows = N.elevation_columns([parcel(big), parcel(east), parcel(tiny)], Z, T, lid, acc, tr)
    b, e, t = rows
    assert b["ground_mean_m"] == 2 and b["flat_pct"] == 100 and b["low_lying_pct"] == 100 and b["ground_cells"] == 20
    assert b["ground_cells_pct"] == 100 and b["elevation_from"] == "cells" and b["lidar_pct"] == 100
    assert abs(e["slope_mean_deg"] - 10) < 0.2 and e["steep_pct"] == 0 and e["lidar_pct"] == 60
    assert e["upslope_area_max_m2"] == 50000 and e["upslope_truncated"] is False and e["flat_pct"] == 0
    acc[3, 5] = 0
    assert N.elevation_columns([parcel(east)], Z, T, lid, acc, tr)[0]["upslope_truncated"] is True   # from cell (9, 9)
    assert N.elevation_columns([parcel(box(54, 0, 66, 10))], Z, T, lid, acc, tr)[0]["ground_cells_pct"] == 100   # 2 cells, 1.2 by area
    Z3 = Z.copy(); Z3[:, 8:] = np.nan
    assert N.elevation_columns([parcel(east)], Z3, T, lid, acc, tr)[0]["ground_cells_pct"] == 60   # of its own cells, 3 of 5 columns have ground
    assert t["elevation_from"] == "point" and t["ground_cells"] == 0 and t["ground_mean_m"] == round(float(Z[5, 4]), 1)
    Z2 = Z.copy(); Z2[:, :3] = np.nan                                   # no ground under the west parcel
    assert N.elevation_columns([parcel(big)], Z2, T, lid, acc, tr)[0]["ground_mean_m"] is None


def test_repeated_records_are_kept_once_and_counted():
    f = lambda k, v: dict(properties=dict(id=k, v=v))
    out, rep, diff = N.once_each([f(1, "a"), f(2, "b"), f(1, "a"), f(2, "c"), f(None, "x"), f(None, "y")], "id")
    assert [x["properties"]["v"] for x in out] == ["a", "b", "x", "y"] and rep == 2 and diff == 1


def test_report_block_holds_the_whole_parcel_and_refuses_huge_ones():
    import parcel_report as R
    g = box(1000.3, 2000.7, 1062.0, 2031.0)
    x, y, size = R.block_for(g)
    assert x <= 1000.3 and y <= 2000.7 and x + size >= 1062 and y + size >= 2031 and size % 10 == 0
    assert box(x, y, x + size, y + size).contains(g.representative_point())
    try: R.block_for(box(0, 0, 3500, 10)); raise AssertionError("accepted")
    except SystemExit: pass


def test_report_page_shows_missing_values_as_not_known_and_never_zero():
    import report_page as P
    rep = dict(parcel_id=7, address="1 Test Road, Town", geometry=box(0, 0, 20, 30).__geo_interface__, buildings_nearby=[],
               values=dict(area_m2=600.0, easements_n=None, building_m2=0, upslope_area_truncated=False, rep_x=1.0, rep_y=2.0),
               lidar_surveys=dict(dem=[], dsm=[]), sources={})
    h = P.page(rep)
    assert "<title>1 Test Road, Town</title>" in h and "not known" in h and "600" in h
    row = lambda label: h.split(f"<dt>{label}</dt>")[1].split("</dd>")[0]
    assert "not known" in row("Easements") and row("Under buildings").count("0") >= 1 and "No" in row("Could be larger")
    assert "No LiDAR survey covers this parcel" in h


def test_a_gap_in_a_lidar_sheet_is_no_data_not_a_height():
    """T-107: the read the report uses (lidar_catalogue.read_sheets) never returns a sheet's -9999 as a height, and the
    second sheet fills only where the first has no data."""
    import tempfile, rasterio
    from lidar_catalogue import read_sheets
    d = tempfile.mkdtemp(); paths = []
    for k, (lo, val) in enumerate([(0, 5.0), (10, 7.0)]):
        a = np.full((20, 20), -9999, np.float32); a[:, lo:lo + 10] = val
        p = os.path.join(d, f"s{k}.tif"); paths.append(p)
        with rasterio.open(p, "w", driver="GTiff", height=20, width=20, count=1, dtype="float32", crs="EPSG:2193",
                           transform=from_origin(0, 20, 1, 1), nodata=-9999) as f: f.write(a, 1)
    out = read_sheets(paths, (-5, 0, 25, 20))
    assert np.nanmin(out) == 5.0 and np.isnan(out[:, :5]).all() and np.isnan(out[:, 25:]).all()
    assert (out[:, 5:15] == 5.0).all() and (out[:, 15:25] == 7.0).all()


def test_a_real_low_height_is_kept():
    from lidar_catalogue import no_data_to_nan
    assert no_data_to_nan(np.array([-101.5, -9999.0], np.float32), None)[0] == np.float32(-101.5)   # Martha pit, Waihi


def test_surface_model_rule_empties_only_below_99_pct():
    import overlays as ov
    r = {c: 1.0 for c in ov.DSM_COLUMNS}; r["ground_mean_m"] = 5.0
    assert ov.empty_without_dsm(dict(r), 99.5) == r
    e = ov.empty_without_dsm(dict(r), 98.0)
    assert all(e[c] is None for c in ov.DSM_COLUMNS) and e["ground_mean_m"] == 5.0


def test_frontage_counts_a_road_set_slightly_off_the_line_but_not_the_side_boundaries():
    g = box(0, 0, 20, 30)
    left, right = box(-20, 0, 0, 30), box(20, 0, 40, 30)
    road = box(-50, -20, 70, -0.25)                                     # 0.25 m off the lot line, as LINZ roads often are
    r = N.vector_columns([parcel(g, id=1)], [(road, {})], {}, [], [], [], neighbours=[(g, dict(id=1)), (left, dict(id=2)), (right, dict(id=3))])[0]
    assert 19.6 <= r["road_frontage_m"] <= 20.0, r["road_frontage_m"]


def run_tile(monkey_layers, Z=None, region=None, core=None, names=()):
    """index_tile on made-up LINZ data (no network): monkey_layers maps a layer name (or 'roads') to [(geometry, props)]."""
    monkey_layers.setdefault("land", [(box(-1e6, -1e6, 1e6, 1e6), dict(id=0))])
    from shapely.geometry import box as _box
    feat = lambda g, p: dict(geometry=g.__geo_interface__, properties=p)
    def fake_fetch(layer, bbox, cache, where="1=1"):
        key = "roads" if "Road" in where else layer
        return [feat(g, p) for g, p in monkey_layers.get(key, [])], dict(features=0)
    T = from_origin(-200, 1200, 10, 10)
    Zg = np.full((140, 140), 5.0, np.float32) if Z is None else Z
    keep = (N.fetch, N.elevation_grid, N.REGION_CORE, N.REGION_NAMES)
    N.fetch = fake_fetch
    N.elevation_grid = lambda tile: (Zg, T, [], np.ones(Zg.shape, bool), np.ones(Zg.shape, np.float32) * 100, np.zeros(Zg.shape, bool))
    N.REGION_CORE, N.REGION_NAMES = core, set(names)
    try: rows, prov = N.index_tile((0, 0, 1000, 1000), "/nonexistent", region)
    finally: N.fetch, N.elevation_grid, N.REGION_CORE, N.REGION_NAMES = keep
    return {r["parcel_id"]: r for r in rows}


def test_water_is_measured_not_guessed_from_names_or_titles():
    """T-113: a lake bed reads as water; reclaimed land named as a harbour bed, untitled and unaddressed, stays land."""
    lot = box(100, 100, 140, 140); lakebed = box(300, 300, 500, 500); reclaimed = box(600, 100, 700, 200)
    P = lambda i, app, intent="DCDB", titles=None: dict(id=i, appellation=app, parcel_intent=intent, titles=titles)
    rows = run_tile({"parcels": [(lot, P(1, "Lot 1 DP 1", "Fee Simple Title", "T1")), (lakebed, P(2, "Section 1 SO 518213", "Legalisation", "T2")),
                                 (reclaimed, P(3, "Part Bed Port Nicholson SO 31787"))],
                     "lakes": [(box(280, 280, 520, 520), dict(t50_fid=1))],
                     "land": [(box(-1000, -1000, 2000, 2000), dict(id=1))],
                     "titles": [(lot, dict(title_no="T1", status="LIVE", type="Freehold")), (lakebed, dict(title_no="T2", status="PRTC", type="Freehold"))]})
    assert rows[2]["title_types"] == "Freehold" and rows[2]["titles_not_found"] == 0   # partly cancelled is current, through index_tile
    assert set(rows) == {1, 2, 3}                                       # nothing dropped by its name or paperwork
    assert rows[2]["water_pct"] == 100 and rows[1]["water_pct"] == 0 and rows[3]["water_pct"] == 0


def test_water_is_the_area_of_sea_lakes_and_rivers_together_never_from_the_grid():
    """T-115: sea is outside the land outline; a part both lake and sea counts once; no elevation data is not water."""
    Z = np.full((140, 140), np.nan, np.float32)                           # no elevation data at all
    land = box(-500, -500, 600, 1500)                                       # sea east of x = 600
    P = lambda i: dict(id=i, parcel_intent="DCDB")
    rows = run_tile({"parcels": [(box(100, 100, 200, 200), P(1)), (box(620, 100, 720, 200), P(2)),   # 20 m offshore
                                 (box(540, 300, 640, 400), P(3)),           # 40% sea
                                 (box(400, 500, 700, 600), P(4)),           # under a lake (450-650) that runs over the sea edge (600)
                                 (box(100, 700, 200, 800), P(5))],          # half under a lake, half under a river
                     "land": [(land, dict(id=1))],
                     "lakes": [(box(450, 450, 650, 650), dict(t50_fid=1)), (box(100, 700, 150, 800), dict(t50_fid=2))],
                     "rivers": [(box(150, 700, 200, 800), dict())]}, Z=Z)
    assert rows[1]["water_pct"] == 0 and rows[3]["water_pct"] == 40
    assert rows[2]["water_pct"] is None                                     # wholly outside the outline: unknown (T-123)
    assert rows[4]["water_pct"] == 83.3                                     # 450-700 once: 250 of 300 (counted twice it would be 100)
    assert rows[5]["water_pct"] == 100 and rows[1]["ground_mean_m"] is None


def test_no_land_outline_means_water_unknown_not_sea():
    """T-117: where LINZ's land outline has nothing (the Chatham islets), water is empty, and the run does not stop."""
    rows = run_tile({"parcels": [(box(100, 100, 200, 200), dict(id=1, parcel_intent="DCDB"))], "land": []})
    assert rows[1]["water_pct"] is None


def test_the_cache_key_includes_the_fetch_detail_and_the_window():
    """T-117: the same layer and window at another detail, or another window, is a new download, never a cached one."""
    import tempfile, arcgis
    calls = []
    keep = (arcgis.query_all, dict(N.FETCH_OPTS))
    arcgis.query_all = lambda url, q, workers=1: calls.append(q.get("maxAllowableOffset")) or []
    try:
        d = tempfile.mkdtemp()
        N.fetch("land", (0, 0, 10, 10), d); N.fetch("land", (0, 0, 10, 10), d)          # cached the second time
        N.FETCH_OPTS["land"] = dict(workers=1, maxAllowableOffset=50); N.fetch("land", (0, 0, 10, 10), d)
        N.fetch("land", (0, 0, 20, 10), d)
    finally: arcgis.query_all, N.FETCH_OPTS = keep[0], keep[1]
    assert calls == [5, 50, 50], calls


def test_a_parcel_half_or_more_in_unconfirmed_sea_is_unknown_whatever_the_heights():
    """T-123, T-125: LINZ's outline leaves out rocks and islets, right by the shore as well as far out, and the elevation
    grid holds a flat sea surface there, so neither can tell a rock from the sea. Sea that no lake or river covers, on
    half the parcel or more, means unknown; under half is measured."""
    land = box(-500, -500, 300, 1500)                                       # sea east of x = 300
    Z = np.full((140, 140), -0.6, np.float32)                               # the sea surface, low everywhere
    P = lambda i: dict(id=i, parcel_intent="DCDB")
    rows = run_tile({"parcels": [(box(310, 110, 340, 140), P(1)),            # a rock 10 m off the outline, low "heights"
                                 (box(250, 200, 350, 300), P(2)),            # exactly half outside
                                 (box(247, 320, 347, 420), P(3)),            # 47% outside: measured
                                 (box(600, 600, 700, 700), P(4)),            # wholly outside, a river mouth over 55%
                                 (box(600, 800, 700, 900), P(5)),            # wholly outside, a river over 45%
                                 (box(240, 700, 400, 780), P(6)),           # 62.5% outside, a river over the sea part of 25 of it
                                 (box(240, 450, 300, 510), P(7))],           # wholly inside
                     "rivers": [(box(600, 600, 655, 700), dict()), (box(600, 800, 645, 900), dict()), (box(375, 700, 400, 780), dict())],
                     "land": [(land, dict(id=1))]}, Z=Z)
    assert rows[1]["water_pct"] is None and rows[2]["water_pct"] is None and rows[5]["water_pct"] is None
    assert rows[3]["water_pct"] == 47 and rows[4]["water_pct"] == 100 and rows[6]["water_pct"] == 62.5 and rows[7]["water_pct"] == 0


def test_region_margin_keeps_only_parcels_whose_district_is_the_regions():
    core = box(0, 0, 500, 1000); grown = box(0, 0, 1000, 1000)
    rows = run_tile({"parcels": [(box(100, 100, 150, 150), dict(id=1, parcel_intent="DCDB")),
                                 (box(600, 100, 650, 150), dict(id=2, parcel_intent="DCDB")),     # margin, nearest address elsewhere
                                 (box(600, 800, 650, 850), dict(id=3, parcel_intent="DCDB"))],    # margin, nearest address in the region
                     "addresses": [(Point(640, 160), dict(full_address="1 Beach Rd", address_number=1, territorial_authority="Horowhenua District")),
                                   (Point(640, 860), dict(full_address="2 Shore Rd", address_number=2, territorial_authority="Kāpiti Coast District"))]},
                    region=grown, core=core, names=["kapiti coast district"])
    assert set(rows) == {1, 3}
    # an island in the margin with no address within 1 km stays (Kapiti Island; T-115)
    island = run_tile({"parcels": [(box(900, 450, 950, 500), dict(id=4, parcel_intent="DCDB"))],
                       "addresses": [(Point(-900, 450), dict(full_address="9 Far Rd", address_number=9, territorial_authority="Horowhenua District"))]},
                      region=grown, core=core, names=["kapiti coast district"])
    assert set(island) == {4}


def test_frontage_counts_across_a_thin_strip_to_the_road():
    g = box(0, 0, 20, 30)
    strip = box(0, -0.2, 20, 0)                                          # a 0.2 m reserve strip between the lot and the road
    road = box(-50, -20, 70, -0.2)
    r = N.vector_columns([parcel(g, id=1)], [(road, {})], {}, [], [], [], neighbours=[(strip, dict(id=9)), (box(-20, 0, 0, 30), dict(id=2)), (box(20, 0, 40, 30), dict(id=3))])[0]
    assert 19.6 <= r["road_frontage_m"] <= 22.0, r["road_frontage_m"]   # never 0 across the strip
    assert 19.6 <= r["road_frontage_via_strip_m"] <= 22.0                # and reported as reached across a strip (T-113)
    r2 = N.vector_columns([parcel(g, id=1)], [(box(-50, -20, 70, -0.25), {})], {}, [], [], [], neighbours=[(box(-20, 0, 0, 30), dict(id=2))])[0]
    assert r2["road_frontage_via_strip_m"] == 0


def test_no_vesting_text_and_current_titles_in_every_fetch():
    import inspect
    assert "statutory_actions" not in N.LAYERS["parcels"][1]
    assert "PRTC" in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fetch_parcels.py")).read()
    assert N.plain("Kāpiti Coast District") == "kapiti coast district"


def test_surface_model_columns_cover_what_the_dsm_measures():
    import overlays as ov
    for c in ("open_ground_clear_pct", "winter_sun_hours_open_mean", "sky_view_pct", "roof_pitch_p50_deg", "canopy_gt3m_open_pct"):
        assert c in ov.DSM_COLUMNS
    assert "ground_mean_m" not in ov.DSM_COLUMNS and "slope_p50_deg" not in ov.DSM_COLUMNS


def test_partly_cancelled_titles_count_as_current_and_beds_are_not_land():
    f = lambda no, st: dict(properties=dict(title_no=no, status=st, type="Freehold"))
    assert set(N.current_titles([f("A", "LIVE"), f("B", "PRTC"), f("C", "CANC")])) == {"A", "B"}


def test_national_district_is_one_name_from_the_address_or_an_unambiguous_locality():
    """T-102, reviews 25 and 26: LINZ localities name every district they touch, so the parcel's address decides first,
    then a locality naming one district, then the nearest address within the limit, then the nearest address naming one
    of the locality's districts at any distance; never the combined string; and how each was decided."""
    P = lambda i: dict(id=i, parcel_intent="DCDB")
    A = lambda x, y, ta, i: (Point(x, y), dict(address_id=i, full_address=f"{i} Road", address_number=i, territorial_authority=ta))
    keep = N.ADDRESS_NEAR_M; N.ADDRESS_NEAR_M = 100.0
    try:
        rows = run_tile({"parcels": [(box(100, 100, 150, 150), P(1)),    # own address says Tasman, in a two-district locality
                                     (box(160, 100, 210, 150), P(2)),    # no address; the nearest naming one of the two is parcel 1's (a nearer one names neither)
                                     (box(100, 800, 150, 850), P(3)),    # two-district locality, no address near: unknown
                                     (box(500, 100, 550, 150), P(4)),    # single-district locality
                                     (box(800, 100, 850, 150), P(5)),    # "outside" by the locality, an address 45 m away in a city
                                     (box(800, 800, 850, 850), P(6)),    # "outside", nothing near: stays outside
                                     (box(500, 800, 550, 850), P(7))],   # its own address says another district than its locality: the address wins
                         "addresses": [A(125, 125, "Tasman District", 1), A(870, 125, "Napier City", 2), A(190, 160, "Buller District", 3), A(525, 825, "Wellington City", 4)],
                         "localities": [(box(0, 0, 400, 1000), dict(id=1, territorial_authority="Nelson City, Tasman District")),
                                        (box(400, 0, 700, 1000), dict(id=2, territorial_authority="Porirua City")),
                                        (box(700, 0, 1000, 1000), dict(id=3, territorial_authority=N.NO_DISTRICT))]})
    finally: N.ADDRESS_NEAR_M = keep
    d = {k: (r["territorial_authority"], r["district_from"]) for k, r in rows.items()}
    # 2: no own address, in a two-district locality: the nearest address within the limit; 3: none near: the nearest
    # address naming one of the locality's districts, however far; 7: its own address over its locality
    assert d == {1: ("Tasman District", "address"), 2: ("Buller District", "nearby address"), 3: ("Tasman District", "distant address"),
                 4: ("Porirua City", "locality"), 5: ("Napier City", "nearby address"), 6: (N.NO_DISTRICT, "outside"),
                 7: ("Wellington City", "address")}, d


def test_ground_share_is_of_the_whole_parcel_not_only_the_part_in_the_window():
    """Review 25: a parcel reaching past the elevation grid (a national park) reads the share of its area with ground,
    not 100."""
    Z = np.full((140, 70), 5.0, np.float32)                                 # the grid covers only x -200..500
    rows = run_tile({"parcels": [(box(0, 0, 400, 400), dict(id=1, parcel_intent="DCDB")),
                                 (box(0, 500, 1000, 900), dict(id=2, parcel_intent="DCDB")),
                                 (box(6, 456, 24, 474), dict(id=3, parcel_intent="DCDB")),      # 324 m² holding 1 cell centre: never judged by area
                                 (box(203, 453, 248, 498), dict(id=4, parcel_intent="DCDB"))]}, Z=Z)   # 2,025 m², 16 centres
    assert rows[1]["ground_cells_pct"] == 100 and 49 <= rows[2]["ground_cells_pct"] <= 51, rows[2]["ground_cells_pct"]
    assert rows[3]["ground_cells_pct"] == 100 and rows[4]["ground_cells_pct"] == 100, (rows[3]["ground_cells_pct"], rows[4]["ground_cells_pct"])


def test_the_national_merge_writes_nothing_unless_every_share_and_tile_is_there_once():
    import tempfile, json, pandas as pd, national_merge as M
    d = tempfile.mkdtemp(); tiles = [(0, 0, 1, 1), (1, 0, 2, 1)]
    def share(k, tile, ids, commit="c"):
        os.makedirs(f"{d}/s/{k}", exist_ok=True)
        pd.DataFrame(dict(parcel_id=ids, water_pct=[1.0] * len(ids), territorial_authority=["X"] * len(ids))).to_parquet(f"{d}/s/{k}/index.parquet")
        json.dump(dict(tiles=[dict(tile=list(tile))], built="2026", commit=commit, region=dict(districts="L")), open(f"{d}/s/{k}/provenance.json", "w"))
        json.dump(dict(seconds=1), open(f"{d}/s/{k}/run.json", "w"))
    share(0, tiles[0], [1, 2])
    for bad in ("missing", "duplicate", "commit", "tile"):
        share(1, tiles[1], {"missing": [3], "duplicate": [2, 3], "commit": [3], "tile": [3]}[bad],
              commit="other" if bad == "commit" else "c")
        if bad == "tile": json.dump(dict(tiles=[dict(tile=list(tiles[0]))], built="2026", commit="c", region={}), open(f"{d}/s/1/provenance.json", "w"))
        try: M.merge(f"{d}/s", f"{d}/out", 3 if bad == "missing" else 2, tiles); assert False, bad
        except SystemExit: assert not os.path.exists(f"{d}/out"), bad
    share(1, tiles[1], [3]); M.merge(f"{d}/s", f"{d}/out", 2, tiles)
    assert len(pd.read_parquet(f"{d}/out/index.parquet")) == 3


def test_published_results_hold_no_title_references_or_types():
    """T-106: public_strip drops titles and title_types from tables and from query rows, and keeps the count."""
    import tempfile, json, pandas as pd, public_strip
    d = tempfile.mkdtemp()
    pd.DataFrame(dict(unit_id=[1], titles=["WN1/1"], title_types=["Life Estate"], title_count=[1])).to_parquet(f"{d}/units.parquet")
    json.dump(dict(provenance=dict(titles=dict(url="u")), rows=[dict(unit_id=1, title_types="Life Estate", area_m2=5)]), open(f"{d}/q.json", "w"))
    public_strip.strip(d)
    assert list(pd.read_parquet(f"{d}/units.parquet").columns) == ["unit_id", "title_count"]
    assert "Life Estate" not in open(f"{d}/q.json").read() and json.load(open(f"{d}/q.json"))["provenance"]["titles"] == dict(url="u")
    rep = dict(values=dict(titles="WN1/1", title_types="Life Estate", title_count=1), provenance=dict(titles=dict(url="u")))
    assert public_strip.strip_json(rep) == dict(values=dict(title_count=1), provenance=dict(titles=dict(url="u")))   # the parcel report


def test_no_stage_grows_faster_than_the_data():
    """T-102: each stage timed on made-up suburbs of about 1,000, 2,000 and 4,000 parcels on a detailed coast; the growth
    (slope of log time against log parcels) must stay under scaling.MAX_SLOPE. The per-parcel water share that took hours
    on Auckland's coast measured 1.4 to 1.6 here; the fixed one about 1.0."""
    import scaling
    first = scaling.slopes(1000, repeats=2)
    if any(k >= scaling.MAX_SLOPE for k, _, _ in first.values()):   # timing on a busy machine is noisy: the lower of two measurements counts
        second = scaling.slopes(1000, repeats=3); first = {st: min(first[st], second[st]) for st in first}
    for stage, (k, t, ns) in first.items():
        assert k < scaling.MAX_SLOPE, f"{stage} grows as parcels^{k:.2f} ({ns}): too steep for the densest tiles"


def test_bulk_reads_geopackage_geometry_and_only_the_fields_named():
    """T-102: a GeoPackage geometry blob (header, envelope, WKB) gives the shape back; owner fields are never read."""
    import sqlite3, struct, tempfile, shapely, bulk
    g = shapely.Polygon([(0, 0), (10, 0), (10, 10)])
    blob = b"GP" + bytes([0, 1 << 1 | 1]) + struct.pack("<i", 2193) + struct.pack("<4d", 0, 10, 0, 10) + shapely.to_wkb(g)
    assert shapely.from_wkb(bulk.gpkg_wkb(blob)).equals(g)
    d = tempfile.mkdtemp(); con = sqlite3.connect(f"{d}/t.gpkg")
    con.execute("CREATE TABLE gpkg_geometry_columns (table_name, column_name)"); con.execute("INSERT INTO gpkg_geometry_columns VALUES ('t', 'shape')")
    con.execute("CREATE TABLE t (title_no, status, type, number_owners, estate_description, shape)")
    con.execute("INSERT INTO t VALUES ('WN1/1', 'LIVE', 'Freehold', 2, 'Fee Simple, 1/2 share', ?)", (blob,)); con.commit()
    cols, wkbs = bulk.read_gpkg(f"{d}/t.gpkg", bulk.LDS_LAYERS["titles"][1])
    assert set(cols) == {"title_no", "status", "type"} and cols["title_no"] == ["WN1/1"] and len(wkbs) == 1
    try: bulk.read_gpkg(f"{d}/t.gpkg", dict(x="missing_field")); assert False
    except RuntimeError: pass
    # title references never leave the bulk job: each parcel carries only its two counts (T-106)
    assert bulk.count_titles(["WN1/1, WN2/2", None, "WN9/9"], {"WN1/1", "WN9/9"}) == ([2, 0, 1], [1, 0, 0])
    P = lambda i, **k: dict(id=i, parcel_intent="DCDB", **k)
    rows = run_tile({"parcels": [(box(100, 100, 200, 200), P(1, title_count=2, titles_not_found=1)), (box(300, 100, 400, 200), P(2, title_count=0, titles_not_found=0))]})
    assert (rows[1]["title_count"], rows[1]["titles_not_found"], rows[2]["title_count"]) == (2, 1, 0)


def test_a_saved_half_is_reused_and_gives_the_same_rows():
    """T-102: with stages on, a tile built again reuses the half not being redone and comes out identical; redoing the
    elevation half takes new heights but leaves the vector half as saved, and the reverse."""
    import tempfile
    P = lambda i: dict(id=i, parcel_intent="DCDB")
    A = lambda ta: {"parcels": [(box(100, 100, 200, 200), P(1)), (box(550, 300, 650, 400), P(2)), (box(300, 600, 302, 602), P(3))],
                    "land": [(box(-500, -500, 600, 1500), dict(id=1))],
                    "addresses": [(Point(150, 150), dict(address_id=1, full_address="1 Road", address_number=1, territorial_authority=ta))]}
    keep = (N.STAGES, N.REDO); d = tempfile.mkdtemp()
    try:
        fresh = run_tile(A("Tasman District"))
        N.STAGES, N.REDO = d, {"vector", "elevation"}; first = run_tile(A("Tasman District"))
        assert first == fresh and len(os.listdir(d)) == 2
        assert not {"titles", "title_types"} & set(pd.read_parquet(os.path.join(d, "vector-0_0.parquet")).columns)   # T-106
        N.REDO = set(); again = run_tile(A("Nelson City"), Z=np.full((140, 140), 9.0, np.float32))   # other inputs: both halves still as saved
        for r in fresh.values(): r.pop("title_types")   # used inside a build only; never saved or published (T-106)
        assert again == fresh, [(k, c, again[k].get(c), fresh[k][c]) for k in fresh for c in fresh[k] if again[k].get(c) != fresh[k][c]][:5]
        N.REDO = {"elevation"}; e = run_tile(A("Nelson City"), Z=np.full((140, 140), 9.0, np.float32))
        assert e[1]["ground_mean_m"] == 9.0 and e[1]["territorial_authority"] == "Tasman District"
        N.REDO = {"vector"}; v = run_tile(A("Nelson City"), Z=np.full((140, 140), 3.0, np.float32))
        assert v[1]["ground_mean_m"] == 9.0 and v[1]["territorial_authority"] == "Nelson City"
        N.REDO = set(); other = A("Buller District"); other["parcels"] = other["parcels"][:2]   # other parcels than saved: worked out again
        o = run_tile(other, Z=np.full((140, 140), 4.0, np.float32))
        assert set(o) == {1, 2} and o[1]["ground_mean_m"] == 4.0 and o[1]["territorial_authority"] == "Buller District"
    finally: N.STAGES, N.REDO = keep


def test_lots_beside_a_huge_detailed_parcel_stay_fast():
    """T-102: 180 lots along a national park whose outline has 200,000 vertices (Fiordland: one tile took 31 minutes,
    as each lot's frontage, buildings and water thickened or cut the park's whole outline). With every shape first cut to
    the lot's surroundings this takes well under a second per ten lots."""
    import time
    xs = np.linspace(0, 6000, 200_000); edge = list(zip(xs, 196.1 + 0.05 * np.sin(xs / 3.1)))   # the lots' back boundary
    park = Polygon(edge + [(6000, 5000), (0, 5000)])
    lots = [box(x, 150, x + 20, 196) for x in range(0, 3600, 20)]
    parcels = [(g, dict(id=i + 2, parcel_intent="DCDB"), g.representative_point()) for i, g in enumerate(lots)] + [(park, dict(id=1), park.representative_point())]
    road = [(box(0, 120, 6000, 150), dict(parcel_intent="Road"))]
    nb = [(g, p) for g, p, _ in parcels]
    t0 = time.perf_counter()
    rows = N.vector_columns(parcels[:-1], road, {}, [(park.buffer(-50), dict(building_id=1))], [], [], (), nb)
    w = N.water_shares(parcels[:-1], [(park, dict())], [(box(-10, -10, 7000, 6000), dict())])
    assert time.perf_counter() - t0 < 3, time.perf_counter() - t0   # about 1 s now; the old code took about 9
    assert 20 <= rows[0]["road_frontage_m"] <= 21 and w[0] == 0


def test_overlap_keeps_a_rectangle_lying_on_the_shared_box():
    """A rectangular building inside a parcel fills its own box, so the shared box's edges lie on the building's: the
    box clip returned nothing and the building's area was lost (15 Nov build, parcel 3468632)."""
    import shapely
    parcel = Polygon([(0, 0), (100, 0), (100, 50), (0, 60)])
    # the real building and parcel (LINZ building 1995273 on parcel 3468632): clockwise, with an extra vertex on its top edge
    # exact coordinates: its top edge has a kink of 1e-8 m, which is what defeats the box clip
    real_b = Polygon([(1576323.06186805, 5185173.80810025), (1576326.81394941, 5185173.80810026), (1576326.81394941, 5185166.79949546),
                      (1576322.56631014, 5185166.79949546), (1576322.56631014, 5185173.80810026)])
    real_p = Polygon([(1576322.176, 5185193.808), (1576339.672, 5185193.808), (1576340.753, 5185146.799), (1576323.258, 5185146.799)])
    for pa, b in ((real_p, real_b), (parcel, box(10, 10, 14.25, 17.01)), (parcel, box(98, 40, 102, 45)), (parcel, box(0, 0, 5, 5))):
        assert abs(N.overlap(pa, b).area - pa.intersection(b).area) < 1e-6, (b.bounds, N.overlap(pa, b).area, pa.intersection(b).area)
    assert N.overlap(box(0, 0, 1, 1), box(1, 0, 2, 1)).area == 0 and N.overlap(box(0, 0, 1, 1), box(5, 5, 6, 6)).area == 0


def test_an_official_boundary_decides_the_district_before_any_address():
    """Review 26: with Stats NZ's boundaries a parcel takes the district its point lies in, whatever its address or
    locality say; a parcel beyond every boundary falls back to the address rules."""
    P = lambda i: dict(id=i, parcel_intent="DCDB")
    keep = N._OFFICIAL
    N._OFFICIAL = [(box(0, 0, 500, 1000), "Kāpiti Coast District"), (box(500, 0, 900, 1000), "Horowhenua District")]
    try:
        rows = run_tile({"parcels": [(box(100, 100, 150, 150), P(1)), (box(600, 100, 650, 150), P(2)), (box(950, 100, 990, 150), P(3))],
                         "addresses": [(Point(125, 125), dict(address_id=1, full_address="1 Road", address_number=1, territorial_authority="Horowhenua District")),
                                       (Point(970, 125), dict(address_id=2, full_address="2 Road", address_number=2, territorial_authority="Tararua District"))],
                         "localities": [(box(0, 0, 1000, 1000), dict(id=1, territorial_authority="Horowhenua District, Kapiti Coast District"))]})
    finally: N._OFFICIAL = keep
    d = {k: (r["territorial_authority"], r["district_from"]) for k, r in rows.items()}
    assert d == {1: ("Kāpiti Coast District", "boundary"), 2: ("Horowhenua District", "boundary"), 3: ("Tararua District", "address")}, d


def test_a_parcel_seaward_of_the_official_coast_takes_the_district_beside_it():
    """Review 27: Stats NZ puts the sea in "Area Outside Territorial Authority", so reclaimed land whose point lies
    seaward of its coastline read as in no district (10 Herd Street, Wellington). It takes the district it overlaps
    most, or the nearest within 100 m ("shore"); an island farther out stays outside, in one spelling."""
    P = lambda i: dict(id=i, parcel_intent="DCDB")
    keep = N._OFFICIAL
    N._OFFICIAL = [(box(0, 0, 500, 1000), "Wellington City"), (box(500, 0, 1000, 1000), "Area Outside Territorial Authority")]
    try:
        rows = run_tile({"parcels": [(box(480, 100, 540, 150), P(1)),    # reclaimed: its point is at sea, 20 m of it on land
                                     (box(550, 300, 600, 350), P(2)),    # 50 m off the coast
                                     (box(800, 500, 850, 550), P(3))]})  # an island 300 m out
    finally: N._OFFICIAL = keep
    d = {k: (r["territorial_authority"], r["district_from"]) for k, r in rows.items()}
    assert d == {1: ("Wellington City", "shore"), 2: ("Wellington City", "shore"), 3: (N.NO_DISTRICT, "boundary")}, d


def test_easements_and_covenants_are_counted_from_the_bulk_layer_and_unknown_without_it():
    """T-102: non-primary parcels overlapping a parcel by more than 1 m² are counted, as in the council builds; a sliver
    along an edge is not; without the bulk download the counts are unknown (None), never 0."""
    import tempfile
    P = lambda i: dict(id=i, parcel_intent="DCDB")
    layers = lambda: {"parcels": [(box(100, 100, 200, 200), P(1)), (box(300, 100, 400, 200), P(2))],
                      "nonprimary": [(box(110, 110, 130, 190), dict(id=11, parcel_intent="Easement")), (box(150, 150, 190, 190), dict(id=12, parcel_intent="Easement")),
                                     (box(100, 100, 200, 120), dict(id=13, parcel_intent="Covenant - Land")),
                                     (box(399.99, 100, 420, 200), dict(id=14, parcel_intent="Easement"))]}   # touches parcel 2 by 0.001 x 100 m
    keep = N.BULK; d = tempfile.mkdtemp(); open(os.path.join(d, "nonprimary.parquet"), "w").close()
    try:
        N.BULK = d; rows = run_tile(layers())
        N.BULK = None; none = run_tile(layers())
    finally: N.BULK = keep
    assert (rows[1]["easements_n"], rows[1]["land_covenants_n"], rows[2]["easements_n"]) == (2, 1, 0)
    assert none[1]["easements_n"] is None and none[1]["land_covenants_n"] is None


def test_a_monthly_build_publishes_itself_only_if_nothing_moved_too_far():
    import pandas as pd
    from national_compare import compare
    n = 2000
    old = pd.DataFrame(dict(parcel_id=range(n), area_m2=[600.0 + i for i in range(n)], address=[f"{i} Street" for i in range(n)],
                            territorial_authority=["Hutt City"] * 1000 + ["Porirua City"] * 1000, water_pct=[0.0] * n))
    ok = lambda new: all(p for _, p, _ in compare(old, new))
    new = pd.concat([old, old.tail(20).assign(parcel_id=lambda d: d.parcel_id + n)], ignore_index=True)   # 1% new parcels
    new.loc[:30, "area_m2"] += 50   # a few resurveyed
    assert ok(old) and ok(new)
    assert not ok(old.head(1900))                                                   # 5% of parcels gone
    assert not ok(old.drop(columns="water_pct"))                                    # a column lost
    assert not ok(old.assign(water_pct=[None] * 100 + [0.0] * (n - 100)))           # unknowns up 5 points
    assert not ok(old.assign(area_m2=old.area_m2 * 1.5))                            # every area changed
    assert not ok(old.assign(address=old.address.where(old.parcel_id >= 200, "x")))  # 10% of addresses changed
    assert not ok(old.assign(territorial_authority=["Hutt City"] * 1100 + ["Porirua City"] * 900))   # a district moved


def test_kinds_of_parcel_missing_from_the_export_come_from_the_service():
    """T-102: LINZ's export of layer 50823 holds no road or hydro parcels; they are taken from the service, replacing any
    the export has of that kind, so none is held twice."""
    import bulk, shapely
    from shapely.geometry import mapping
    cols = dict(id=[1, 2, 3], parcel_intent=["DCDB", "Road", "Hydro"], appellation=["Lot 1", "Road 1 (old)", "Hydro 1"])
    wkbs = [shapely.to_wkb(box(i, 0, i + 1, 1)) for i in range(3)]
    asked = {}
    def fake_blocks(url, fields, key, step=80_000, where="1=1"):
        asked["where"] = where
        return [dict(geometry=mapping(box(5, 0, 6, 1)), properties=dict(id=2, parcel_intent="Road", appellation="Road 1")),
                dict(geometry=mapping(box(7, 0, 8, 1)), properties=dict(id=4, parcel_intent="Road", appellation="Road 2")),
                dict(geometry=mapping(box(9, 0, 10, 1)), properties=dict(id=3, parcel_intent="Road", appellation="Hydro 1 as road"))]
    keep = bulk.blocks; bulk.blocks = fake_blocks
    try: out, w, n = bulk.add_from_service(cols, wkbs, {"Road"})
    finally: bulk.blocks = keep
    assert asked["where"] == "parcel_intent IN ('Road')" and n == 2
    assert out["id"] == [1, 3, 2, 4] and out["appellation"] == ["Lot 1", "Hydro 1", "Road 1", "Road 2"] and len(w) == 4
    # every kind the service holds is compared, even one the export lacks entirely (348 parcels, review 27)
    out, short = bulk.intent_check(["DCDB"] * 1000 + ["Road"] * 5, fail=False, service={"DCDB": 1000, "Road": 5, "Vesting on Deposit for Road": 1})
    assert set(short) == {"Vesting on Deposit for Road"} and out["DCDB"] == (1000, 1000)
    try: bulk.intent_check(["DCDB"] * 1000, service={"DCDB": 1000, "Vesting on Deposit for Road": 1}); assert False
    except SystemExit: pass
    assert bulk.intent_check(["DCDB"] * 1000, service={"DCDB": 1000})[1] == {}


def test_a_capture_date_reads_the_same_from_the_service_and_the_export():
    """T-102: the services give building capture dates in milliseconds, LINZ's export as '2021-01-27' (run 43818905767)."""
    ms = N._ms("2021-01-27")
    assert N._date(ms) == "2021-01-27" and N._ms(ms) == ms and N._ms(None) is None and N._ms("") is None
    assert N._date(N._ms("2021-01-27T00:00:00Z")) == "2021-01-27"
    lot = box(0, 0, 40, 40)
    for b in ({"capture_source_to": "2021-01-27"}, {"capture_source_to": N._ms("2021-01-27")}):
        rows = run_tile({"parcels": [(lot, dict(id=1, parcel_intent="DCDB", appellation="Lot 1 DP 1"))],
                         "buildings": [(box(10, 10, 20, 20), dict(building_id=1, use_="House", **b)), (box(22, 22, 30, 30), dict(building_id=2, use_="House", capture_source_to=None))]})
        assert rows[1]["buildings_captured_to"] == "2021-01-27" and rows[1]["building_count"] == 2


def test_a_parcel_report_holds_no_title_references_or_types():
    """T-110 (review 22): report.json takes the compiled row's values, less titles and title types; the count stays."""
    import parcel_report as R
    v = R.report_values(dict(unit_id=np.int64(7), titles="WN1/1, WN2/2", title_types="Life Estate", title_count=np.int64(2), area_m2=float("nan")))
    assert v == dict(unit_id=7, title_count=2, area_m2=None) and type(v["unit_id"]) is int


def test_an_address_over_several_parcels_asks_which_one():
    """T-110 (review 22): the report no longer takes the first parcel under an address; it lists them."""
    import parcel_report as R
    pt = lambda x, y: dict(geometry=dict(type="Point", coordinates=[x, y]), properties=dict(full_address="1 Main Street"))
    par = lambda i, app, intent="DCDB": dict(geometry=None, properties=dict(id=i, appellation=app, parcel_intent=intent))
    def fake(url, **kw):
        if url == R.ADDRESSES: return [pt(1, 1), pt(5, 5)]
        return {"1,1": [par(10, "Lot 1 DP 9"), par(99, "Road", "Road")], "5,5": [par(11, "Lot 2 DP 9")]}[kw["geometry"]]
    keep = R.q; R.q = fake
    try:
        try: R.find_parcel(address="1 Main Street"); assert False
        except SystemExit as e: assert "2 parcels" in str(e) and "10 (Lot 1 DP 9)" in str(e) and "99" not in str(e)
        R.q = lambda url, **kw: [pt(1, 1)] if url == R.ADDRESSES else [par(10, "Lot 1 DP 9"), par(99, "Road", "Road")]
        assert R.find_parcel(address="1 Main Street")[0] == 10
    finally: R.q = keep


def test_the_report_warns_when_ground_and_surface_come_from_different_surveys():
    """T-110 (review 22, finding 19): Waiau had a 2016–17 ground model under a 2013 surface model, with no warning."""
    import report_page as P
    sv = lambda t, a, b, pct=100.0: dict(survey=t, flown_from=a, flown_to=b, producer="P", licensor="L", share_pct=pct)
    rep = dict(parcel_id=7, address="1 Test Road", geometry=box(0, 0, 20, 30).__geo_interface__, buildings_nearby=[],
               values=dict(area_m2=600.0, rep_x=1.0, rep_y=2.0), sources={},
               lidar_surveys=dict(dem=[sv("Canterbury 2016-2017", "2016-11-01", "2017-03-01")], dsm=[sv("Canterbury 2013", "2013-01-01", "2013-06-01")]))
    h = P.page(rep)
    assert "Two surveys." in h and "2016–2017" in h and "trees) in 2013" in h
    rep["lidar_surveys"]["dsm"] = [sv("Canterbury 2016-2017", "2016-11-01", "2017-03-01")]
    assert "Two surveys." not in P.page(rep)
    rep["lidar_surveys"]["dsm"] = []                                     # no surface model: nothing to compare
    assert "Two surveys." not in P.page(rep)


def test_the_council_survey_tells_a_dataset_licence_from_none():
    """T-35: a Creative Commons licence written on the item counts; a blank one or 'all rights reserved' does not."""
    from council_survey import licence_class
    assert licence_class("<p>This work is licensed under a Creative Commons Attribution 4.0 International licence</p>", "") == "dataset licence"
    assert licence_class("CC-BY 4.0", "") == "dataset licence" and licence_class("", "Licensed CC BY 4.0, Greater Wellington") == "dataset licence"
    assert licence_class("", "") == "none stated" and licence_class("Copyright 2024 Council. All rights reserved.", "") == "restricted"
    assert licence_class("See our terms of use on the website.", "") == "other"
    assert licence_class("Creative Commons Attribution 4.0 New Zealand (CC BY 4.0) non-commercial licence", "") == "non-commercial or no-derivatives"
    assert licence_class("Creative Commons Attribution-NoDerivatives 4.0 International License", "") == "non-commercial or no-derivatives"
    assert licence_class("Creative Commons Attribution-ShareAlike 4.0 International License", "") == "share-alike"
    assert licence_class("provided under the Creative Commons Attribution 4.0 International licence. You are not permitted to copy or republish any "
                         "substantial amount of the information from this website without the prior written consent of Auckland Council", "") == "open licence with a restricting clause"
    from council_survey import in_nz
    assert in_nz([[174.6, -41.4], [175.0, -41.1]]) and not in_nz([[-180, -90], [180, 90]]) and not in_nz([[-95, 41], [-90, 43]]) and not in_nz(None)


def test_buildings_are_unknown_where_no_outline_reaches_the_tile():
    """Service review (16 Nov): LINZ's outlines do not reach the Chathams, where every parcel read 0 buildings; with no
    outline anywhere in a tile the building columns are empty, while a tile with outlines keeps its 0s."""
    lot, other = box(0, 0, 40, 40), box(300, 300, 340, 340)
    P = lambda i: dict(id=i, parcel_intent="DCDB", appellation=f"Lot {i} DP 1")
    none = run_tile({"parcels": [(lot, P(1)), (other, P(2))]})
    assert all(none[1][k] is None for k in N.BUILDING_COLS)
    some = run_tile({"parcels": [(lot, P(1)), (other, P(2))], "buildings": [(box(310, 310, 320, 320), dict(building_id=1, use_="House", capture_source_to=None))]})
    assert some[1]["building_count"] == 0 and some[1]["building_m2"] == 0 and some[2]["building_count"] == 1


def test_width_does_not_depend_on_the_order_of_the_vertices():
    """Review 27: parcel 5082989 read 3.24 m wide from the service and 4.57 m from the export, the same four corners in
    the other order: two smallest rectangles tie and the vertex order picked one."""
    pts = [(0, 0), (6, 0), (6.5, 3.2), (0.5, 3.4)]
    a, b = Polygon(pts), Polygon(pts[::-1])
    P = lambda i: dict(id=i, parcel_intent="DCDB")
    ra = run_tile({"parcels": [(a, P(1))]})[1]["width_m"]; rb = run_tile({"parcels": [(b, P(1))]})[1]["width_m"]
    assert ra == rb, (ra, rb)
    for k in range(4):   # every starting corner too
        r = pts[k:] + pts[:k]
        assert run_tile({"parcels": [(Polygon(r), P(1))]})[1]["width_m"] == ra


def test_a_parcel_takes_the_zone_covering_most_of_it_where_a_council_publishes_zoning():
    """T-38: the zone with the largest share of the parcel, its share and a broad class, and the plan it comes from;
    empty where no published zoning reaches the parcel. Zoning review (18 Nov): only the parcel's own council's zones
    count (a neighbour's layer reaching over the boundary is ignored), duplicate polygons are not counted twice, and a
    zone covering under half the parcel sets nothing."""
    import tempfile, json, pyarrow as pa, pyarrow.parquet as pq, shapely, zoning as ZN
    d = tempfile.mkdtemp()
    zs = [(box(0, 0, 130, 500), "Christchurch City", "Residential Suburban"), (box(0, 0, 130, 500), "Christchurch City", "Residential Suburban"),   # a duplicate
          (box(130, 0, 500, 500), "Christchurch City", "Open Space Community Parks"),
          (box(500, 0, 1000, 500), "Selwyn District", "Rural Zone"),          # Selwyn's layer reaching into Christchurch
          (box(0, 600, 1000, 1000), "Christchurch City", "Industrial General")]
    pq.write_table(pa.table(dict(district=[z[1] for z in zs], zone=[z[2] for z in zs], wkb=pa.array([shapely.to_wkb(z[0]) for z in zs], pa.binary()),
                                 xmin=[z[0].bounds[0] for z in zs], ymin=[z[0].bounds[1] for z in zs], xmax=[z[0].bounds[2] for z in zs], ymax=[z[0].bounds[3] for z in zs])),
                   os.path.join(d, "zoning.parquet"))
    json.dump({"Christchurch City": dict(plan="Christchurch District Plan", licence="CC BY 4.0", url="https://example/zones")}, open(os.path.join(d, "zoning.json"), "w"))
    P = lambda i: dict(id=i, parcel_intent="DCDB")
    keep = (N.BULK, N._OFFICIAL)
    try:
        N.BULK = d; N._OFFICIAL = [(box(-10, -10, 1010, 1010), "Christchurch City")]
        rows = run_tile({"parcels": [(box(100, 100, 140, 140), P(1)),       # 75% residential
                                     (box(600, 100, 640, 140), P(2)),       # in Christchurch, under Selwyn's layer only
                                     (box(300, 560, 340, 620), P(3))]})     # 20 m of 60 m in the industrial zone (33%)
    finally: N.BULK, N._OFFICIAL = keep
    assert (rows[1]["zone"], rows[1]["zone_share_pct"], rows[1]["zone_class"], rows[1]["zone_plan"]) == ("Residential Suburban", 75.0, "residential", "Christchurch District Plan")
    assert rows[2]["zone"] is None and rows[2]["zone_share_pct"] is None
    assert rows[3]["zone"] is None
    assert ZN.zone_class("Specific Purpose (School)") == "special purpose" and ZN.zone_class("OS8") == "open space" and ZN.zone_class("") is None
    assert ZN.zone_class("Transport") == "infrastructure" and ZN.zone_class("Industrial Park") == "industrial" and ZN.zone_class("Village") == "residential"
    assert rows[1]["zone_standard"] is None   # Christchurch's own zone name: no Standards zone guessed (T-133)
    assert ZN.zone_standard("GRZ") == "General Residential Zone" and ZN.zone_standard("Residential Medium Density") == "Medium Density Residential Zone"
    assert ZN.zone_standard("Special Purpose - Port Zone") == "Port Zone" and ZN.zone_standard("Māori Purpose - Rural") == "Māori Purpose Zone"
    assert ZN.zone_standard("Specific Purpose (Lyttelton Port)") is None and ZN.zone_standard("Urban Residential 2 Zone") is None and ZN.zone_standard("") is None
    assert ZN.zone_class("Rural 1 deferred Heavy Industrial") == "rural" and ZN.zone_class("Haumoana Te Awanga Deferred Residential") == "residential"
    assert ZN.tidy("Medium_Density_ResidentialMedium_Density_Residential") == "Medium Density Residential"

def test_the_bulk_count_check_passes_layers_without_counts_and_stops_a_short_one():
    """Zoning review (18 Nov): the manifest's zoning entry has no record counts, and the check after the download
    crashed on it (KeyError), which would have stopped every national build."""
    import bulk
    ok = dict(addresses=dict(records=1000, service_records=1010), zoning=dict(councils=12, failed=[]),
              parcels=dict(records=5, service_records=None), nonprimary=dict(records=7, service_records=None))
    bulk.check_counts(ok)
    try: bulk.check_counts(dict(addresses=dict(records=500, service_records=1000))); assert False
    except SystemExit: pass


def test_hazard_shares_count_only_the_councils_own_mapped_areas_and_are_empty_where_none_is_mapped():
    """T-128: the share of the parcel in its council's flood (or coastal) area; 0 where the council maps one and the
    parcel lies outside; empty where it maps none; overlapping areas counted once; a neighbour's area ignored."""
    import tempfile, json, pyarrow as pa, pyarrow.parquet as pq, shapely
    d = tempfile.mkdtemp()
    hz = [(box(0, 0, 120, 500), "Taupo District", "flood"), (box(0, 0, 120, 500), "Taupo District", "flood"),   # overlapping copies
          (box(500, 0, 1000, 1000), "Rotorua District", "flood")]                                              # a neighbour's area
    pq.write_table(pa.table(dict(district=[h[1] for h in hz], kind=[h[2] for h in hz], wkb=pa.array([shapely.to_wkb(h[0]) for h in hz], pa.binary()),
                                 xmin=[h[0].bounds[0] for h in hz], ymin=[h[0].bounds[1] for h in hz], xmax=[h[0].bounds[2] for h in hz], ymax=[h[0].bounds[3] for h in hz])),
                   os.path.join(d, "hazards.parquet"))
    json.dump({"Taupo District|flood": dict(district="Taupo District", kind="flood", label="Taupō District Plan: Flood Hazard Area, 1% AEP", urls=[], licence="CC BY 4.0")},
              open(os.path.join(d, "hazards.json"), "w"))
    P = lambda i: dict(id=i, parcel_intent="DCDB")
    keep = (N.BULK, N._OFFICIAL)
    try:
        N.BULK = d; N._OFFICIAL = [(box(-10, -10, 1010, 1010), "Taupo District")]
        rows = run_tile({"parcels": [(box(100, 100, 140, 140), P(1)), (box(300, 100, 340, 140), P(2)), (box(600, 100, 640, 140), P(3))]})
    finally: N.BULK, N._OFFICIAL = keep
    assert (rows[1]["flood_area_pct"], rows[1]["flood_area"]) == (50.0, "Taupō District Plan: Flood Hazard Area, 1% AEP")
    assert rows[2]["flood_area_pct"] == 0.0 and rows[3]["flood_area_pct"] == 0.0     # outside Taupō's area; Rotorua's not counted
    assert rows[1]["coastal_area_pct"] is None and rows[1]["coastal_area"] is None  # Taupō maps no coastal area


def test_a_hazard_layer_of_lines_or_with_no_areas_fails_its_source_instead_of_vanishing():
    """Hazard review (21 Nov): Far North's erosion zones are lines; they were dropped without notice while the label still
    named them. A source with a non-polygon layer, or a layer yielding no areas, is now recorded as failed."""
    import tempfile, arcgis, hazards as H
    from shapely.geometry import mapping
    keep = (arcgis._get, arcgis.query_all)
    gt = {"https://x/lines/0": "esriGeometryPolyline", "https://x/empty/0": "esriGeometryPolygon", "https://x/ok/0": "esriGeometryPolygon"}
    arcgis._get = lambda u, params=None, timeout=None, **k: {"geometryType": gt[u]}
    arcgis.query_all = lambda u, q, workers=1, page_size=None: [] if "empty" in u else [dict(geometry=mapping(box(0, 0, 10, 10)), properties=dict(Shape__Area=100.0))]
    try:
        src = [dict(district="A", kind="coastal", label="a", urls=["https://x/ok/0", "https://x/lines/0"], licence="CC BY 4.0"),
               dict(district="B", kind="flood", label="b", urls=["https://x/empty/0"], licence="CC BY 4.0"),
               dict(district="C", kind="flood", label="c", urls=["https://x/ok/0"], licence="CC BY 4.0")]
        m = H.fetch_all(tempfile.mkdtemp(), src)
    finally: arcgis._get, arcgis.query_all = keep
    assert "esriGeometryPolyline" in m["A|coastal"]["failed"] and "no areas" in m["B|flood"]["failed"] and not m["C|flood"].get("failed")


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)


def test_the_council_survey_writes_topics_as_a_list(tmp_path, monkeypatch):
    import council_survey as cs
    item = dict(id="a", title="Flood", owner="o", url="https://x.govt.nz/arcgis/rest/services/F/0", extent=[[174, -41], [175, -40]],
                licenseInfo="CC BY 4.0", accessInformation="A Council")
    monkeypatch.setattr(cs, "search", lambda q: [item] if q in ("flood hazard", "zoning") else [])
    cs.main(str(tmp_path))
    rows = json.load(open(tmp_path / "council_layers.json"))
    assert rows[0]["topics"] == ["flood", "zoning"]


def _hz_src(*keys): return [dict(district=d, kind="flood", label=f"{d} flood area", urls=[d], licence="CC BY 4.0") for d in keys]


def _hz_month(out, answers, now):
    import hazards as H
    def read(s):
        a = answers[s["district"]]
        if isinstance(a, Exception): raise a
        return a
    return H.fetch_all(out, _hz_src("A", "B"), read=read, now=now)


HZ1 = dict(A=[box(0, 0, 100, 100), box(200, 0, 300, 100)], B=[box(0, 0, 50, 50)])


def test_hazard_refetch_keeps_a_failed_empty_or_halved_source_and_takes_a_changed_one(tmp_path):
    """T-134 follow-up: a council hazard source that fails, reads empty or shrinks under half keeps last month's areas,
    marked stale; a changed but plausible one is taken; the other source is unaffected."""
    import pyarrow.parquet as pq
    d = str(tmp_path); _hz_month(d, HZ1, "2026-11-03T00:00:00Z")
    for bad, word in [(RuntimeError("HTTP 500"), "500"), ([], "no areas"), ([box(0, 0, 40, 100)], "shrunk"), ([box(0, 0, 10, 10), box(0, 0, 10, 10)], "m2 of area")]:
        m = _hz_month(d, dict(HZ1, A=bad), "2026-12-03T00:00:00Z")
        assert m["A|flood"]["stale"]["since"].startswith("2026-12-03") and word in m["A|flood"]["stale"]["reason"], m["A|flood"]
        assert m["A|flood"]["fetched"].startswith("2026-11-03") and m["A|flood"]["features"] == 2 and not m["B|flood"].get("stale")
        assert pq.read_table(f"{d}/hazards.parquet").column("district").to_pylist().count("A") == 2
    m = _hz_month(d, dict(HZ1, A=[box(0, 0, 150, 100)]), "2027-01-03T00:00:00Z")   # one area, but more ground: accepted
    assert not m["A|flood"].get("stale") and m["A|flood"]["features"] == 1


def test_hazard_refetch_reads_last_month_from_another_folder_and_labels_kept_areas_as_of(tmp_path):
    """The national build fetches into a fresh folder: last month's areas come from LQ_HAZARDS_PREV (or prev=)."""
    import hazards as H
    from national_index import overlap
    old, new = str(tmp_path / "old"), str(tmp_path / "new")
    _hz_month(old, HZ1, "2026-11-03T00:00:00Z")
    def read(s):
        if s["district"] == "A": raise RuntimeError("down")
        return HZ1[s["district"]]
    m = H.fetch_all(new, _hz_src("A", "B"), read=read, now="2026-12-03T00:00:00Z", prev=old)
    assert m["A|flood"].get("stale") and len(H.load(os.path.join(new, "hazards.parquet"))) == 3
    cols = H.hazard_columns([(box(0, 0, 10, 10), None, None)] * 2, H.load(os.path.join(new, "hazards.parquet")), m, overlap, ["A", "B"])
    assert cols[0]["flood_area_pct"] == 100.0 and "A flood area (as of 2026-11-03" in cols[0]["flood_area"]
    assert cols[1]["flood_area"] == "B flood area"


def test_hazard_refetch_with_nothing_to_keep_fails_the_source_as_before(tmp_path):
    m = _hz_month(str(tmp_path), dict(HZ1, A=RuntimeError("down")), "2026-11-03T00:00:00Z")
    assert m["A|flood"]["failed"] and not m["B|flood"].get("failed")


# T-134 follow-up: national.yml fetches the last successful run's hazard areas (artifact hazards-prev) before bulk.py,
# for keep_last, and keeps its own for the next run

WORKFLOW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".github", "workflows", "national.yml")


def _job_steps(path, job):
    """The steps of one job of a workflow, read by indentation (the test venv has no YAML parser): [dict(name, uses,
    run, text)], in order. With PyYAML installed the whole file is also parsed and must agree."""
    lines = open(path).read().split("\n")
    i = lines.index("jobs:"); i = lines.index(f"  {job}:", i)
    end = next((k for k in range(i + 1, len(lines)) if lines[k][:3].strip() and not lines[k].startswith("   ")), len(lines))
    s = lines.index("    steps:", i, end)
    steps, cur = [], None
    for ln in lines[s + 1:end]:
        if ln.startswith("      - "): cur = [ln[8:]]; steps.append(cur)
        elif cur is not None and (ln.startswith("        ") or not ln.strip()): cur.append(ln[8:])
        elif ln.strip() and not ln.strip().startswith("#"): break
    out = []
    for body in steps:
        text = "\n".join(body); d = dict(text=text, name=None, uses=None, run=None)
        for k, ln in enumerate(body):
            for key in ("name", "uses"):
                if ln.startswith(key + ":"): d[key] = ln.split(":", 1)[1].strip()
            if ln.startswith("run:"):
                first = ln[4:].strip()
                d["run"] = "\n".join(b[2:] for b in body[k + 1:] if b.startswith("  ") or not b.strip()).strip() + "\n" if first == "|" else first
        out.append(d)
    try:
        import yaml
    except ImportError:
        return out
    parsed = yaml.safe_load(open(path))["jobs"][job]["steps"]
    assert [(p.get("name"), p.get("uses"), p.get("run")) for p in parsed] == [(d["name"], d["uses"], d["run"]) for d in out]
    return out


def _prev_step(steps):
    found = [k for k, st in enumerate(steps) if st["run"] and "LQ_HAZARDS_PREV=" in st["run"]]
    assert len(found) == 1, "one step sets LQ_HAZARDS_PREV"
    return found[0]


def test_national_workflow_fetches_last_runs_hazards_before_bulk_and_keeps_its_own():
    steps = _job_steps(WORKFLOW, "bulk")
    k = _prev_step(steps)
    bulk = next(j for j, st in enumerate(steps) if st["run"] and "bulk.py" in st["run"])
    pip = next(j for j, st in enumerate(steps) if st["run"] and "pip install" in st["run"])
    keep = [j for j, st in enumerate(steps) if "name: hazards-prev" in st["text"]]
    assert len(keep) == 1, "one step uploads hazards-prev"
    up = steps[keep[0]]
    assert pip < k < bulk < keep[0], (pip, k, bulk, keep[0])
    # the artifact: only the two hazards files, kept 90 days, uploaded only when bulk.py wrote both
    assert (up["uses"] or "").startswith("actions/upload-artifact@")
    assert "bulk/hazards.parquet" in up["text"] and "bulk/hazards.json" in up["text"] and "path: bulk/\n" not in up["text"]
    assert "retention-days: 90" in up["text"]
    assert "if: hashFiles('bulk/hazards.parquet') != '' && hashFiles('bulk/hazards.json') != ''" in up["text"]
    st = steps[k]
    assert "gh run list" in st["run"] and "-w national.yml" in st["run"] and "--status success" in st["run"] and "-L 5" in st["run"]
    assert '-b "$BRANCH"' in st["run"] and "default_branch" in st["text"]
    assert "gh run download" in st["run"] and "-n hazards-prev" in st["run"]
    assert "release" not in st["run"]   # no releases (option c, 4 Dec)
    assert "${{ github.token }}" in st["text"] and "GH_TOKEN" in st["text"] and "${{ github.repository }}" in st["text"]
    assert "secrets." not in st["text"] and "secrets." not in up["text"]
    assert "continue-on-error" not in st["text"]   # the step itself never fails: it says why and goes on
    assert "$GITHUB_WORKSPACE/prev-hazards" in st["run"]   # outside bulk/, which is uploaded
    # only the bulk job fetches or keeps them; nothing else in the workflow changes for it
    for job in ("share", "merge", "districts"):
        assert not any("LQ_HAZARDS_PREV" in (s["run"] or "") or "hazards-prev" in s["text"] for s in _job_steps(WORKFLOW, job))


def _run_prev_step(tmp_path, gh_body, run_id="900"):
    """Run the workflow step's own script with a stand-in for gh (its calls logged to calls.txt): the lines it adds to
    $GITHUB_ENV, its log, and the folder."""
    import subprocess
    script = _job_steps(WORKFLOW, "bulk")[_prev_step(_job_steps(WORKFLOW, "bulk"))]["run"]
    bin_ = tmp_path / "bin"; bin_.mkdir(); ws = tmp_path / "ws"; ws.mkdir(); env_file = tmp_path / "env"; env_file.write_text("")
    (bin_ / "gh").write_text(f'#!/usr/bin/env bash\necho "$*" >> {tmp_path}/calls.txt\n' + gh_body); (bin_ / "gh").chmod(0o755)
    env = dict(os.environ, PATH=f"{bin_}:{os.environ['PATH']}", GITHUB_ENV=str(env_file), GITHUB_WORKSPACE=str(ws),
               GH_TOKEN="t", REPO="owner/land-query", BRANCH="main", GITHUB_RUN_ID=run_id)
    r = subprocess.run(["bash", "-e", "-o", "pipefail", "-c", script], env=env, capture_output=True, text=True)   # as Actions runs it
    assert r.returncode == 0, r.stderr
    calls = (tmp_path / "calls.txt").read_text().splitlines() if (tmp_path / "calls.txt").exists() else []
    return dict(l.split("=", 1) for l in env_file.read_text().splitlines()), r.stdout, ws / "prev-hazards", calls


RUNS = '[{"databaseId": 811, "createdAt": "2026-11-03T15:31:02Z"}, {"databaseId": 700, "createdAt": "2026-10-03T15:30:00Z"}]'
GH_OK = """case "$1 $2" in
  "run list") echo '%s';;
  "run download") d=${@: -1}; echo PAR > "$d/hazards.parquet"; echo '{}' > "$d/hazards.json";;
  *) exit 2;;
esac
""" % RUNS


def test_prev_hazards_step_sets_the_folder_from_the_last_successful_run(tmp_path):
    env, log, d, calls = _run_prev_step(tmp_path, GH_OK)
    assert env["LQ_HAZARDS_PREV"] == str(d) and (d / "hazards.parquet").exists() and (d / "hazards.json").exists()
    assert env["LQ_HAZARDS_PREV_FROM"] == "run 811 of owner/land-query (2026-11-03T15:31:02Z)"
    assert "::warning::" not in log
    assert calls == ["run list -R owner/land-query -w national.yml -b main --status success -L 5 --json databaseId,createdAt",
                     f"run download 811 -R owner/land-query -n hazards-prev -D {d}"], calls
    # this run itself is never its own previous run (a re-run listed as successful): the next one is taken
    (tmp_path / "again").mkdir()
    env, _, _, calls = _run_prev_step(tmp_path / "again", GH_OK, run_id="811")
    assert env["LQ_HAZARDS_PREV_FROM"].startswith("run 700 of ") and "run download 700 " in calls[-1]


def test_prev_hazards_step_goes_on_without_them_and_says_why(tmp_path):
    cases = [("no successful run", 'echo "[]"\n', "no earlier successful run of national.yml on main"),
             ("listing fails", 'echo "HTTP 403: Resource not accessible by integration" >&2; exit 1\n', "cannot list runs: HTTP 403"),
             ("artifact missing (expired)", '[ "$2" = list ] && { echo \'%s\'; exit 0; }; echo "no valid artifacts found to download" >&2; exit 1\n' % RUNS,
              "run 811: no valid artifacts found to download"),
             ("file missing", '[ "$2" = list ] && { echo \'%s\'; exit 0; }; echo PAR > "${@: -1}/hazards.parquet"\n' % RUNS,
              "run 811: hazards-prev lacks hazards.parquet or hazards.json"),
             ("file empty", '[ "$2" = list ] && { echo \'%s\'; exit 0; }; d=${@: -1}; echo PAR > "$d/hazards.parquet"; : > "$d/hazards.json"\n' % RUNS,
              "run 811: hazards-prev lacks hazards.parquet or hazards.json")]
    for n, (what, body, word) in enumerate(cases):
        (tmp_path / str(n)).mkdir()
        env, log, _, _ = _run_prev_step(tmp_path / str(n), body)
        assert "LQ_HAZARDS_PREV" not in env, what
        assert env["LQ_HAZARDS_PREV_FROM"].startswith(f"none ({word}") and env["LQ_HAZARDS_PREV_FROM"].endswith(")"), (what, env)
        assert "::warning::no previous hazard areas" in log, what


def _last_run_hazards(tmp_path):
    """A fixture folder as the workflow step leaves it (the hazards-prev artifact): last month's hazards.parquet and hazards.json."""
    d = str(tmp_path / "prev-hazards"); _hz_month(d, HZ1, "2026-11-03T00:00:00Z")
    return d


def test_fetch_all_keeps_a_failing_source_from_LQ_HAZARDS_PREV(tmp_path, monkeypatch):
    import hazards as H
    last_run_hazards = _last_run_hazards(tmp_path)
    monkeypatch.setenv("LQ_HAZARDS_PREV", last_run_hazards); monkeypatch.delenv("LQ_HAZARDS_PREV_FROM", raising=False)
    def read(s):
        if s["district"] == "A": raise RuntimeError("HTTP 503")
        return HZ1[s["district"]]
    new = str(tmp_path / "bulk")
    m = H.fetch_all(new, _hz_src("A", "B"), read=read, now="2026-12-03T00:00:00Z")   # no prev=: from the environment
    assert m["A|flood"]["stale"]["reason"] == "HTTP 503" and m["A|flood"]["fetched"].startswith("2026-11-03") and m["A|flood"]["features"] == 2
    assert not m["B|flood"].get("stale") and len(H.load(os.path.join(new, "hazards.parquet"))) == 3
    assert H.previous_from() == f"folder {last_run_hazards}"
    monkeypatch.setenv("LQ_HAZARDS_PREV_FROM", "run 811 of o/r (2026-11-03T15:31:02Z)")
    assert H.previous_from() == "run 811 of o/r (2026-11-03T15:31:02Z)"
    monkeypatch.delenv("LQ_HAZARDS_PREV"); monkeypatch.setenv("LQ_HAZARDS_PREV_FROM", "none (no earlier successful run of national.yml on main)")
    m = H.fetch_all(str(tmp_path / "bulk2"), _hz_src("A", "B"), read=read, now="2026-12-03T00:00:00Z")
    assert m["A|flood"]["failed"] and H.previous_from() == "none (no earlier successful run of national.yml on main)"
    monkeypatch.delenv("LQ_HAZARDS_PREV_FROM")
    assert H.previous_from().startswith("none")
