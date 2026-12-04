"""Tests for tsunami zones per parcel (T-134) on made-up zones; no network access. Run: python3 test_tsunami.py"""
import os, sys
from shapely.geometry import box
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tsunami as T
from national_index import overlap

META = {"A": dict(districts=["A District", "A2 District"]), "B": dict(districts=["B District"]),
        "C": dict(districts=["C District"], failed="no areas read")}
# region A: a Red strip x 0..10, Orange x 0..30, Yellow x 0..60 (zones nest, as NEMA's do); region B: one Blue zone
ZONES = [(box(0, 0, 10, 100), "A", "Red"), (box(0, 0, 30, 100), "A", "Orange"), (box(0, 0, 60, 100), "A", "Yellow"),
         (box(0, 0, 50, 100), "B", "Blue")]


def run(parcels, districts): return T.parcel_zones(parcels, districts, ZONES, META, overlap)


def test_the_most_severe_zone_touched_and_the_share_in_any_zone():
    r = run([box(5, 0, 25, 10), box(40, 0, 80, 10), box(100, 0, 110, 10)], ["A District"] * 3)
    assert r == [("Red", 100.0), ("Yellow", 50.0), ("Outside", 0.0)], r


def test_only_the_own_districts_region_counts_and_unmapped_or_failed_is_empty():
    r = run([box(5, 0, 25, 10)] * 4, ["B District", "A2 District", "Z District", "C District"])
    assert r == [("Blue", 100.0), ("Red", 100.0), (None, None), (None, None)], r


def test_overlapping_zones_count_once_in_the_share():
    assert run([box(0, 0, 100, 10)], ["A District"]) == [("Red", 60.0)]


def test_a_zone_that_only_grazes_the_parcel_does_not_name_it():
    # 1 m of a 100 m wide parcel in the Red strip (1%), 25 m in Orange: Orange; a sliver alone: Outside, share kept
    r = run([box(9, 0, 109, 10), box(59.5, 0, 159.5, 10)], ["A District"] * 2)
    assert r == [("Orange", 51.0), ("Outside", 0.5)], r


def test_side_by_side_bands_that_together_pass_name_the_largest():
    bands = [(box(0, 0, 7, 100), "B2", "Red"), (box(7, 0, 13, 100), "B2", "Orange")]   # disjoint, as Wairarapa's are
    meta = dict(META, B2=dict(districts=["B2 District"]))
    r = T.parcel_zones([box(0, 0, 100, 10), box(0, 0, 100, 10)], ["B2 District", "B2 District"], bands, meta, overlap)
    assert r[0] == ("Red", 13.0), r


def test_a_covered_parcel_without_a_shape_stays_empty():
    assert run([None], ["A District"]) == [(None, None)]


def test_zone_names_are_read_from_the_first_word():
    assert [T.first_word(v) for v in ["Orange Herekawe Stream", "red", " YELLOW ", None]] == ["Orange", "Red", "Yellow", None]


# ---- the monthly refetch keeps a failed or shrunk source's zones (T-134 follow-up, 4 Dec) ----
import json, tempfile
SRC = [dict(region="A", districts=["A District"], url="a", field="z", licence="CC BY 4.0", note="A zones"),
       dict(region="B", districts=["B District"], url="b", field="z", licence="CC BY 4.0", note="B zones")]
MONTH1 = {"a": [("Red", box(0, 0, 10, 100)), ("Orange", box(0, 0, 30, 100)), ("Yellow", box(0, 0, 60, 100)), ("Yellow", box(200, 0, 260, 100))],
          "b": [("Blue", box(0, 0, 50, 100)), ("Blue", box(100, 0, 150, 100))]}


def reader(answers):
    def read(s):
        a = answers[s["url"]]
        if isinstance(a, Exception): raise a
        return a
    return read


def month(out, answers, now):
    return T.fetch(out, SRC, read=reader(answers), now=now)


def zones_in(out):
    import pandas as pd
    z = pd.read_parquet(os.path.join(out, "zones.parquet"))
    return z.groupby("region").size().to_dict()


def first_month():
    d = tempfile.mkdtemp(); month(d, MONTH1, "2026-11-04T02:00:00Z"); return d


def test_refetch_a_source_that_fails_keeps_last_months_zones_marked_stale():
    d = first_month()
    m = month(d, dict(MONTH1, a=RuntimeError("HTTP 503")), "2026-12-04T02:00:00Z")
    assert zones_in(d) == {"A": 4, "B": 2}
    assert m["A"]["fetched"].startswith("2026-11-04") and m["A"]["stale"]["since"].startswith("2026-12-04") and "503" in m["A"]["stale"]["reason"]
    assert not m["B"].get("stale") and m["B"]["fetched"].startswith("2026-12-04")


