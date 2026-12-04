"""Tests for liquefaction classes per parcel (T-134). Placement on the real Tasman fixture (one polygon per category,
fixtures/liquefaction) and on made-up boxes; no network access. Run: python3 test_liquefaction.py"""
import json, os, sys, tempfile
import shapely
from shapely.geometry import box
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import liquefaction as L
from national_index import overlap

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "liquefaction")
TASMAN = next(s for s in L.SOURCES if s["council"] == "Tasman District Council")


def fixture_areas():
    feats = json.load(open(os.path.join(FIX, "tasman_level_a_sample.geojson")))["features"]
    return L.features_to_areas(feats, TASMAN)


def tasman_meta():
    got, dates = fixture_areas()
    return {TASMAN["council"]: dict(TASMAN, fetched="2026-12-05T02:00:00Z", areas=len(got), assessed=[min(dates), max(dates)])}


def place(parcels, districts=None, areas=None, meta=None):
    if areas is None: areas = [(g, TASMAN["council"], c, lb) for c, lb, g in fixture_areas()[0]]
    return L.parcel_classes(parcels, districts or ["Tasman District"] * len(parcels), areas, meta or tasman_meta(), overlap)


def poly(cls):
    return next(g for c, _, g in fixture_areas()[0] if c == cls)


# ---- the fixture: Tasman's layer as read ----

def test_the_fixtures_labels_map_to_the_national_classes_and_water_is_skipped():
    got, dates = fixture_areas()
    assert sorted((c, lb) for c, lb, _ in got) == [
        ("Possible", "Liquefaction Damage is Possible"), ("Unlikely", "Liquefaction Damage is Unlikely"),
        ("Very low", "Very Low Liquefaction Vulnerability"), ("Water", "Water")]
    assert min(dates) == "2021-11-28" and max(dates) == "2021-12-10"   # the Date field, as NZ calendar dates
    layer = json.load(open(os.path.join(FIX, "tasman_level_a_layer.json")))
    assert layer["geometryType"] == "esriGeometryPolygon" and TASMAN["field"] in [f["name"] for f in layer["fields"]]
    assert TASMAN["date_field"] in [f["name"] for f in layer["fields"]]
    assert TASMAN["url"].endswith("/MapServer/" + str(layer["id"]))
    # every category the layer's renderer draws is one we know
    for u in layer["drawingInfo"]["renderer"]["uniqueValueInfos"]: assert L.national_class(u["value"]) in L.ORDER


def test_labels_of_the_vulnerability_grades_and_unknown_labels():
    assert [L.national_class(x) for x in ["High Liquefaction Vulnerability", "Medium", "low liquefaction vulnerability",
                                          "Very Low Liquefaction Susceptibility", "Liquefaction damage is unlikely "]] == \
        ["High", "Medium", "Low", "Very low", "Unlikely"]
    for x in ["Not assessed", "", None, "Lowland", "Possibly", "Undetermined area"]: assert L.national_class(x) is None, x


def test_an_unknown_label_or_a_missing_field_makes_the_source_malformed():
    feats = json.load(open(os.path.join(FIX, "tasman_level_a_sample.geojson")))["features"]
    bad = json.loads(json.dumps(feats)); bad[0]["properties"]["LiquefactionCategory"] = "Not assessed"
    try: L.features_to_areas(bad, TASMAN); assert False
    except RuntimeError as e: assert "Not assessed" in str(e)
    try: L.features_to_areas(feats, dict(TASMAN, field="LIQ")); assert False
    except RuntimeError as e: assert "'LIQ' not in the layer" in str(e)


# ---- placement on the fixture's polygons ----

def test_a_parcel_fully_inside_one_class():
    (c, pct, detail), = place([poly("Possible")])
    assert (c, pct) == ("Possible", 100.0) and detail == {"Possible": (100.0, ["Liquefaction Damage is Possible"])}


def test_a_5pct_sliver_of_a_class_with_the_rest_unassessed_is_empty_never_unlikely():
    p = poly("Possible"); x0, y0, x1, y1 = p.bounds
    rest = box(x1 + 1, y0, x1 + 1 + 19 * p.area / (y1 - y0), y1)   # 19 times the polygon's area, outside every polygon
    r = place([shapely.union_all([p, rest])])[0]
    assert abs(100 * p.area / (p.area + rest.area) - 5) < 0.01
    assert r == (None, None, {}), r


