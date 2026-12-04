"""Tests for public conservation land per parcel (T-139). Placement on the real DOC fixture (a 10 km window of DOC's
layer around Whanganui Inlet, fixtures/conservation) and on made-up boxes; fetches with stand-in readers; no network
access. Run: python3 test_conservation.py"""
import json, os, sys, tempfile
import numpy as np, pandas as pd, shapely
from shapely.geometry import box, mapping
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conservation as C
from national_index import overlap

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "conservation")
NOW = "2026-12-05T02:00:00Z"
K = C.SOURCE["source"]   # the record's key in lands.json
MS_2020, MS_2026_06, MS_2027 = 1577836800000, 1780272000000, 1798761600000   # 1 Jan 2020, 1 Jun 2026, 1 Jan 2027 (UTC)


def fixture_feats():
    return json.load(open(os.path.join(FIX, "pcl_westhaven_sample.geojson")))["features"]


def fixture_lands():
    return C.features_to_lands(fixture_feats(), NOW)[0]


def meta(**kw): return dict(C.SOURCE, fetched=NOW, edited="2026-12-04", **kw)


def feat(g, t="RESERVE", name="R", nid=1, start=MS_2020, end=None, **props):
    return dict(type="Feature", geometry=mapping(g), properties=dict(
        NaPALIS_ID=nid, Type=t, Name=name, Legislation="RESERVES_ACT", Section="S17", Local_Purpose=None,
        Government_Purpose=None, Start_Date=start, End_Date=end, Private_Ownership="No", **props))


def made_up(*feats):
    return C.Lands(C.features_to_lands(list(feats), NOW)[0])


def place(parcels, L): return C.place(np.array(parcels, dtype=object), L, overlap)


# ---- the fixture: DOC's layer as read ----

def test_the_fixtures_types_map_to_the_national_classes():
    lands, counts = C.features_to_lands(fixture_feats(), NOW)
    assert sorted({x["cls"] for x in lands}) == sorted(C.CLASSES) and counts == dict(ended=0, not_yet=0, empty=0)
    strip = next(x for x in lands if x["cls"] == "Marginal strip")
    assert strip["name"] == "Marginal Strip - Whanganui Inlet" and strip["act"] == "CONSERVATION_ACT" and strip["doc_type"] == "MARGINAL_STRIP"


def test_an_unknown_type_or_a_missing_field_makes_the_read_malformed():
    for f, why in [(feat(box(0, 0, 10, 10), t="SANCTUARY"), "SANCTUARY"),
                   (dict(feat(box(0, 0, 10, 10)), properties={"Type": "RESERVE"}), "not in the layer")]:
        try: C.features_to_lands([f], NOW); assert False
        except RuntimeError as e: assert why in str(e), e


def test_an_ended_record_is_dropped_and_one_starting_later_is_kept_and_said_so():
    lands, counts = C.features_to_lands([feat(box(0, 0, 10, 10), nid=1, end=MS_2026_06),       # ended 1 Jun 2026
                                         feat(box(20, 0, 30, 10), nid=2, end=MS_2027),         # ends next year: kept
                                         feat(box(40, 0, 50, 10), nid=3, start=MS_2027)], NOW)  # starts next year: kept
    assert [x["id"] for x in lands] == [2, 3] and counts == dict(ended=1, not_yet=1, empty=0)
    assert lands[0]["start"] is None and lands[1]["start"] == "2027-01-01"
    assert "(in DOC's record from 2027-01-01)" in C.describe(lands[1])


def test_a_parcel_inside_the_national_park_and_one_inside_the_marginal_strip():
    lands = fixture_lands(); L = C.Lands(lands)
    park = next(x["geom"] for x in lands if x["cls"] == "National park")
    p = shapely.point_on_surface(park).buffer(15, quad_segs=2)   # a small parcel well inside the park
    assert park.contains(p)
    r = place([p], L)[0]
    assert lands[r["land"]]["name"] == "Kahurangi National Park" and r["dist"] == 0 and r["pct"] == 100.0


