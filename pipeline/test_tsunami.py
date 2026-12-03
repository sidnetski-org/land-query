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


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
