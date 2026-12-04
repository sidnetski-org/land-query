"""Tests for DOC tracks per parcel (T-139). Placement on the real DOC fixture (a 10 km window of DOC's Tracks layer at
Punakaiki, fixtures/tracks) and on made-up lines; fetches with stand-in readers and a stand-in server; no network
access. Run: python3 test_tracks.py"""
import json, os, random, sys, tempfile
import numpy as np, pandas as pd, shapely
from shapely.geometry import LineString, MultiLineString, box, mapping
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tracks as T

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "tracks")
NOW = "2026-12-05T02:00:00Z"
K = T.SOURCE["source"]


def fixture_feats():
    return json.load(open(os.path.join(FIX, "tracks_punakaiki_sample.geojson")))["features"]


def meta(**kw): return dict(T.SOURCE, fetched=NOW, edited="2026-12-04", **kw)


KEY = {v: k for k, v in T.KEYS.items()}


def feat(g, t="Walking Track", name="W", oid=1, key="same", otype="Track Visitor", floc="X-TK01", status="OPEN", system="CRTE"):
    p = dict(OBJECTID=oid, TechObjectName=name, FlocID=floc, ObjectType=otype, SubObjectType=t,
             SubObjectTypeKey=KEY.get(t) if key == "same" else key, GISStatusStr="To be Actioned")
    if status is not None: p.update(CharName2="USER_STATUS", CharValue2=status)
    if system is not None: p.update(CharName15="SYSTEM_STATUS", CharValue15=system)
    return dict(type="Feature", geometry=mapping(g) if g is not None else None, properties=p)


def made_up(*feats): return T.Tracks(T.features_to_tracks(list(feats))[0])


def place(parcels, L): return T.place(np.array(parcels, dtype=object), L)


# ---- the fixture: DOC's layer as read ----

def test_the_fixtures_types_map_to_the_classes_and_the_wheelchair_walk_is_worded_as_doc_means_it():
    tracks, counts = T.features_to_tracks(fixture_feats())
    assert counts == dict(left_out=0, type_from_key=0, untyped=0, empty=0, not_open=0) and len(tracks) == 13
    assert {x["cls"] for x in tracks} == {"Short walk", "Short walk, easy access (wheelchair)", "Walking track", "Great Walk",
                                          "Tramping track", "Route"}
    w = next(x for x in tracks if x["doc_type"] == "Short Walk (disabled)")
    assert w["name"] == "Dolomite Point Walk" and w["cls"] == "Short walk, easy access (wheelchair)"
    assert [x["oid"] for x in tracks] == sorted(x["oid"] for x in tracks)


def test_the_classes_never_say_closed_disabled_or_open():
    for words in T.CLASSES + [T.CAVEAT, T.PAGE_EXTRA]:
        low = words.lower()
        assert "disabled" not in low and "closed" not in low and " open" not in low, words


def test_the_fixture_placed_in_bulk():
    L = T.Tracks(T.features_to_tracks(fixture_feats())[0])
    xs, ys = np.meshgrid(np.arange(1462000, 1468000, 200.0), np.arange(5332000, 5338000, 200.0))
    res = place(list(shapely.box(xs.ravel(), ys.ravel(), xs.ravel() + 20, ys.ravel() + 30)), L)
    assert all(r["dist"] is not None for r in res)   # nothing in the window is 5 km from a track
    assert sum(r["dist"] == 0 for r in res) > 0 and {L.tracks[r["track"]]["cls"] for r in res} >= {"Great Walk", "Short walk"}
    # a parcel on the Truman Track, and one 100 m beside its line
    tr = next(x for x in L.tracks if x["name"] == "Truman Track")
    p = shapely.line_interpolate_point(tr["geom"], 0.5, normalized=True)
    on, near = p.buffer(10, quad_segs=2), None
    r = place([on], L)[0]
    assert r["dist"] == 0 and "Truman Track (Short walk)" in T.note_map(r, L.tracks)
    for dx, dy in [(100, 0), (-100, 0), (0, 100), (0, -100)]:
        b = box(p.x + dx - 5, p.y + dy - 5, p.x + dx + 5, p.y + dy + 5)
        d = min(b.distance(x["geom"]) for x in L.tracks)
        if d > T.TOUCH: near = (b, d); break
    r = place([near[0]], L)[0]
    assert r["dist"] == round(near[1]) and r["dist"] > 0