def test_refetch_a_source_that_returns_no_areas_keeps_last_months_zones():
    d = first_month()
    m = month(d, dict(MONTH1, a=[]), "2026-12-04T02:00:00Z")
    assert zones_in(d)["A"] == 4 and "no areas" in m["A"]["stale"]["reason"]


def test_refetch_a_malformed_source_keeps_last_months_zones():
    d = first_month()   # a zone value outside the scheme raises in read_source; the same path as any read failure
    m = month(d, dict(MONTH1, a=RuntimeError("zone value 'Purple 10 m' is not one of ['Red', 'Orange', 'Yellow', 'Blue']")), "2026-12-04T02:00:00Z")
    assert zones_in(d)["A"] == 4 and "Purple" in m["A"]["stale"]["reason"]


def test_refetch_a_source_that_shrank_to_half_is_not_trusted():
    d = first_month()
    m = month(d, dict(MONTH1, a=MONTH1["a"][:1]), "2026-12-04T02:00:00Z")          # 1 of 4 areas
    assert zones_in(d)["A"] == 4 and "shrunk to 1 areas from 4" in m["A"]["stale"]["reason"]
    d = first_month()   # as many areas, but under half the ground
    small = [(z, box(0, 0, 1, 10)) for z, _ in MONTH1["a"]]
    m = month(d, dict(MONTH1, a=small), "2026-12-04T02:00:00Z")
    assert zones_in(d)["A"] == 4 and "40 m2 of area from 16,000 m2" in m["A"]["stale"]["reason"]
    import pandas as pd, shapely
    z = pd.read_parquet(os.path.join(d, "zones.parquet")); z = z[z.region == "A"]
    assert float(shapely.area(shapely.from_wkb(z["wkb"].to_numpy())).sum()) == 1000 + 3000 + 6000 + 6000   # last month's shapes, not the small ones


def test_refetch_a_changed_but_valid_source_is_accepted():
    d = first_month()
    changed = [("Red", box(0, 0, 12, 100)), ("Orange", box(0, 0, 35, 100)), ("Yellow", box(0, 0, 70, 100))]   # one fewer, more ground
    m = month(d, dict(MONTH1, a=changed), "2026-12-04T02:00:00Z")
    assert zones_in(d)["A"] == 3 and not m["A"].get("stale") and m["A"]["fetched"].startswith("2026-12-04")


def test_refetch_two_sources_one_failing_keeps_only_that_one_and_takes_the_other_new():
    d = first_month()
    newb = [("Blue", box(0, 0, 60, 100)), ("Blue", box(100, 0, 160, 100))]
    m = month(d, dict(a=RuntimeError("timed out"), b=newb), "2026-12-04T02:00:00Z")
    assert m["A"].get("stale") and not m["B"].get("stale")
    import pandas as pd, shapely
    z = pd.read_parquet(os.path.join(d, "zones.parquet"))
    assert float(shapely.area(shapely.from_wkb(z[z.region == "B"]["wkb"].to_numpy())).sum()) == 12000   # B's new shapes


def test_refetch_failing_again_keeps_the_date_it_first_went_stale():
    d = first_month()
    month(d, dict(MONTH1, a=RuntimeError("down")), "2026-12-04T02:00:00Z")
    m = month(d, dict(MONTH1, a=RuntimeError("still down")), "2027-01-04T02:00:00Z")
    assert m["A"]["fetched"].startswith("2026-11-04") and m["A"]["stale"]["since"].startswith("2026-12-04")
    assert m["A"]["stale"]["last_tried"].startswith("2027-01-04") and zones_in(d)["A"] == 4
    m = month(d, MONTH1, "2027-02-04T02:00:00Z")   # back: fresh again
    assert not m["A"].get("stale") and m["A"]["fetched"].startswith("2027-02-04")


def test_refetch_a_failed_source_with_nothing_to_keep_fails_as_before():
    d = tempfile.mkdtemp()
    m = month(d, dict(MONTH1, a=RuntimeError("down")), "2026-11-04T02:00:00Z")
    assert m["A"]["failed"] and zones_in(d) == {"B": 2}


def test_refetch_when_every_source_fails_with_nothing_kept_writes_nothing():
    d = tempfile.mkdtemp()
    try: month(d, dict(a=RuntimeError("x"), b=[]), "2026-11-04T02:00:00Z"); assert False
    except RuntimeError as e: assert "no tsunami zones" in str(e)
    assert os.listdir(d) == []