def test_a_parcel_touching_the_marginal_strip_says_so_in_its_strip_distance_and_note():
    lands = fixture_lands(); L = C.Lands(lands)
    strip = next(x["geom"] for x in lands if x["cls"] == "Marginal strip")
    # a parcel beside the strip: a box placed outside it, its edge on the strip's outline
    q = shapely.get_coordinates(strip.exterior if strip.geom_type == "Polygon" else max(strip.geoms, key=lambda g: g.area).exterior)
    found = None
    for x, y in q[::7]:
        for dx, dy in [(0, 0), (-20, 0), (0, -20), (-20, -20)]:
            b = box(x + dx, y + dy, x + dx + 20, y + dy + 20)
            if overlap(b, strip).area == 0 and b.distance(strip) <= 0.01 and not any(overlap(b, o["geom"]).area > 0 for o in lands):
                found = b; break
        if found: break
    assert found is not None
    r = place([found], L)[0]
    assert r["dist"] == 0 and r["strip"] == 0 and r["pct"] == 0
    cols = C.columns([r], lands, meta())
    assert cols["cons_type"] == ["Marginal strip"] and cols["cons_dist_m"] == [0.0] and cols["cons_strip_m"] == [0.0]
    n = cols["cons_note"][0]
    assert "Marginal Strip - Whanganui Inlet (Marginal strip; DOC: MARGINAL_STRIP, CONSERVATION_ACT" in n and "touches the boundary" in n
    assert "Touches a marginal strip (Marginal Strip - Whanganui Inlet): land along a river, lake or the sea kept for conservation and public access" in n
    # the map's short note (5 Dec): name and class, touches, the short strip line; no DOC record, credit or caveat
    assert cols["cons_note_map"] == ["Marginal Strip - Whanganui Inlet (Marginal strip), touches; Westhaven (Whanganui Inlet) "
                                     "Wildlife Management Reserve (Wildlife area), touches. Touches a marginal strip "
                                     "(Marginal Strip - Whanganui Inlet): public access along the water"], cols["cons_note_map"]


def test_the_fixture_placed_in_bulk_names_every_class():
    lands = fixture_lands(); L = C.Lands(lands)
    xs, ys = np.meshgrid(np.arange(1560300, 1569300, 150.0), np.arange(5502700, 5511700, 150.0))
    res = place(list(shapely.box(xs.ravel(), ys.ravel(), xs.ravel() + 25, ys.ravel() + 35)), L)
    named = {lands[r["land"]]["cls"] for r in res if r["land"] is not None}
    assert named == set(C.CLASSES), named
    assert all(r["dist"] is not None and r["dist"] < C.CAP for r in res)   # nothing in the window is 5 km from land
    assert all((r["dist"] == 0) == (r["pct"] > 0 or bool(r["touching"])) for r in res)


# ---- made-up boxes: distance, touching, overlap, cap ----

def test_touching_is_distance_0_within_1_m_of_boundary_noise_and_farther_is_metres():
    L = made_up(feat(box(0, 0, 100, 100)))
    r = place([box(100, 0, 120, 20), box(100.8, 0, 120, 20), box(101.5, 0, 120, 20), box(350.4, 0, 400, 20)], L)
    assert [x["dist"] for x in r] == [0.0, 0.0, 2.0, 250.0], [x["dist"] for x in r]   # 1.5 m rounds to 2
    assert [x["pct"] for x in r] == [0.0, 0.0, 0.0, 0.0] and r[0]["touching"] and not r[2]["touching"]


def test_overlap_share_counts_any_land_once_and_ignores_slivers():
    L = made_up(feat(box(0, 0, 100, 100), nid=1, name="A"), feat(box(50, 0, 150, 100), t="CONSERVATION_AREA", nid=2, name="B"))
    r = place([box(25, 0, 125, 10), box(-50, 0, 50, 10), box(-99.6, 0, 0.4, 10)], L)
    assert r[0]["pct"] == 100.0 and r[0]["touching"] == {0: 75.0, 1: 75.0}   # the overlap of A and B counted once
    assert r[1]["pct"] == 50.0 and r[1]["land"] == 0
    assert r[2]["pct"] == 0.0 and r[2]["dist"] == 0   # a 0.4 m sliver: boundary noise, it only touches