def test_a_parcel_across_two_classes_takes_the_one_covering_most_and_the_note_has_both():
    vl, un = poly("Very low"), poly("Unlikely")
    (c, pct, detail), = place([shapely.union_all([vl, un])])
    assert c == "Very low" and pct == 60.6 and detail["Unlikely"][0] == 39.4
    t = L.note_text(tasman_meta()[TASMAN["council"]], detail)
    assert t.index("Very Low Liquefaction Vulnerability (60.6% of the parcel)") < t.index("Liquefaction Damage is Unlikely (39.4% of the parcel)")


def test_a_parcel_in_the_study_areas_water_is_outside_and_one_off_every_polygon_is_not_assessed():
    w = poly("Water"); pt = w.representative_point()
    inside, beyond = pt.buffer(10), box(1700000, 5400000, 1700050, 5400050)
    assert w.contains(inside)
    r = place([inside, beyond])
    assert r[0][:2] == ("Outside", 0.0) and r[1] == (None, None, {}), r


def test_a_district_without_an_open_assessment_or_a_failed_one_stays_empty():
    meta = dict(tasman_meta(), Other=dict(districts=["Nelson City"], failed="down"))
    r = place([poly("Possible")] * 3, ["Nelson City", "Buller District", "Tasman District"], meta=meta)
    assert r[0] == r[1] == (None, None, {}) and r[2][0] == "Possible"


# ---- placement rules on boxes ----
META = {"A": dict(districts=["A District"]), "B": dict(districts=["B District"])}
# council A: Unlikely x 0..100, Possible x 100..200, Water x 200..300 (no gaps: a full study area); B: High x 0..300
BOXES = [(box(0, 0, 100, 100), "A", "Unlikely", "u"), (box(100, 0, 200, 100), "A", "Possible", "p"),
         (box(200, 0, 300, 100), "A", "Water", "Water"), (box(0, 0, 300, 100), "B", "High", "h")]


def run(parcels, districts): return [r[:2] for r in L.parcel_classes(parcels, districts, BOXES, META, overlap)]


def test_a_5pct_sliver_of_another_class_does_not_name_the_parcel():
    assert run([box(5, 0, 105, 10)], ["A District"]) == [("Unlikely", 95.0)]
    assert run([box(95, 0, 195, 10)], ["A District"]) == [("Possible", 95.0)]


def test_most_of_the_parcel_names_it_and_a_tie_goes_to_the_more_severe():
    assert run([box(60, 0, 160, 10)], ["A District"]) == [("Possible", 60.0)]
    assert run([box(50, 0, 150, 10)], ["A District"]) == [("Possible", 50.0)]


def test_mostly_water_with_a_sliver_of_class_is_outside_with_its_share_and_only_the_own_council_counts():
    assert run([box(195, 0, 295, 10)], ["A District"]) == [("Outside", 5.0)]
    assert run([box(195, 0, 295, 10)], ["B District"]) == [("High", 100.0)]


def test_an_unassessed_parcel_is_never_called_unlikely():
    r = run([box(500, 0, 600, 10), box(95, 0, 195, 10), None], ["A District", "Z District", "A District"])
    assert r == [(None, None)] * 3 and all(c != "Unlikely" for c, _ in r)


def test_classes_side_by_side_that_pass_together_name_the_larger():
    thin = [(box(0, 0, 7, 100), "C", "Possible", "p"), (box(7, 0, 13, 100), "C", "Unlikely", "u")]
    r = L.parcel_classes([box(0, 0, 100, 10)], ["C District"], thin, {"C": dict(districts=["C District"])}, overlap)
    assert r[0][:2] == ("Possible", 7.0)


def test_a_large_parcel_is_named_by_1000_m2_of_a_class():
    big = [(box(0, 0, 1000, 1000), "D", "Possible", "p")]
    r = L.parcel_classes([box(0, 0, 2000, 1000)], ["D District"], big, {"D": dict(districts=["D District"])}, overlap)
    assert r[0][:2] == ("Possible", 50.0)
    r = L.parcel_classes([box(990, 0, 2000, 1000)], ["D District"], big, {"D": dict(districts=["D District"])}, overlap)
    assert r[0][:2] == ("Possible", 1.0)   # 10,000 m2 of it: a class that large is not a graze


# ---- the monthly refetch keeps a failed, empty or shrunk source's areas (keep_last.py) ----
SRC = [dict(TASMAN, council="A council", districts=["A District"], url="a"),
       dict(TASMAN, council="B council", districts=["B District"], url="b"),
       dict(TASMAN, council="Off council", districts=["Off District"], url="off", enabled=False)]