# ---- the read: types, keys, what is left out, what is malformed ----

def test_only_tracks_doc_records_as_open_are_placed_found_by_field_name():
    """5 Dec (chief of staff): DOC's USER_STATUS CLSD (131 records), REMD, INIT, a missing status or SYSTEM_STATUS INAC
    leave the track out, counted; the status is found by its CharName, wherever DOC puts it."""
    from shapely.geometry import LineString
    line = LineString([(0, 0), (100, 0)])
    moved = feat(line, oid=9); pr = moved["properties"]; pr.pop("CharName2"); pr.pop("CharValue2"); pr.update(CharName7="USER_STATUS", CharValue7="OPEN")
    tracks, counts = T.features_to_tracks([feat(line, oid=1), feat(line, oid=2, status="CLSD"), feat(line, oid=3, status="REMD"),
                                           feat(line, oid=4, status="INIT"), feat(line, oid=5, status=None),
                                           feat(line, oid=6, system="INAC"), feat(line, oid=7, system=None), moved])
    assert [x["oid"] for x in tracks] == [1, 7, 9] and counts["not_open"] == 5, (tracks, counts)
    real = json.load(open(os.path.join(HERE, "fixtures", "tracks", "tracks_punakaiki_sample.geojson")))["features"]
    assert all(any(k.startswith("CharName") for k in f["properties"]) for f in real)   # the fixture keeps DOC's status pairs


def test_pavement_is_left_out_and_counted_and_an_empty_type_takes_its_key():
    tracks, counts = T.features_to_tracks([
        feat(LineString([(0, 0), (10, 0)]), t="Pavement", name="School Path", oid=1),
        feat(LineString([(0, 10), (10, 10)]), t=None, key="TRAVI-ESTR", name=None, oid=2),
        feat(LineString([(0, 20), (10, 20)]), t=None, key=None, oid=3),
        feat(None, oid=4), feat(LineString([(0, 30), (10, 30)]), t="Cycle Track", oid=5)])
    assert counts == dict(left_out=1, type_from_key=1, untyped=1, empty=1, not_open=0)
    assert [(x["oid"], x["cls"], x["name"]) for x in tracks] == [(2, "Easy tramping track", None), (5, "Cycle track", "W")]


def test_an_unknown_type_key_object_type_missing_field_or_area_makes_the_read_malformed():
    for f, why in [(feat(LineString([(0, 0), (1, 0)]), t="Ski Trail"), "Ski Trail"),
                   (feat(LineString([(0, 0), (1, 0)]), key="TRAVI-SKI"), "TRAVI-SKI"),
                   (feat(LineString([(0, 0), (1, 0)]), otype="Track Service"), "Track Service"),
                   (feat(box(0, 0, 10, 10)), "Polygon"),
                   (dict(feat(LineString([(0, 0), (1, 0)])), properties={"SubObjectType": "Route"}), "not in the layer")]:
        try: T.features_to_tracks([f]); assert False, why
        except RuntimeError as e: assert why in str(e), e


# ---- made-up lines: distance, touching, ties, cap ----

def test_at_the_parcel_is_distance_0_within_3_m_and_farther_is_straight_line_metres():
    L = made_up(feat(LineString([(0, -100), (0, 100)])))
    r = place([box(-10, -10, 10, 10), box(2.5, 0, 20, 10), box(3.6, 0, 20, 10), box(250.4, 0, 260, 10)], L)
    assert [x["dist"] for x in r] == [0.0, 0.0, 4.0, 250.0], [x["dist"] for x in r]
    assert r[0]["at"] == [0] and r[2]["at"] == [] and r[2]["track"] == 0