def test_the_land_covering_most_names_the_parcel_and_touching_only_puts_a_marginal_strip_first():
    L = made_up(feat(box(0, 0, 100, 100), nid=1, name="Res"), feat(box(100, 0, 105, 100), t="MARGINAL_STRIP", nid=2, name="Strip"),
                feat(box(-100, 0, 0, 100), t="NATIONAL_PARK", nid=3, name="Park"))
    r = place([box(30, 10, 98, 20), box(-60, 10, 40, 20), box(10, 100, 90, 120)], L)
    assert [L.lands[x["land"]]["name"] for x in r] == ["Res", "Park", "Res"]   # 60% park, 40% reserve: the park
    assert r[0]["strip"] == 2.0 and r[1]["strip"] == 60.0 and r[2]["pct"] == 0 and r[2]["dist"] == 0
    # touching all three but covering none: the strip
    r = place([box(-10, 100, 110, 130)], L)[0]
    assert r["pct"] == 0 and L.lands[r["land"]]["name"] == "Strip" and r["strip"] == 0
    assert "Touches a marginal strip (Strip)" in C.note_text(r, L.lands, meta())


def test_past_the_cap_is_none_within_5_km_with_empty_distances():
    L = made_up(feat(box(0, 0, 100, 100)))
    r = place([box(5099, 0, 5120, 10), box(5101, 0, 5120, 10), None], L)
    assert r[0]["dist"] == 4999.0 and r[1]["dist"] is None and r[1]["strip"] is None and r[1]["pct"] == 0.0
    cols = C.columns(r, L.lands, meta())
    assert cols["cons_type"] == ["Reserve", C.NONE, None] and cols["cons_dist_m"] == [4999.0, None, None]
    assert cols["cons_note"][1].startswith("No public conservation land within 5 km.") and cols["cons_note"][2] is None
    assert C.NONE == "None within 5 km" and C.CAP == 5000


def test_an_outline_cut_into_pieces_gives_the_same_distances_and_shares():
    ring = shapely.Point(0, 0).buffer(1000, quad_segs=400)   # 1,601 points
    g, owner = C.pieces([ring], max_vertices=50)
    assert len(g) > 16 and set(owner.tolist()) == {0} and all(shapely.get_num_coordinates(x) <= 50 for x in g)
    assert abs(sum(x.area for x in g) - ring.area) < 1e-3
    L = made_up(feat(ring)); Lw = made_up(feat(ring)); Lw.geom, Lw.owner = np.array([ring], dtype=object), np.array([0])
    Lw.tree = shapely.STRtree(Lw.geom)
    ps = [box(990, -5, 1100, 5), box(1500, 0, 1510, 10), box(-20, -20, 20, 20), box(700, 700, 800, 800)]
    a, b = place(ps, L), place(ps, Lw)
    assert [(x["dist"], x["pct"]) for x in a] == [(x["dist"], x["pct"]) for x in b]


def test_note_has_the_source_edit_date_credit_and_caveat_and_kept_lands_say_as_of():
    L = made_up(feat(box(0, 0, 100, 100), name="Okiwi Reserve"))
    r = place([box(150, 0, 160, 10)], L)[0]
    n = C.note_text(r, L.lands, meta())
    assert n.startswith("Nearest public conservation land: Okiwi Reserve (Reserve; DOC: RESERVE, RESERVES_ACT S17), 50 m away.")
    assert "DOC Public Conservation Land (layer last edited 2026-12-04), fetched 2026-12-05" in n
    assert "Contains DOC Public Conservation Land data from the Department of Conservation, licensed CC BY 4.0" in n
    assert n.endswith("Indicative boundaries; check with DOC and the title.")
    m = meta(stale=dict(since="2027-01-01T02:00:00Z", last_tried="2027-02-01T02:00:00Z", reason="HTTP 503"))
    assert "as of 2026-12-05" in C.note_text(r, L.lands, m)