MONTH1 = {"a": ([("Unlikely", "u", box(0, 0, 100, 100)), ("Possible", "p", box(100, 0, 200, 100)), ("Water", "Water", box(200, 0, 300, 100))], ["2021-11-28"]),
          "b": ([("Very low", "v", box(0, 0, 50, 100)), ("Possible", "p", box(50, 0, 100, 100))], ["2022-01-01"])}


def reader(answers):
    def read(s):
        a = answers[s["url"]]
        if isinstance(a, Exception): raise a
        return a
    return read


def month(out, answers, now): return L.fetch(out, SRC, read=reader(answers), now=now)


def areas_in(out):
    import pandas as pd
    return pd.read_parquet(os.path.join(out, "areas.parquet")).groupby("council").size().to_dict()


def first_month():
    d = tempfile.mkdtemp(); month(d, MONTH1, "2026-11-05T02:00:00Z"); return d


def test_fetch_records_classes_water_skipped_labels_and_dates_and_leaves_disabled_sources_out():
    d = tempfile.mkdtemp(); m = month(d, MONTH1, "2026-11-05T02:00:00Z")
    assert set(m) == {"A council", "B council"} and areas_in(d) == {"A council": 3, "B council": 2}
    a = m["A council"]
    assert a["classes"] == {"Possible": 1, "Unlikely": 1} and a["skipped"] == {"Water": 1} and a["assessed"] == ["2021-11-28", "2021-11-28"]


def test_refetch_a_source_that_fails_keeps_last_months_areas_marked_stale():
    d = first_month()
    m = month(d, dict(MONTH1, a=RuntimeError("HTTP 503")), "2026-12-05T02:00:00Z")
    assert areas_in(d) == {"A council": 3, "B council": 2}
    a = m["A council"]
    assert a["fetched"].startswith("2026-11-05") and a["stale"]["since"].startswith("2026-12-05") and "503" in a["stale"]["reason"]
    assert a["assessed"] == ["2021-11-28", "2021-11-28"] and not m["B council"].get("stale")
    t = L.note_text(a, {"Possible": (100.0, ["p"])})
    assert "as of 2026-11-05" in t and "fetched" not in t


def test_refetch_a_source_that_reads_empty_or_malformed_keeps_last_months_areas():
    d = first_month()
    m = month(d, dict(MONTH1, a=([], [])), "2026-12-05T02:00:00Z")
    assert areas_in(d)["A council"] == 3 and "no areas" in m["A council"]["stale"]["reason"]
    m = month(d, dict(MONTH1, a=RuntimeError("liquefaction label 'Undetermined' is not one of the known categories")), "2027-01-05T02:00:00Z")
    assert areas_in(d)["A council"] == 3 and "Undetermined" in m["A council"]["stale"]["reason"]
    assert m["A council"]["stale"]["since"].startswith("2026-12-05")   # stale since it first went wrong


def test_refetch_a_source_that_shrank_under_half_is_not_trusted_and_a_changed_one_is_taken():
    d = first_month()
    m = month(d, dict(MONTH1, a=(MONTH1["a"][0][:1], [])), "2026-12-05T02:00:00Z")
    assert areas_in(d)["A council"] == 3 and "shrunk to 1 areas from 3" in m["A council"]["stale"]["reason"]
    d = first_month()
    changed = ([("Unlikely", "u", box(0, 0, 120, 100)), ("Possible", "p", box(120, 0, 200, 100))], ["2026-11-30"])
    m = month(d, dict(MONTH1, a=changed), "2026-12-05T02:00:00Z")
    assert areas_in(d)["A council"] == 2 and not m["A council"].get("stale") and m["A council"]["assessed"] == ["2026-11-30", "2026-11-30"]


def test_refetch_with_nothing_to_keep_fails_the_source_and_with_nothing_at_all_writes_nothing():
    d = tempfile.mkdtemp()
    m = month(d, dict(MONTH1, a=RuntimeError("down")), "2026-11-05T02:00:00Z")
    assert m["A council"]["failed"] and areas_in(d) == {"B council": 2}
    d = tempfile.mkdtemp()
    try: month(d, dict(a=RuntimeError("x"), b=([], [])), "2026-11-05T02:00:00Z"); assert False
    except RuntimeError as e: assert "no liquefaction areas" in str(e)
    assert os.listdir(d) == []


def test_build_refuses_an_areas_file_and_record_from_different_fetches():
    import pandas as pd
    d = first_month(); meta = json.load(open(os.path.join(d, "areas.json"))); meta["A council"]["areas"] = 2
    json.dump(meta, open(os.path.join(d, "areas.json"), "w"))
    try: L.check_files(pd.read_parquet(os.path.join(d, "areas.parquet")), meta); assert False
    except RuntimeError as e: assert "not from the same fetch" in str(e)