def test_past_the_cap_is_none_within_5_km_and_no_shape_is_empty():
    L = made_up(feat(LineString([(0, 0), (0, 100)])))
    r = place([box(4999, 0, 5010, 10), box(5001, 0, 5010, 10), None, shapely.Polygon()], L)
    assert r[0]["dist"] == 4999.0 and r[1]["dist"] is None
    cols = T.columns(r, L.tracks, meta())
    assert cols["track_type"] == ["Walking track", T.NONE, None, None] and cols["track_dist_m"] == [4999.0, None, None, None]
    assert cols["track_note"][1].startswith("No DOC track within 5 km") and cols["track_note"][2] is None
    assert cols["track_note_map"][1:] == [None, None, None] and T.NONE == "None within 5 km" and T.CAP == 5000


def test_ties_and_several_at_the_parcel_go_in_class_order_and_the_map_names_three():
    L = made_up(feat(LineString([(0, 0), (0, 100)]), t="Route", name="R", oid=9),
                feat(LineString([(5, 0), (5, 100)]), t="Great Walk", name="G", oid=8),
                feat(LineString([(-5, 0), (-5, 100)]), t="Short Walk", name="S", oid=7),
                feat(LineString([(8, 0), (8, 100)]), t="Short Walk (disabled)", name="D", oid=6),
                feat(LineString([(300, 0), (300, 100)]), t="Tramping Track", name="T1", oid=5),
                feat(LineString([(400, 0), (400, 100)]), t="Walking Track", name="W1", oid=4))
    r = place([box(-6, 10, 9, 20), box(349, 10, 351, 20)], L)
    assert [L.tracks[t]["name"] for t in r[0]["at"]] == ["S", "D", "G", "R"]
    assert T.note_map(r[0], L.tracks) == ("S (Short walk), at the parcel; D (Short walk, easy access (wheelchair)), at the parcel; "
                                         "G (Great Walk), at the parcel; and 1 more")
    assert r[1]["dist"] == 49.0 and L.tracks[r[1]["track"]]["name"] == "W1"   # 49 m to both: the walking track first
    assert T.note_map(r[1], L.tracks) == "W1 (Walking track), 49 m"


def test_a_line_cut_into_pieces_gives_the_same_distances():
    ring = LineString(shapely.Point(0, 0).buffer(1000, quad_segs=400).exterior.coords)   # 1,601 points
    g, owner = T.pieces([ring], max_vertices=50)
    assert len(g) > 30 and set(owner.tolist()) == {0} and all(shapely.get_num_coordinates(x) <= 50 for x in g)
    assert abs(sum(x.length for x in g) - ring.length) < 1e-6
    L = made_up(feat(ring)); W = made_up(feat(ring)); W.geom, W.owner = np.array([ring], dtype=object), np.array([0])
    W.tree = shapely.STRtree(W.geom)
    ps = [box(990, -5, 1100, 5), box(1500, 0, 1510, 10), box(-20, -20, 20, 20), box(700, 700, 800, 800)]
    assert [x["dist"] for x in place(ps, L)] == [x["dist"] for x in place(ps, W)]
    mls = MultiLineString([[(0, 0), (10, 0)], [(20, 0), (30, 0)]])
    g, owner = T.pieces([mls]); assert len(g) == 2 and owner.tolist() == [0, 0]


def test_the_same_tracks_in_another_order_give_the_same_columns():
    feats = [feat(LineString([(i * 50, 0), (i * 50, 100)]), t=t, name=f"N{i}", oid=100 - i)
             for i, t in enumerate(["Route", "Great Walk", "Short Walk", "Tramping Track", "Cycle Track", "Walking Track"])]
    parcels = [box(x, 20, x + 30, 40) for x in range(-100, 400, 17)] + [box(9000, 0, 9010, 10)]
    a = T.columns(place(parcels, made_up(*feats)), made_up(*feats).tracks, meta())
    shuffled = feats[:]; random.Random(3).shuffle(shuffled)
    L2 = made_up(*shuffled)
    assert T.columns(place(parcels, L2), L2.tracks, meta()) == a


# ---- the words ----