def test_the_map_note_is_short_without_the_record_credit_or_caveat_and_the_page_note_has_them():
    """T-139 (5 Dec): the map's side panel takes cons_note_map, short (about 0.9 GB less over 2.47M parcels); the fixed
    sentences go once on the page (page_note). The query services keep the full cons_note."""
    L = made_up(feat(box(0, 0, 100, 100), name="Okiwi Reserve", nid=1),
                feat(box(100, 0, 200, 100), t="MARGINAL_STRIP", name="Okiwi Stream Strip", nid=2),
                feat(box(0, 100, 100, 200), t="NATIONAL_PARK", name="Kahurangi National Park", nid=3),
                feat(box(100, 100, 200, 200), t="CONSERVATION_AREA", name=None, nid=4),
                feat(box(5000, 5000, 5100, 5100), t="WILDLIFE_AREA", name="Far Wildlife", nid=5, start=MS_2027))
    m = meta()
    parcels = [box(50, 50, 150, 150),          # in four lands: shares, and 1 more
               box(10, 10, 20, 20),            # inside the reserve alone
               box(200, -20, 210, -10),        # 10 m below the strip
               box(90000, 90000, 90010, 90010),   # nothing within 5 km
               box(5200, 5000, 5210, 5010),    # nearest: a land whose record starts later
               box(200, 40, 210, 50)]          # beside the strip alone
    res = place(parcels, L)
    notes = C.columns(res, L.lands, m)["cons_note_map"]
    assert notes[0] == ("Okiwi Stream Strip (Marginal strip), 25%; Okiwi Reserve (Reserve), 25%; Kahurangi National Park "
                        "(National park), 25%; and 1 more. Touches a marginal strip (Okiwi Stream Strip): public access along the water"), notes[0]
    assert notes[1] == "Okiwi Reserve (Reserve), 100%"
    assert notes[2] == "Okiwi Stream Strip (Marginal strip), 10 m"
    assert notes[3] is None and res[3]["dist"] is None   # none within 5 km: the class says it
    assert notes[4] == "Far Wildlife (Wildlife area, in DOC's record from 2027-01-01), 100 m"
    assert notes[5] == "Okiwi Stream Strip (Marginal strip), touches. Touches a marginal strip (Okiwi Stream Strip): public access along the water"
    assert C.note_map(place([box(150, 150, 160, 160)], L)[0], L.lands) == "unnamed (Conservation area), 100%"
    full = C.columns(res, L.lands, m)["cons_note"]
    for short, long in zip(notes, full):   # nothing fixed per parcel; always shorter than the services' note
        if short is None: continue
        for fixed in (C.SOURCE["credit"], C.CAVEAT, "fetched", "layer last edited", "DOC Public Conservation Land", C.STRIP_TEXT, "DOC:"):
            assert fixed not in short, (fixed, short)
        assert len(short) < len(long)
    # deterministic: the same lands and parcels in a fresh run give the same text
    L2 = made_up(*[feat(box(0, 0, 100, 100), name="Okiwi Reserve", nid=1),
                   feat(box(100, 0, 200, 100), t="MARGINAL_STRIP", name="Okiwi Stream Strip", nid=2),
                   feat(box(0, 100, 100, 200), t="NATIONAL_PARK", name="Kahurangi National Park", nid=3),
                   feat(box(100, 100, 200, 200), t="CONSERVATION_AREA", name=None, nid=4),
                   feat(box(5000, 5000, 5100, 5100), t="WILDLIFE_AREA", name="Far Wildlife", nid=5, start=MS_2027)])
    assert C.columns(place(parcels, L2), L2.lands, m)["cons_note_map"] == notes
    # more than three marginal strips: three named, "and N more"
    S = made_up(*[feat(box(10 * i, 0, 10 * i + 10, 10), t="MARGINAL_STRIP", name=f"S{i}", nid=i + 1) for i in range(5)])
    n = C.note_map(place([box(0, 0, 50, 10)], S)[0], S.lands)
    assert n == ("S0 (Marginal strip), 20%; S1 (Marginal strip), 20%; S2 (Marginal strip), 20%; and 2 more. "
                 "Touches a marginal strip (S0, S1, S2 and 2 more): public access along the water"), n
    # the page's words, once: source and dates, credit, caveat, what a marginal strip is; "as of" for kept lands
    p = C.page_note(m)
    assert p == ("DOC Public Conservation Land (layer last edited 2026-12-04), fetched 2026-12-05. " + C.SOURCE["credit"]
                 + ". Indicative boundaries; check with DOC and the title. A marginal strip is " + C.STRIP_TEXT + ".")
    kept = meta(stale=dict(since="2027-01-01T02:00:00Z", last_tried="2027-02-01T02:00:00Z", reason="HTTP 503"))
    assert "as of 2026-12-05" in C.page_note(kept) and "as of" not in C.note_map(res[1], L.lands)