def test_build_writes_the_columns_note_credit_caveat_and_counts():
    import pandas as pd
    d = first_month(); month(d, dict(MONTH1, a=RuntimeError("down")), "2026-12-05T02:00:00Z")
    idx = os.path.join(d, "index.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2, 3, 4, 5], territorial_authority=["A District", "A District", "A District", "B District", "Z District"],
                      geometry_wkb=[shapely.to_wkb(g) for g in [box(5, 0, 105, 10), box(205, 0, 295, 10), box(500, 0, 510, 10),
                                                                  box(0, 0, 100, 10), box(0, 0, 10, 10)]])).to_parquet(idx)
    df = L.build(idx, d)
    assert list(df.columns) == ["parcel_id", "liq_class", "liq_pct", "liq_note"] and list(df["parcel_id"]) == [1, 2, 3, 4]
    assert list(df["liq_class"].fillna("-")) == ["Unlikely", "Outside", "-", "Possible"]   # B: 50% each, the more severe
    assert pd.isna(df["liq_note"][2]) and pd.isna(df["liq_pct"][2])
    n = df["liq_note"][0]
    assert "Contains data from Tasman District Council, licensed under CC BY 4.0" in n
    assert "Council-scale screening, not site-specific; not a substitute for a geotechnical investigation" in n
    assert "Level A" in n and "dated 2021-11-28" in n and "as of 2026-11-05" in n and "u (95% of the parcel)" in n
    b = json.load(open(os.path.join(d, "build.json")))
    assert b["counts"]["A council"]["not_assessed"] == 1 and b["counts"]["A council"]["Outside"] == 1 and list(b["stale"]) == ["A council"]
    # what prepare_national.py checks the file against (5 Dec): the index build (none here: no provenance.json beside
    # the index), the rows, the sha256, and each council's fetch as areas.json records it
    import keep_last
    a = json.load(open(os.path.join(d, "areas.json")))
    assert b["index_built"] is None and b["parcels"] == 4 and b["sha256"] == keep_last.file_sha256(os.path.join(d, "parcel_liquefaction.parquet"))
    assert b["sources"] == {c: m["fetched"] for c, m in a.items() if not m.get("failed")} and b["sources"]["A council"] == "2026-11-05T02:00:00Z"
    assert not [f for f in os.listdir(d) if f.endswith(".tmp")]


def test_every_source_is_fetched_tasman_christchurch_and_auckland():
    assert TASMAN["enabled"] is True and TASMAN["credit"] == "Contains data from Tasman District Council, licensed under CC BY 4.0"
    d = tempfile.mkdtemp(); seen = []
    def read(s): seen.append(s["council"]); return fixture_areas()
    L.fetch(d, read=read, now="2026-12-05T02:00:00Z")
    assert seen == ["Tasman District Council", "Auckland Council", "Christchurch City Council"]
    # a source still registered but off is not read
    seen.clear(); L.fetch(tempfile.mkdtemp(), [TASMAN, dict(AK, enabled=False)], read=read, now="2026-12-05T02:00:00Z")
    assert seen == ["Tasman District Council"]


def test_the_register_has_every_council_cleared_with_its_credit():
    sys.path.insert(0, os.path.join(HERE, "..", "service")); import catalogue
    src, cols = catalogue.load_national()
    for k in ("liq_class", "liq_pct", "liq_note"):
        assert src[k]["licence_cleared"] and TASMAN["credit"] in src[k]["licence"], k
        assert CCC["credit"] in src[k]["licence"] and AK["credit"] in src[k]["licence"], k
    assert "not a substitute for a geotechnical investigation" in src["liq_class"]["notes"] and "never \"Unlikely\"" in src["liq_class"]["notes"]
    assert "Undetermined" in src["liq_class"]["notes"] and "RecordStatus" in src["liq_class"]["dataset"]
    assert "liq_auckland" not in src   # the registered-but-off row is folded into the liquefaction row
    meaning = next(m for pat, _, m in cols if pat.match("liq_class"))
    assert "Undetermined" in meaning and AK["credit"] in next(m for pat, _, m in cols if pat.match("liq_note"))


# ---- Christchurch: one layer of Level A, B and C areas, the level per polygon (hand-made fixture of its shape) ----
CCC = next(s for s in L.SOURCES if s["council"] == "Christchurch City Council")
CX, CY = 1590000, 5185000   # the fixture's made-up origin (fixtures/README.md)