def test_the_services_note_has_doc_record_dates_out_of_date_credit_and_caveat():
    L = made_up(feat(LineString([(0, 0), (0, 100)]), t="Tramping Track", name="Coppermine Track", floc="NAPTAUPH-TK01"))
    r = place([box(150, 0, 160, 10), box(-5, 0, 5, 10)], L)
    n = T.note_text(r[0], L.tracks, meta())
    assert n.startswith("Nearest DOC track: Coppermine Track (Tramping track; DOC: Tramping Track, asset NAPTAUPH-TK01), "
                        "150 m away in a straight line (not a walking distance).")
    assert "DOC Tracks (layer last edited 2026-12-04), acquired from DOC on 2026-12-05; it may now be out of date." in n
    assert T.SOURCE["credit"] in n and n.endswith(T.CAVEAT + ".")
    assert T.SOURCE["credit"] == "Contains DOC Tracks data from the Department of Conservation, licensed CC BY 4.0"
    assert T.CAVEAT == "DOC's asset record, not track status: check doc.govt.nz before going"
    assert T.note_text(r[1], L.tracks, meta()).startswith("DOC track at the parcel (crossing it or within 3 m of its boundary): Coppermine Track")
    kept = meta(stale=dict(since="2027-01-01T02:00:00Z", last_tried="2027-02-01T02:00:00Z", reason="HTTP 503"))
    assert "as of 2026-12-05" in T.note_text(r[0], L.tracks, kept) and "may now be out of date" in T.note_text(r[0], L.tracks, kept)


def test_the_map_note_is_short_and_the_page_note_says_the_fixed_words_once():
    L = made_up(feat(LineString([(0, 0), (0, 100)]), t="Great Walk", name="Paparoa Tk- Pororari Hut-Inland Pack Tk"),
                feat(LineString([(50, 0), (50, 100)]), t=None, key="TRAVI-WATR", name=None, oid=2))
    res = place([box(-5, 0, 5, 10), box(120, 0, 130, 10), box(20000, 0, 20010, 10)], L)
    notes = T.columns(res, L.tracks, meta())["track_note_map"]
    assert notes == ["Paparoa Tk- Pororari Hut-Inland Pack Tk (Great Walk), at the parcel", "unnamed (Walking track), 70 m", None]
    full = T.columns(res, L.tracks, meta())["track_note"]
    for short, long in zip(notes, full):
        if short is None: continue
        for fixed in (T.SOURCE["credit"], T.CAVEAT, "acquired", "out of date", "DOC:", "asset"):
            assert fixed not in short, (fixed, short)
        assert len(short) < len(long)
    p = T.page_note(meta())
    assert p == ("DOC Tracks (layer last edited 2026-12-04), acquired from DOC on 2026-12-05; it may now be out of date. "
                 + T.SOURCE["credit"] + ". " + T.CAVEAT + ". " + T.PAGE_EXTRA + ".")
    assert p.count(T.SOURCE["credit"]) == 1
    kept = meta(stale=dict(since="2027-01-01T02:00:00Z", last_tried="2027-02-01T02:00:00Z", reason="HTTP 503"))
    assert "as of 2026-12-05" in T.page_note(kept)


# ---- the read from DOC's server (stand-in) and the monthly fetch (keep_last.py) ----

def server(layer=None, item=None, feats=None):
    layer = dict(geometryType="esriGeometryPolyline", editingInfo=dict(lastEditDate=1764806400000)) if layer is None else layer
    item = dict(title="DOC Tracks", licenseInfo="... Creative Commons Attribution 4.0 International ...") if item is None else item
    asked = []
    def get(url, params, timeout=0): asked.append(url); return item if url == T.ITEM else layer
    def query_all(url, q, page_size=None): asked.append((url, q["outSR"], q["maxAllowableOffset"])); return feats if feats is not None else fixture_feats()
    return get, query_all, asked


def test_the_read_checks_the_licence_in_the_item_record_and_that_the_layer_is_lines():
    get, qa, asked = server()
    tracks, counts, edited = T.read_source(T.SOURCE, NOW, get, qa)
    assert len(tracks) == 13 and edited == "2025-12-04" and T.ITEM in asked and (T.SOURCE["url"], 2193, 1) in asked
    assert T.SOURCE["url"].endswith("/DOC_Tracks_Open_Data/FeatureServer/0") and "EAM" not in T.SOURCE["url"]
    for layer, item, why in [
            (None, dict(title="DOC Tracks", licenseInfo=""), "licenseInfo"),                          # licence gone
            (dict(geometryType="esriGeometryPolyline", description="Creative Commons Attribution 4.0 International"),
             dict(title="DOC Tracks", licenseInfo=None), "licenseInfo"),                              # moved to the layer
            (None, dict(title="Deprecated Dataset", licenseInfo="Creative Commons Attribution 4.0 International"), "Deprecated"),
            (dict(geometryType="esriGeometryPolygon"), None, "not lines")]:
        get, qa, _ = server(layer, item)
        try: T.read_source(T.SOURCE, NOW, get, qa); assert False, why
        except RuntimeError as e: assert why in str(e), e