# ---- the monthly fetch keeps last month's lands (keep_last.py) ----
MONTH1 = [feat(box(0, 0, 100, 100), nid=1), feat(box(200, 0, 300, 100), t="MARGINAL_STRIP", nid=2),
          feat(box(400, 0, 500, 100), t="NATIONAL_PARK", nid=3), feat(box(600, 0, 700, 100), nid=4, end=MS_2026_06)]


def reader(answer):
    def read(s, now):
        if isinstance(answer, Exception): raise answer
        lands, counts = C.features_to_lands(answer, now)
        return lands, counts, "2026-11-30"
    return read


def lands_in(out): return len(pd.read_parquet(os.path.join(out, "lands.parquet")))


def first_month():
    d = tempfile.mkdtemp(); C.fetch(d, read=reader(MONTH1), now="2026-11-05T02:00:00Z"); return d


def test_fetch_records_classes_ended_and_edit_date():
    d = tempfile.mkdtemp(); m = C.fetch(d, read=reader(MONTH1), now=NOW)[K]
    assert lands_in(d) == 3 and m["areas"] == 3 and m["ended"] == 1 and m["edited"] == "2026-11-30"
    assert m["classes"]["Reserve"] == 1 and m["classes"]["Marginal strip"] == 1 and m["credit"] == C.SOURCE["credit"]


def test_a_fetch_that_fails_keeps_last_months_lands_marked_stale():
    d = first_month()
    m = C.fetch(d, read=reader(RuntimeError("HTTP 503")), now=NOW)[K]
    assert lands_in(d) == 3 and m["fetched"].startswith("2026-11-05") and m["stale"]["since"] == NOW and "503" in m["stale"]["reason"]
    m = C.fetch(d, read=reader(RuntimeError("HTTP 502")), now="2027-01-05T02:00:00Z")[K]
    assert m["stale"]["since"] == NOW and m["fetched"].startswith("2026-11-05")   # stale since it first went wrong


def test_a_fetch_with_an_unknown_type_or_reading_empty_keeps_last_months():
    d = first_month()
    def bad(s, now): return C.features_to_lands(MONTH1 + [feat(box(0, 0, 1, 1), t="SANCTUARY")], now) + ("x",)
    m = C.fetch(d, read=bad, now=NOW)[K]
    assert lands_in(d) == 3 and "SANCTUARY" in m["stale"]["reason"]
    m = C.fetch(d, read=reader([]), now=NOW)[K]
    assert lands_in(d) == 3 and "no areas" in m["stale"]["reason"]


def test_a_fetch_that_shrank_under_half_keeps_last_months_and_a_changed_one_is_taken():
    d = first_month()
    m = C.fetch(d, read=reader(MONTH1[:1]), now=NOW)[K]
    assert lands_in(d) == 3 and "shrunk to 1 areas from 3" in m["stale"]["reason"]
    m = C.fetch(d, read=reader(MONTH1[:2] + [feat(box(400, 0, 480, 100), t="NATIONAL_PARK", nid=3)]), now=NOW)[K]
    assert lands_in(d) == 3 and not m.get("stale") and m["fetched"] == NOW


def test_a_first_fetch_that_fails_writes_nothing():
    d = tempfile.mkdtemp()
    try: C.fetch(d, read=reader(RuntimeError("down")), now=NOW); assert False
    except RuntimeError as e: assert "no public conservation land could be read" in str(e)
    assert os.listdir(d) == []