def ccc_areas():
    return L.features_to_areas(json.load(open(os.path.join(FIX, "christchurch_sample.geojson")))["features"], CCC)


def ccc_meta():
    got, dates = ccc_areas()
    return {CCC["council"]: dict(CCC, fetched="2026-12-05T02:00:00Z", areas=len(got), assessed=[min(dates), max(dates)])}


def ccc_place(parcels, districts=None):
    areas = [(g, CCC["council"], c, lb, lv) for c, lb, g, lv in ccc_areas()[0]]
    return L.parcel_classes(parcels, districts or ["Christchurch City"] * len(parcels), areas, ccc_meta(), overlap)


def sq(dx, dy, w=100, h=100): return box(CX + dx, CY + dy, CX + dx + w, CY + dy + h)


def test_christchurch_is_enabled_with_its_layer_licence_credit_and_district():
    assert CCC["enabled"] is True and CCC["districts"] == ["Christchurch City"]
    assert CCC["url"] == "https://gis.ccc.govt.nz/server/rest/services/OpenData/LandCharacteristic/FeatureServer/36"
    assert CCC["licence"] == "CC BY 4.0 (Christchurch City Council Open Data)"
    assert CCC["credit"] == "Contains data from Christchurch City Council, licensed under CC BY 4.0"
    assert (CCC["field"], CCC["date_field"], CCC["level_field"], CCC.get("level")) == ("Liq_Cat", "Study_Date", "Detail", None)
    # the same district name as Christchurch's tsunami zone and zoning sources (the index's territorial_authority)
    import tsunami, zoning
    assert any(CCC["districts"] == s["districts"] for s in tsunami.SOURCES if "ccc.govt.nz" in s["url"])
    assert any(s["district"] == "Christchurch City" for s in zoning.SOURCES if "ccc.govt.nz" in s["url"])
    layer = json.load(open(os.path.join(FIX, "christchurch_layer.json")))
    names = [f["name"] for f in layer["fields"]]
    assert layer["geometryType"] == "esriGeometryPolygon" and CCC["url"].endswith("/FeatureServer/" + str(layer["id"]))
    assert {CCC["field"], CCC["date_field"], CCC["level_field"]} <= set(names)


def test_christchurchs_labels_map_to_the_national_classes_with_each_polygons_level():
    got, dates = ccc_areas()
    assert sorted((c, lb, lv[6]) for c, lb, _, lv in got) == [
        ("High", "High Liquefaction Vulnerability", "B"), ("High", "High Liquefaction Vulnerability", "C"),
        ("Low", "Low Liquefaction Vulnerability", "C"), ("Medium", "Medium Liquefaction Vulnerability", "B"),
        ("Possible", "Liquefaction Damage is Possible", "A"), ("Unlikely", "Liquefaction Damage is Unlikely", "A")]
    assert {lv for *_, lv in got} == {"Level A (basic desktop) assessment", "Level B (calibrated desktop) assessment",
                                      "Level C (detailed area-wide) assessment"}
    assert set(dates) == {"2019-11-14"}   # Study_Date, as the NZ calendar date


def test_an_unknown_or_missing_level_makes_christchurch_malformed():
    feats = json.load(open(os.path.join(FIX, "christchurch_sample.geojson")))["features"]
    bad = json.loads(json.dumps(feats)); bad[0]["properties"]["Detail"] = "LEVEL_D"
    try: L.features_to_areas(bad, CCC); assert False
    except RuntimeError as e: assert "LEVEL_D" in str(e)
    bad = json.loads(json.dumps(feats)); del bad[0]["properties"]["Detail"]
    try: L.features_to_areas(bad, CCC); assert False
    except RuntimeError as e: assert "'Detail' not in the layer" in str(e)


def test_level_b_and_c_grades_name_the_parcel_and_the_note_names_its_polygons_level():
    r = ccc_place([sq(10, 10, 80, 80), sq(210, 10, 80, 80), sq(310, 10, 80, 80), sq(10, 110, 80, 80)])
    assert [x[:2] for x in r] == [("High", 100.0), ("Medium", 100.0), ("Low", 100.0), ("Possible", 100.0)]
    m = ccc_meta()[CCC["council"]]
    hi, med, possible = (L.note_text(m, x[2]) for x in (r[0], r[1], r[3]))
    assert hi.startswith("Christchurch City Council, Liquefaction Vulnerability") and "Level C (detailed area-wide) assessment, dated 2019-11-14" in hi
    assert "Level B" not in hi and "High Liquefaction Vulnerability (100% of the parcel)" in hi
    assert "Level B (calibrated desktop) assessment" in med and "Level C" not in med
    assert "Level A (basic desktop) assessment" in possible and "Liquefaction Damage is Possible (100% of the parcel)" in possible
    assert "Contains data from Christchurch City Council, licensed under CC BY 4.0" in hi and L.CAVEAT in hi