MONTH1 = [feat(LineString([(0, 0), (0, 1000)]), oid=1), feat(LineString([(100, 0), (100, 1000)]), t="Great Walk", oid=2),
          feat(LineString([(200, 0), (200, 1000)]), t="Route", oid=3), feat(LineString([(300, 0), (310, 0)]), t="Pavement", oid=4)]


def reader(answer):
    def read(s, now):
        if isinstance(answer, Exception): raise answer
        return T.features_to_tracks(answer) + ("2026-11-30",)
    return read


def tracks_in(out): return len(pd.read_parquet(os.path.join(out, "tracks.parquet")))


def first_month():
    d = tempfile.mkdtemp(); T.fetch(d, read=reader(MONTH1), now="2026-11-05T02:00:00Z"); return d


def test_fetch_records_classes_left_out_length_and_edit_date():
    d = tempfile.mkdtemp(); m = T.fetch(d, read=reader(MONTH1), now=NOW)[K]
    assert tracks_in(d) == 3 and m["tracks"] == 3 and m["left_out"] == 1 and m["edited"] == "2026-11-30" and m["km"] == 3.0
    assert m["classes"]["Great Walk"] == 1 and m["credit"] == T.SOURCE["credit"] and m["item"] == T.ITEM


def test_a_fetch_that_fails_keeps_last_months_tracks_marked_stale():
    d = first_month()
    m = T.fetch(d, read=reader(RuntimeError("HTTP 503")), now=NOW)[K]
    assert tracks_in(d) == 3 and m["fetched"].startswith("2026-11-05") and m["stale"]["since"] == NOW and "503" in m["stale"]["reason"]
    m = T.fetch(d, read=reader(RuntimeError("HTTP 502")), now="2027-01-05T02:00:00Z")[K]
    assert m["stale"]["since"] == NOW and m["fetched"].startswith("2026-11-05")


def test_a_fetch_with_an_unknown_type_a_moved_licence_or_reading_empty_keeps_last_months():
    d = first_month()
    def bad(s, now): return T.features_to_tracks(MONTH1 + [feat(LineString([(0, 0), (1, 1)]), t="Ski Trail")]) + ("x",)
    m = T.fetch(d, read=bad, now=NOW)[K]
    assert tracks_in(d) == 3 and "Ski Trail" in m["stale"]["reason"]
    get, qa, _ = server(item=dict(title="DOC Tracks", licenseInfo="See the layer"), feats=MONTH1)
    m = T.fetch(d, read=lambda s, now: T.read_source(s, now, get, qa), now=NOW)[K]
    assert tracks_in(d) == 3 and "licenseInfo" in m["stale"]["reason"]
    m = T.fetch(d, read=reader([]), now=NOW)[K]
    assert tracks_in(d) == 3 and "no tracks read" in m["stale"]["reason"]


def test_a_fetch_that_shrank_under_half_by_count_or_length_keeps_last_months_and_a_changed_one_is_taken():
    d = first_month()
    m = T.fetch(d, read=reader(MONTH1[:1]), now=NOW)[K]
    assert tracks_in(d) == 3 and "shrunk to 1 tracks from 3" in m["stale"]["reason"]
    short = [feat(LineString([(x, 0), (x, 300)]), oid=i + 1) for i, x in enumerate((0, 100, 200))]
    m = T.fetch(d, read=reader(short), now=NOW)[K]
    assert tracks_in(d) == 3 and "shrunk to 1 km of track from 3 km" in m["stale"]["reason"], m["stale"]
    m = T.fetch(d, read=reader(MONTH1[:2] + [feat(LineString([(200, 0), (200, 800)]), t="Route", oid=3)]), now=NOW)[K]
    assert tracks_in(d) == 3 and not m.get("stale") and m["fetched"] == NOW and m["km"] == 2.8