def test_refetch_that_crashes_midway_leaves_last_months_files_untouched():
    d = first_month(); before = {f: open(os.path.join(d, f), "rb").read() for f in os.listdir(d)}
    class Boom(BaseException): pass   # not an Exception: a stop, not a source failure
    def read(s):
        if s["region"] == "B": raise Boom()
        return MONTH1["a"]
    try: T.fetch(d, SRC, read=read, now="2026-12-04T02:00:00Z"); assert False
    except Boom: pass
    assert {f: open(os.path.join(d, f), "rb").read() for f in os.listdir(d)} == before


def test_build_refuses_a_zones_file_and_record_from_different_fetches():
    import pandas as pd
    d = first_month(); meta = json.load(open(os.path.join(d, "zones.json"))); meta["A"]["areas"] = 3
    json.dump(meta, open(os.path.join(d, "zones.json"), "w"))
    try: T.check_files(pd.read_parquet(os.path.join(d, "zones.parquet")), meta); assert False
    except RuntimeError as e: assert "not from the same fetch" in str(e)
    try: T.previous(d); assert False   # nor does the next fetch build on them
    except RuntimeError: pass


def test_a_kept_regions_note_says_as_of_its_date():
    d = first_month()
    m = month(d, dict(MONTH1, a=RuntimeError("down")), "2026-12-04T02:00:00Z")
    a, b = T.note_text(m["A"]), T.note_text(m["B"])
    assert "as of 2026-11-04" in a and "since 2026-12-04" in a and "fetched" not in a.split(";")[0]
    assert "as of" not in b and "fetched 2026-12-04" in b


def test_build_from_a_kept_region_writes_as_of_into_each_parcels_note_and_lists_it_stale():
    import pandas as pd, shapely
    d = first_month(); month(d, dict(MONTH1, a=RuntimeError("down")), "2026-12-04T02:00:00Z")
    idx = os.path.join(d, "index.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2], territorial_authority=["A District", "B District"],
                      geometry_wkb=[shapely.to_wkb(box(5, 0, 25, 10)), shapely.to_wkb(box(5, 0, 25, 10))])).to_parquet(idx)
    df = T.build(idx, d)
    assert list(df["tsunami_zone"]) == ["Red", "Blue"]
    assert "as of 2026-11-04" in df["tsunami_zone_note"][0] and "as of" not in df["tsunami_zone_note"][1]
    b = json.load(open(os.path.join(d, "build.json")))
    assert list(b["stale"]) == ["A"] and b["stale"]["A"]["as_of"] == "2026-11-04"
    assert not [f for f in os.listdir(d) if f.endswith(".tmp")]


def test_build_json_names_the_index_build_the_file_and_the_fetches_it_was_placed_with():
    """5 Dec (T-134 into the query services): prepare_national.py refuses a parcel file of another index build, or one
    placed before a refetch; build.json says which index (provenance.json beside it), its rows and sha256, and each
    region's fetch time as zones.json had it."""
    import pandas as pd, shapely, keep_last
    d = first_month(); month(d, dict(MONTH1, a=RuntimeError("down")), "2026-12-04T02:00:00Z")
    idx = os.path.join(d, "index.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2], territorial_authority=["A District", "B District"],
                      geometry_wkb=[shapely.to_wkb(box(5, 0, 25, 10))] * 2)).to_parquet(idx)
    json.dump(dict(built="2026-12-01T00:00:00Z", commit="abc123"), open(os.path.join(d, "provenance.json"), "w"))
    T.build(idx, d)
    b = json.load(open(os.path.join(d, "build.json"))); z = json.load(open(os.path.join(d, "zones.json")))
    assert (b["index_built"], b["index_commit"], b["parcels"]) == ("2026-12-01T00:00:00Z", "abc123", 2)
    assert b["sha256"] == keep_last.file_sha256(os.path.join(d, "parcel_tsunami.parquet"))
    assert b["sources"] == {r: m["fetched"] for r, m in z.items() if not m.get("failed")} and b["sources"]["A"] == "2026-11-04T02:00:00Z"


def test_the_shrink_rule_is_under_half_by_count_or_by_area():
    import keep_last as K
    prev = [box(0, 0, 10, 10)] * 4
    assert K.shrunk([box(0, 0, 10, 10)] * 2, prev) is None                      # exactly half: taken
    assert "areas from 4" in K.shrunk([box(0, 0, 20, 20)], prev)               # a quarter of the count, as much ground
    assert "m2 of area" in K.shrunk([box(0, 0, 10, 4.9)] * 4, prev)           # as many areas, under half the ground
    assert K.shrunk([box(0, 0, 10, 10)], []) is None and K.shrunk([], []) == "no areas read"


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