def test_a_parcel_across_level_b_and_c_polygons_names_both_levels():
    (c, pct, detail), = ccc_place([sq(60, 10, 100, 80)])        # 40% High at Level C, 60% High at Level B
    assert (c, pct) == ("High", 100.0) and detail["High"][2] == ["Level B (calibrated desktop) assessment", "Level C (detailed area-wide) assessment"]
    t = L.note_text(ccc_meta()[CCC["council"]], detail)
    assert "Level B (calibrated desktop) assessment and Level C (detailed area-wide) assessment, dated 2019-11-14" in t
    (c, _, detail), = ccc_place([sq(160, 10, 100, 80)])         # High (Level B) 40%, Medium (Level B) 60%
    assert c == "Medium" and L.note_text(ccc_meta()[CCC["council"]], detail).count("Level B") == 1


def test_christchurchs_areas_count_only_for_christchurch_parcels():
    r = ccc_place([sq(10, 10, 80, 80)] * 3, ["Christchurch City", "Selwyn District", "Waimakariri District"])
    assert r[0][0] == "High" and r[1] == r[2] == (None, None, {})


def test_fetch_and_build_keep_christchurchs_levels_beside_tasmans_fixed_level():
    import pandas as pd
    d = tempfile.mkdtemp()
    def read(s): return ccc_areas() if s is CCC else fixture_areas()
    m = L.fetch(d, [TASMAN, CCC], read=read, now="2026-12-05T02:00:00Z")
    assert set(m) == {"Tasman District Council", "Christchurch City Council"}
    c = m["Christchurch City Council"]
    assert c["classes"] == {"High": 2, "Medium": 1, "Possible": 1, "Low": 1, "Unlikely": 1} and c["assessed"] == ["2019-11-14", "2019-11-14"]
    assert c["levels_found"] == {"Level A (basic desktop) assessment": 2, "Level B (calibrated desktop) assessment": 2,
                                 "Level C (detailed area-wide) assessment": 2} and "levels_found" not in m["Tasman District Council"]
    # last month's areas read back with their levels (the keep-last path)
    prev, _ = L.previous(d)
    assert sorted(x[3] for x in prev["Christchurch City Council"])[0].startswith("Level A") and all(len(x) == 3 for x in prev["Tasman District Council"])
    idx = os.path.join(d, "index.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2], territorial_authority=["Christchurch City", "Tasman District"],
                      geometry_wkb=[shapely.to_wkb(sq(310, 10, 80, 80)), shapely.to_wkb(poly("Possible"))])).to_parquet(idx)
    df = L.build(idx, d)
    assert list(df["liq_class"]) == ["Low", "Possible"]
    assert "Level C (detailed area-wide) assessment, dated 2019-11-14" in df["liq_note"][0]
    assert "Level A (basic desktop) assessment, dated 2021-11-28 to 2021-12-10" in df["liq_note"][1]


def test_an_areas_file_from_before_per_polygon_levels_still_reads():
    import pandas as pd
    d = first_month(); a = pd.read_parquet(os.path.join(d, "areas.parquet"))
    a.drop(columns=["level"]).to_parquet(os.path.join(d, "areas.parquet"))
    prev, _ = L.previous(d)
    assert len(prev["A council"]) == 3 and all(len(x) == 3 for x in prev["A council"])


# ---- Auckland: the calibrated (Level B) layer, short labels, Undetermined, only Current polygons (hand-made fixture) ----
AK = next(s for s in L.SOURCES if s["council"] == "Auckland Council")
AX, AY = 1775000, 5935000   # the fixture's made-up origin (fixtures/README.md)


def ak_feats(): return json.load(open(os.path.join(FIX, "auckland_sample.geojson")))["features"]


def ak_areas(feats=None): return L.features_to_areas(feats if feats is not None else ak_feats(), AK)


def ak_meta():
    got, _ = ak_areas()
    return {AK["council"]: dict(AK, fetched="2026-12-05T02:00:00Z", areas=len(got), assessed=None)}


def ak_place(parcels, districts=None):
    areas = [(g, AK["council"], c, lb, lv) for c, lb, g, lv in ak_areas()[0]]
    return L.parcel_classes(parcels, districts or ["Auckland"] * len(parcels), areas, ak_meta(), overlap)