def test_build_refuses_a_lands_file_and_record_from_different_fetches():
    d = first_month(); m = json.load(open(os.path.join(d, "lands.json"))); m[K]["areas"] = 4
    json.dump(m, open(os.path.join(d, "lands.json"), "w"))
    try: C.build(os.path.join(d, "none.parquet"), d); assert False
    except RuntimeError as e: assert "not from the same fetch" in str(e)


def test_build_writes_every_parcel_in_order_with_the_columns_counts_and_record():
    import keep_last
    d = first_month(); C.fetch(d, read=reader(RuntimeError("down")), now=NOW)   # kept: the note says as of
    idx = os.path.join(d, "index.parquet")
    geoms = [box(10, 10, 20, 20), box(150, 0, 200, 10), box(9000, 0, 9010, 10), box(300, 0, 320, 10), box(-50, 0, 50, 10)]
    pd.DataFrame(dict(parcel_id=[5, 1, 3, 2, 4], territorial_authority=["A"] * 5,
                      geometry_wkb=[shapely.to_wkb(g) for g in geoms])).to_parquet(idx)
    df = C.build(idx, d, chunk=2)   # placed two at a time
    assert list(df.columns) == ["parcel_id", "cons_type", "cons_dist_m", "cons_name", "cons_pct", "cons_strip_m", "cons_note", "cons_note_map"]
    df = df.set_index("parcel_id"); assert list(df.index) == [1, 2, 3, 4, 5]
    assert df.loc[5, "cons_type"] == "Reserve" and df.loc[5, "cons_pct"] == 100.0 and df.loc[5, "cons_dist_m"] == 0
    assert df.loc[1, "cons_type"] == "Marginal strip" and df.loc[1, "cons_strip_m"] == 0 and df.loc[1, "cons_pct"] == 0
    assert df.loc[3, "cons_type"] == C.NONE and pd.isna(df.loc[3, "cons_dist_m"]) and pd.isna(df.loc[3, "cons_strip_m"])
    assert df.loc[4, "cons_pct"] == 50.0 and df.loc[2, "cons_strip_m"] == 0
    assert all("as of 2026-11-05" in n and C.SOURCE["credit"] in n for n in df["cons_note"])
    b = json.load(open(os.path.join(d, "build.json")))
    assert b["counts"][K]["parcels"] == 5 and b["counts"][K][C.NONE] == 1 and b["counts"][K]["touching_strip"] == 2 and list(b["stale"]) == [K]
    assert b["parcels"] == 5 and b["sha256"] == keep_last.file_sha256(os.path.join(d, "parcel_conservation.parquet"))
    assert pd.isna(df.loc[3, "cons_note_map"]) and df.loc[5, "cons_note_map"] == "R (Reserve), 100%"
    assert all("as of" not in n for n in df["cons_note_map"].dropna())   # kept lands: said once on the page instead
    lm = json.load(open(os.path.join(d, "lands.json")))[K]
    assert b["lands"] == lm and "as of 2026-11-05" in C.page_note(b["lands"])   # the page's words from the placed lands
    assert b["sources"] == {K: "2026-11-05T02:00:00Z"} and not [f for f in os.listdir(d) if f.endswith(".tmp")]


def test_the_register_has_the_columns_with_doc_credit():
    sys.path.insert(0, os.path.join(HERE, "..", "service")); import catalogue
    src, cols = catalogue.load_national()
    r = src["conservation"]
    assert r["licence_cleared"] and C.SOURCE["credit"] in r["licence"] and "Creative Commons Attribution 4.0 International" in r["licence"]
    assert C.CAVEAT in r["notes"] and "End_Date" in r["notes"] and "Start_Date" in r["notes"]
    for k in ("cons_type", "cons_dist_m", "cons_name", "cons_pct", "cons_strip_m", "cons_note"):
        m = catalogue.National.column_meta(k)
        assert m and m["licence_cleared"] and m["sources"] == ["parcels", "conservation"], k
    assert "never a search condition" in catalogue.National.column_meta("cons_note")["meaning"]


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