def test_a_first_fetch_that_fails_writes_nothing():
    d = tempfile.mkdtemp()
    try: T.fetch(d, read=reader(RuntimeError("down")), now=NOW); assert False
    except RuntimeError as e: assert "no DOC tracks could be read" in str(e)
    assert os.listdir(d) == []


def test_build_refuses_a_tracks_file_and_record_from_different_fetches():
    d = first_month(); m = json.load(open(os.path.join(d, "tracks.json"))); m[K]["tracks"] = 4
    json.dump(m, open(os.path.join(d, "tracks.json"), "w"))
    try: T.build(os.path.join(d, "none.parquet"), d); assert False
    except RuntimeError as e: assert "not from the same fetch" in str(e)


def test_build_writes_every_parcel_in_order_with_the_columns_counts_and_record():
    import keep_last
    d = first_month(); T.fetch(d, read=reader(RuntimeError("down")), now=NOW)   # kept: the words say as of
    idx = os.path.join(d, "index.parquet")
    geoms = [box(-10, 10, 10, 20), box(150, 0, 160, 10), box(9000, 0, 9010, 10), box(90, 500, 110, 510), None]
    pd.DataFrame(dict(parcel_id=[5, 1, 3, 2, 4], territorial_authority=["A"] * 5,
                      geometry_wkb=[shapely.to_wkb(g) if g is not None else None for g in geoms])).to_parquet(idx)
    df = T.build(idx, d, chunk=2)
    assert list(df.columns) == ["parcel_id", "track_type", "track_dist_m", "track_name", "track_note", "track_note_map"]
    df = df.set_index("parcel_id"); assert list(df.index) == [1, 2, 3, 4, 5]
    assert df.loc[5, "track_type"] == "Walking track" and df.loc[5, "track_dist_m"] == 0 and df.loc[5, "track_note_map"] == "W (Walking track), at the parcel"
    assert df.loc[1, "track_type"] == "Route" and df.loc[1, "track_dist_m"] == 40 and df.loc[2, "track_type"] == "Great Walk"
    assert df.loc[3, "track_type"] == T.NONE and pd.isna(df.loc[3, "track_dist_m"]) and pd.isna(df.loc[3, "track_note_map"])
    assert pd.isna(df.loc[4, "track_type"]) and pd.isna(df.loc[4, "track_note"])
    assert all("as of 2026-11-05" in n and T.SOURCE["credit"] in n for n in df["track_note"].dropna())
    assert all("as of" not in n for n in df["track_note_map"].dropna())
    b = json.load(open(os.path.join(d, "build.json")))
    assert b["counts"][K]["parcels"] == 5 and b["counts"][K][T.NONE] == 1 and b["counts"][K]["at_parcel"] == 2 and b["counts"][K]["no_shape"] == 1
    assert b["parcels"] == 5 and b["sha256"] == keep_last.file_sha256(os.path.join(d, "parcel_tracks.parquet")) and list(b["stale"]) == [K]
    assert b["tracks"] == json.load(open(os.path.join(d, "tracks.json")))[K] and "as of 2026-11-05" in T.page_note(b["tracks"])
    assert b["sources"] == {K: "2026-11-05T02:00:00Z"} and not [f for f in os.listdir(d) if f.endswith(".tmp")]


def test_the_register_has_the_columns_with_doc_credit():
    sys.path.insert(0, os.path.join(HERE, "..", "service")); import catalogue
    src, cols = catalogue.load_national()
    r = src["tracks"]
    assert r["licence_cleared"] and T.SOURCE["credit"] in r["licence"] and "Creative Commons Attribution 4.0 International" in r["licence"]
    assert T.CAVEAT in r["notes"] and "Pavement" in r["notes"] and "Deprecated" in r["dataset"]
    for k in ("track_type", "track_dist_m", "track_name", "track_note"):
        m = catalogue.National.column_meta(k)
        assert m and m["licence_cleared"] and m["sources"] == ["parcels", "tracks"], k
    assert "never a search condition" in catalogue.National.column_meta("track_note")["meaning"]


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