def ak_sq(dx, dy=0, w=100, h=100): return box(AX + dx, AY + dy, AX + dx + w, AY + dy + h)


def test_auckland_is_enabled_with_its_layer_fields_licence_credit_and_district():
    assert AK["enabled"] is True and AK["districts"] == ["Auckland"]
    assert AK["url"].endswith("/Liquefaction_Vulnerability_Calibrated_Assessment/FeatureServer/0")
    assert (AK["field"], AK["level_field"], AK.get("level"), AK["date_field"]) == ("Vulnerability", "LiquefactionAssessmentLevel", None, None)
    assert AK["levels"]["B"] == "Level B (calibrated desktop) assessment" and set(AK["levels"]) == {"A", "B", "C"}
    assert AK["licence"] == "CC BY 4.0 (Auckland Council)"
    assert AK["credit"] == "Contains data from Auckland Council, licensed under CC BY 4.0"
    layer = json.load(open(os.path.join(FIX, "auckland_layer.json")))
    names = [f["name"] for f in layer["fields"]]
    assert names == ["OBJECTID", "LiquefactionAssessmentLevel", "Vulnerability", "VulnerabilityDescription", "DataSource",
                     "RecordStatus", "MaintenanceComment", "VALIDATIONSTATE", "Shape__Area", "Shape__Length"]
    assert layer["geometryType"] == "esriGeometryPolygon" and AK["url"].endswith("/FeatureServer/" + str(layer["id"]))
    assert {AK["field"], AK["level_field"], *AK["keep"]} <= set(names)
    for f in ak_feats(): assert list(f["properties"]) == names


def test_the_index_names_aucklands_district_auckland():
    """The national index's territorial_authority for Auckland is "Auckland" (Stats NZ's name; the Pukekohe tile's
    12,671 parcels were named so in the national review of 9 Nov), not "Auckland Council" or "Auckland City"."""
    import pandas as pd
    d = tempfile.mkdtemp(); idx = os.path.join(d, "index.parquet")
    def read(s): return ak_areas()
    L.fetch(d, [AK], read=read, now="2026-12-05T02:00:00Z")
    pd.DataFrame(dict(parcel_id=[1, 2, 3], territorial_authority=["Auckland", "Auckland Council", "Auckland City"],
                      geometry_wkb=[shapely.to_wkb(ak_sq(10, 10, 80, 80))] * 3)).to_parquet(idx)
    df = L.build(idx, d)
    assert list(df["parcel_id"]) == [1] and list(df["liq_class"]) == ["Low"]


def test_aucklands_short_labels_map_to_the_same_classes_as_the_long_ones():
    for short, long_ in [("Possible", "Liquefaction Damage is Possible"), ("Unlikely", "Liquefaction damage is unlikely")]:
        assert L.national_class(short) == L.national_class(long_) == short
    assert L.national_class("Very Low") == "Very low" and L.national_class("Low") == "Low"
    assert L.national_class("Undetermined") == L.national_class(" undetermined ") == "Undetermined"
    got, dates = ak_areas()
    assert [(c, lb, lv) for c, lb, _, lv in got] == [
        ("Low", "Low", "Level B (calibrated desktop) assessment"), ("Very low", "Very Low", "Level B (calibrated desktop) assessment"),
        ("Possible", "Possible", "Level B (calibrated desktop) assessment"), ("Unlikely", "Unlikely", "Level B (calibrated desktop) assessment"),
        ("Undetermined", "Undetermined", "Level B (calibrated desktop) assessment")]
    assert dates == []   # the layer has no date field: the note says "date not stated"


def test_undetermined_is_its_own_class_never_unlikely_or_outside_and_least_severe_in_a_tie():
    assert L.ORDER[-1] == "Undetermined" and L.NONE != "Undetermined" and "Undetermined" not in L.SKIP
    r = ak_place([ak_sq(410, 10, 80, 80)])[0]
    assert r[:2] == ("Undetermined", 100.0) and r[2] == {"Undetermined": (100.0, ["Undetermined"], ["Level B (calibrated desktop) assessment"])}
    # half Unlikely, half Undetermined: a tie goes to the class that says something
    assert ak_place([ak_sq(350, 10, 100, 80)])[0][:2] == ("Unlikely", 50.0)
    # 60% Undetermined, 40% Unlikely: Undetermined names the parcel (most of it), never Unlikely; the note gives both
    (c, pct, detail), = ak_place([ak_sq(360, 0, 100, 100)])
    assert (c, pct) == ("Undetermined", 60.0) and detail["Unlikely"][0] == 40.0
    t = L.note_text(ak_meta()[AK["council"]], detail)
    assert t.startswith("Auckland Council, Liquefaction Vulnerability Calibrated Assessment, Level B (calibrated desktop) assessment, date not stated")
    assert t.index("Undetermined (60% of the parcel)") < t.index("Unlikely (40% of the parcel)")
    assert "Contains data from Auckland Council, licensed under CC BY 4.0" in t and L.CAVEAT in t


