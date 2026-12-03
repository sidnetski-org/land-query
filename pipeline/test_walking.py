"""Tests for walking distances (T-135) on a made-up network; no network access. Run: python3 test_walking.py"""
import os, sys
import numpy as np, shapely
from scipy.spatial import cKDTree
from shapely.geometry import box, LineString
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import walking as W


def net():
    """A street along y=0 from x=0 to 1000 (nodes every 100 m), a side path up from x=500 to (500, 300), and an island
    (two nodes at x=5000) joined to nothing. OSM ids 1..11 on the street, 20..22 up the path, 90, 91 the island.
    The street is mapped twice between 1 and 2 (a duplicate way): the pair keeps one edge."""
    ids, lon, lat, a, b = [], [], [], [], []
    for k in range(11): ids.append(k + 1); lon.append(k * 100.0); lat.append(0.0)
    for k, yy in enumerate([100.0, 200.0, 300.0]): ids.append(20 + k); lon.append(500.0); lat.append(yy)
    ids += [90, 91]; lon += [5000.0, 5100.0]; lat += [0.0, 0.0]
    for k in range(1, 11): a.append(k); b.append(k + 1)
    a += [1, 6, 20, 21, 90]; b += [2, 20, 21, 22, 91]
    uid, nx, ny, lo, hi, w = W.graph(ids, np.array(lon), np.array(lat), a, b)
    return uid, nx, ny, lo, hi, w


def test_graph_keeps_one_edge_per_pair_and_measures_in_metres():
    uid, nx, ny, lo, hi, w = net()
    assert len(uid) == 16 and len(lo) == 14   # 10 street + 3 path + 1 island; the duplicate 1-2 dropped
    assert np.allclose(sorted(set(np.round(w))), [100.0])


def test_nearest_place_by_network_distance_not_straight_line():
    uid, nx, ny, lo, hi, w = net(); tree = cKDTree(np.column_stack([nx, ny]))
    # two schools: A beside the street's west end, B beside the top of the side path (close in a straight line to
    # x=500..800 on the street, but only reachable by walking up the path)
    js = W.joins([("point", (0.0, 10.0)), ("point", (520.0, 300.0))], nx, ny, tree)
    assert js[0][0][0] == int(np.searchsorted(uid, 1)) and abs(js[0][0][1] - 10.0) < 1e-9
    d, src = W.nearest(len(uid), lo, hi, w, js)
    at = lambda osm: int(np.searchsorted(uid, osm))
    assert abs(d[at(1)] - 10.0) < 1e-6 and src[at(1)] == 0
    assert abs(d[at(22)] - 20.0) < 1e-6 and src[at(22)] == 1
    # street node x=800 (id 9): to B = 300 along + 300 up + 20 = 620; to A = 800 + 10 = 810
    assert abs(d[at(9)] - 620.0) < 1e-6 and src[at(9)] == 1
    # the island reaches nothing
    assert not np.isfinite(d[at(90)]) and src[at(90)] == -1


def test_area_and_coast_join_at_their_edges_and_the_limit_cuts():
    uid, nx, ny, lo, hi, w = net(); tree = cKDTree(np.column_stack([nx, ny]))
    park = box(880, -50, 1100, 50)   # covers street nodes x=900, 1000
    coast = LineString([(-1000, -20), (-1000, 20)])   # 1 km west of the street: no node within 30 m
    js = W.joins([("area", park), ("line", coast), ("point", (3000.0, 3000.0))], nx, ny, tree)
    assert sorted(uid[[k for k, _ in js[0]]].tolist()) == [10, 11] and all(l <= 1e-3 for _, l in js[0])
    assert js[1] == [] and js[2] == []   # unreached
    near = W.joins([("area", box(1010, -5, 1100, 5))], nx, ny, tree)   # 10 m east of the last node: joined with a 10 m leg
    assert len(near[0]) == 1 and abs(near[0][0][1] - 10.0) < 1e-9
    d, src = W.nearest(len(uid), lo, hi, w, js, limit=500.0)
    at = lambda osm: int(np.searchsorted(uid, osm))
    assert abs(d[at(6)] - 400.0) < 1e-2 and src[at(6)] == 0
    assert not np.isfinite(d[at(1)]) and src[at(1)] == -1   # 900 m: past the 500 m limit


def test_gp_practices_named_after_a_doctor_are_not_named():
    for n in ["Dr Jane Smith", "Dr. A Lee", "Drs Cammack & Evans"]:
        assert W.public_name("gp", n) == "GP practice", n
    for n in ["The Doctors", "Onslow Medical Centre", "Drury Medical", "Doctors on Riccarton", None]:
        assert W.public_name("gp", n) == n, n
    assert W.public_name("park", "Dr Seuss Reserve") == "Dr Seuss Reserve"   # public place names stay


def test_walkable_tags():
    assert W.walkable({"highway": "footway"}) and W.walkable({"highway": "trunk"})
    assert not W.walkable({"highway": "motorway"}) and not W.walkable({"highway": "footway", "foot": "no"})
    assert not W.walkable({"highway": "service", "access": "private"})
    assert W.walkable({"highway": "service", "access": "private", "foot": "yes"})
    assert W.kinds({"amenity": "school"}) == ["school"] and W.kinds({"public_transport": "platform", "bus": "yes"}) == ["bus_stop"]


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("ok", n)