def test_only_current_polygons_are_taken_on_the_server_and_again_on_reading():
    assert AK["keep"] == {"RecordStatus": ["Current"]}
    assert L.where_clause(AK) == "RecordStatus IN ('Current')" and L.where_clause(TASMAN) == "1=1"
    assert L.where_clause(dict(keep={"A": ["it's"]})) == "A IN ('it''s')"
    feats = ak_feats(); feats[4]["properties"]["RecordStatus"] = "Retired"; feats[0]["properties"]["RecordStatus"] = None
    got, _ = ak_areas(feats)
    assert [lb for _, lb, _, _ in got] == ["Very Low", "Possible", "Unlikely"]   # a server ignoring the clause changes nothing
    feats = ak_feats(); del feats[2]["properties"]["RecordStatus"]
    try: ak_areas(feats); assert False
    except RuntimeError as e: assert "'RecordStatus' not in the layer" in str(e)
    # read_source sends the clause
    import arcgis
    sent = {}
    old = arcgis._get, arcgis.query_all
    arcgis._get = lambda url, params, timeout: {"geometryType": "esriGeometryPolygon"}
    def query_all(url, params, page_size): sent.update(params, url=url); return ak_feats()
    arcgis.query_all = query_all
    try: got, _ = L.read_source(AK)
    finally: arcgis._get, arcgis.query_all = old
    assert sent["where"] == "RecordStatus IN ('Current')" and sent["url"] == AK["url"] and len(got) == 5


def test_an_unknown_auckland_label_or_level_makes_the_source_malformed():
    feats = ak_feats(); feats[0]["properties"]["Vulnerability"] = "Medium-High"
    try: ak_areas(feats); assert False
    except RuntimeError as e: assert "Medium-High" in str(e)
    feats = ak_feats(); feats[0]["properties"]["LiquefactionAssessmentLevel"] = "D"
    try: ak_areas(feats); assert False
    except RuntimeError as e: assert "'D'" in str(e)


def test_fetch_and_build_with_auckland_beside_tasman_and_christchurch_unchanged():
    import pandas as pd
    d = tempfile.mkdtemp()
    def read(s): return ak_areas() if s is AK else ccc_areas() if s is CCC else fixture_areas()
    m = L.fetch(d, read=read, now="2026-12-05T02:00:00Z")
    a = m["Auckland Council"]
    assert a["classes"] == {"Possible": 1, "Low": 1, "Unlikely": 1, "Very low": 1, "Undetermined": 1} and a["assessed"] is None
    assert a["levels_found"] == {"Level B (calibrated desktop) assessment": 5} and a["keep"] == {"RecordStatus": ["Current"]}
    assert m["Christchurch City Council"]["classes"] == {"High": 2, "Medium": 1, "Possible": 1, "Low": 1, "Unlikely": 1}
    assert m["Tasman District Council"]["classes"] == {"Possible": 1, "Unlikely": 1, "Very low": 1}
    idx = os.path.join(d, "index.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2, 3, 4], territorial_authority=["Christchurch City", "Tasman District", "Auckland", "Auckland"],
                      geometry_wkb=[shapely.to_wkb(g) for g in [sq(310, 10, 80, 80), poly("Possible"), ak_sq(410, 10, 80, 80),
                                                                ak_sq(5000, 0)]])).to_parquet(idx)
    df = L.build(idx, d)
    assert list(df["liq_class"].fillna("-")) == ["Low", "Possible", "Undetermined", "-"]   # off the layer: not assessed
    assert "Level C (detailed area-wide) assessment, dated 2019-11-14" in df["liq_note"][0]
    assert "Level A (basic desktop) assessment, dated 2021-11-28 to 2021-12-10" in df["liq_note"][1]
    assert "Level B (calibrated desktop) assessment, date not stated" in df["liq_note"][2] and AK["credit"] in df["liq_note"][2]
    b = json.load(open(os.path.join(d, "build.json")))["counts"]["Auckland Council"]
    assert b["parcels"] == 2 and b["Undetermined"] == 1 and b["not_assessed"] == 1 and b["Unlikely"] == 0


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
