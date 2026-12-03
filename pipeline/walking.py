"""Walking distances (T-135): every parcel's distance along OpenStreetMap paths and roads to the nearest school, bus stop,
supermarket, GP, park and the coast. Design: docs/proposals/2026-12-04-walking-distances.md.

Network distance only, never straight-line (owner, 2026-12-03); the only straight legs are a parcel's walk to its
nearest network node (at most PARCEL_JOIN_M) and a point place's (at most POINT_JOIN_M). Data from OpenStreetMap,
ODbL 1.0, "(c) OpenStreetMap contributors": the output is published as its own file under that licence.

Usage:
  walking.py build PBF INDEX OUT_DIR    # PBF: Geofabrik's new-zealand-latest.osm.pbf; INDEX: the national index.parquet
      Writes OUT_DIR/parcel_walk.parquet (parcel_id, then per measure: walk_<m>_m, walk_<m>_osm, walk_<m>_name) and
      OUT_DIR/places.parquet (measure, osm, name, x, y NZTM2000 of a point on it) and OUT_DIR/walk.json (extract date, counts, places that reach no path, method, licence).
"""
import json, os, re, sys, time
import numpy as np, pandas as pd
import shapely
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

WALK = {"footway", "path", "pedestrian", "steps", "living_street", "residential", "unclassified", "service", "track",
        "tertiary", "tertiary_link", "secondary", "secondary_link", "primary", "primary_link", "trunk", "trunk_link",
        "cycleway", "bridleway", "road"}
FOOT_OK = {"yes", "designated", "permissive"}
MEASURES = ["school", "bus_stop", "supermarket", "gp", "park", "coast"]
POINT_JOIN_M, AREA_EDGE_M, PARCEL_JOIN_M, LIMIT_M = 200.0, 30.0, 500.0, 10_000.0
MIN_EDGE = 1e-3   # csgraph reads a 0 as "no edge": two nodes at one spot are joined at a millimetre


def walkable(tags):
    if tags.get("highway") not in WALK: return False
    foot = tags.get("foot")
    if foot == "no": return False
    if tags.get("access") in ("no", "private") and foot not in FOOT_OK: return False
    return True


def kinds(tags):
    """The measures an OSM object counts for."""
    out = []
    if tags.get("amenity") == "school": out.append("school")
    if tags.get("highway") == "bus_stop" or (tags.get("public_transport") == "platform" and tags.get("bus") == "yes"): out.append("bus_stop")
    if tags.get("shop") == "supermarket": out.append("supermarket")
    if tags.get("amenity") == "doctors" or tags.get("healthcare") == "doctor": out.append("gp")
    if tags.get("leisure") == "park": out.append("park")
    return out


def read_osm(pbf):
    """(walk node ids, lon, lat, edges as pairs of node ids, places, coast lines, extract timestamp)."""
    import osmium
    wkb = osmium.geom.WKBFactory()

    class H(osmium.SimpleHandler):
        def __init__(self):
            super().__init__()
            self.ids, self.lon, self.lat, self.a, self.b = [], [], [], [], []
            self.places, self.coast = [], []   # places: (kind, osm id text, name, "point"|"area", lon/lat or wkb)

        def node(self, n):
            ks = kinds(n.tags)
            if ks and n.location.valid():
                for k in ks: self.places.append((k, f"n{n.id}", n.tags.get("name"), "point", (n.location.lon, n.location.lat)))

        def way(self, w):
            t = w.tags
            if t.get("natural") == "coastline":
                pts = [(nd.lon, nd.lat) for nd in w.nodes if nd.location.valid()]
                if len(pts) > 1: self.coast.append(pts)
            if not walkable(t): return
            prev = None
            for nd in w.nodes:
                if not nd.location.valid(): prev = None; continue
                self.ids.append(nd.ref); self.lon.append(nd.lon); self.lat.append(nd.lat)
                if prev is not None and prev != nd.ref: self.a.append(prev); self.b.append(nd.ref)
                prev = nd.ref

        def area(self, a):
            ks = kinds(a.tags)
            if not ks: return
            try: g = wkb.create_multipolygon(a)
            except Exception: return   # a broken outline: left out (counted by its absence)
            oid = f"w{a.orig_id()}" if a.from_way() else f"r{a.orig_id()}"
            for k in ks: self.places.append((k, oid, a.tags.get("name"), "area", g))

    h = H(); h.apply_file(pbf, locations=True, idx="flex_mem")
    stamp = None
    try:
        hdr = osmium.io.Reader(pbf, osmium.osm.osm_entity_bits.NOTHING).header()
        stamp = hdr.get("osmosis_replication_timestamp") or None
    except Exception: pass
    return h, stamp


PERSON_NAMED = re.compile(r"^\s*drs?\.?\s", re.I)


def public_name(kind, name):
    """The place name as published. A GP practice named after its doctor ("Dr Jane Smith") is shown as "GP practice":
    the distance stays, but a person's name is not attached to every parcel nearby (D-52; 13 of 741 GPs, 4 Dec)."""
    if kind == "gp" and name and PERSON_NAMED.match(name): return "GP practice"
    return name


def to_nztm(lon, lat):
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, 2193, always_xy=True)
    return tr.transform(np.asarray(lon, "f8"), np.asarray(lat, "f8"))


def graph(ids, x, y, a, b):
    """Node index per OSM id, and the undirected edges (i, j, metres), one per pair (the shortest)."""
    uid, first = np.unique(np.asarray(ids, "i8"), return_index=True)
    nx, ny = x[first], y[first]
    i = np.searchsorted(uid, np.asarray(a, "i8")); j = np.searchsorted(uid, np.asarray(b, "i8"))
    lo, hi = np.minimum(i, j), np.maximum(i, j); keep = lo != hi; lo, hi = lo[keep], hi[keep]
    w = np.maximum(np.hypot(nx[lo] - nx[hi], ny[lo] - ny[hi]), MIN_EDGE)
    order = np.lexsort((w, hi, lo)); lo, hi, w = lo[order], hi[order], w[order]
    first = np.ones(len(lo), bool); first[1:] = (lo[1:] != lo[:-1]) | (hi[1:] != hi[:-1])
    return uid, nx, ny, lo[first], hi[first], w[first]


def joins(place_list, nx, ny, tree):
    """For each place: [(node, leg metres)] where it joins the network (empty: unreached)."""
    out = []
    for kind, geom in place_list:
        if kind == "point":
            d, k = tree.query(geom, distance_upper_bound=POINT_JOIN_M)
            out.append([(int(k), max(float(d), MIN_EDGE))] if np.isfinite(d) else [])
        elif kind == "line":   # the coast: nodes within AREA_EDGE_M of points every 20 m along it
            pts = shapely.get_coordinates(shapely.segmentize(geom, 20.0))
            cand = np.unique(np.concatenate([np.asarray(c, "i8") for c in tree.query_ball_point(pts, AREA_EDGE_M + 10.0)] + [np.empty(0, "i8")]))
            leg = shapely.distance(geom, shapely.points(nx[cand], ny[cand])) if len(cand) else np.empty(0)
            out.append([(int(k), max(float(l), MIN_EDGE)) for k, l in zip(cand, leg) if l <= AREA_EDGE_M])
        else:   # area: every node inside it or within AREA_EDGE_M of it
            g = geom; minx, miny, maxx, maxy = g.bounds
            cand = tree.query_ball_point([(minx + maxx) / 2, (miny + maxy) / 2], np.hypot(maxx - minx, maxy - miny) / 2 + AREA_EDGE_M) \
                if (maxx - minx) * (maxy - miny) < 4e8 else _box_nodes(nx, ny, g.bounds)
            cand = np.asarray(cand, "i8")
            leg = shapely.distance(g, shapely.points(nx[cand], ny[cand])) if len(cand) else np.empty(0)   # 0 inside
            out.append([(int(k), max(float(l), MIN_EDGE)) for k, l in zip(cand, leg) if l <= AREA_EDGE_M])
    return out


def _box_nodes(nx, ny, bounds):
    minx, miny, maxx, maxy = bounds
    return np.flatnonzero((nx >= minx - AREA_EDGE_M) & (nx <= maxx + AREA_EDGE_M) & (ny >= miny - AREA_EDGE_M) & (ny <= maxy + AREA_EDGE_M))


def nearest(n_nodes, lo, hi, w, place_joins, limit=LIMIT_M):
    """Multi-source shortest paths: (distance per node, nearest place index per node, -1 for none within limit)."""
    vi, vj, vw, srcs = [], [], [], []
    for p, js in enumerate(place_joins):
        if not js: continue
        v = n_nodes + len(srcs); srcs.append(p)
        for k, leg in js: vi.append(v); vj.append(k); vw.append(leg)
    if not srcs: return np.full(n_nodes, np.inf), np.full(n_nodes, -1)
    n = n_nodes + len(srcs)
    rows = np.concatenate([lo, hi, np.asarray(vi, "i8")]); cols = np.concatenate([hi, lo, np.asarray(vj, "i8")])
    data = np.concatenate([w, w, np.asarray(vw, "f8")])
    g = csr_matrix((data, (rows, cols)), shape=(n, n))   # one entry per pair already: nothing is summed
    d, _, src = dijkstra(g, directed=True, indices=np.arange(n_nodes, n), min_only=True, limit=limit, return_predecessors=True)
    src = np.where(src >= 0, np.asarray(srcs + [-1], "i8")[np.clip(src - n_nodes, 0, len(srcs))], -1)
    return d[:n_nodes], src[:n_nodes]


def build(pbf, index_path, out):
    t0 = time.time(); os.makedirs(out, exist_ok=True)
    h, stamp = read_osm(pbf)
    print(f"osm read {time.time() - t0:.0f} s: {len(h.a):,} path segments, {len(h.places):,} places, {len(h.coast):,} coastline ways", flush=True)
    x, y = to_nztm(h.lon, h.lat)
    uid, nx, ny, lo, hi, w = graph(h.ids, x, y, h.a, h.b)
    del h.ids, h.lon, h.lat, h.a, h.b
    tree = cKDTree(np.column_stack([nx, ny]))
    print(f"network: {len(uid):,} nodes, {len(lo):,} edges ({time.time() - t0:.0f} s)", flush=True)

    from pyproj import Transformer
    tr = Transformer.from_crs(4326, 2193, always_xy=True)
    places = {m: [] for m in MEASURES}   # measure -> [(osm id, name, kind, geometry in NZTM)]
    for kind, oid, name, how, g in h.places:
        if how == "point": geom = tr.transform(*g)
        else: geom = shapely.transform(shapely.from_wkb(bytes.fromhex(g)), lambda c: np.column_stack(tr.transform(c[:, 0], c[:, 1])))
        places[kind].append((oid, public_name(kind, name), how, geom))
    places["coast"] = [(None, None, "line", shapely.LineString(np.column_stack(tr.transform(*np.asarray(c).T)))) for c in h.coast]
    places = {m: _dedupe(v) for m, v in places.items()}

    idx = pd.read_parquet(index_path, columns=["parcel_id", "rep_x", "rep_y"])
    px, py = idx["rep_x"].to_numpy("f8"), idx["rep_y"].to_numpy("f8")
    pd_, pk = tree.query(np.column_stack([px, py]), distance_upper_bound=PARCEL_JOIN_M)
    joined = np.isfinite(pd_); pk = np.where(joined, pk, 0)
    res = pd.DataFrame({"parcel_id": idx["parcel_id"].to_numpy()})
    info = dict(source="OpenStreetMap, Geofabrik New Zealand extract", extract=stamp, licence="ODbL 1.0",
                attribution="(c) OpenStreetMap contributors", network_nodes=int(len(uid)), network_edges=int(len(lo)),
                parcels=int(len(idx)), parcels_joined=int(joined.sum()), limit_m=LIMIT_M, parcel_join_m=PARCEL_JOIN_M,
                point_join_m=POINT_JOIN_M, area_edge_m=AREA_EDGE_M, design="docs/proposals/2026-12-04-walking-distances.md", measures={})
    place_rows = []
    for m in MEASURES:
        pl = places[m]; js = joins([(how, g) for _, _, how, g in pl], nx, ny, tree)
        d, src = nearest(len(uid), lo, hi, w, js)
        dist = np.where(joined, pd_ + d[pk], np.inf); s = np.where(joined & np.isfinite(dist) & (dist <= LIMIT_M), src[pk], -1)
        dist = np.where(s >= 0, np.round(dist / 10) * 10, np.nan)
        ids = np.array([p[0] for p in pl] + [None], object); names = np.array([p[1] for p in pl] + [None], object)
        res[f"walk_{m}_m"] = dist.astype("f4")
        if m != "coast": res[f"walk_{m}_osm"] = ids[s]; res[f"walk_{m}_name"] = names[s]
        # check: no walk is shorter than the straight line from the parcel's point to the place (rounding: 5 m)
        if pl:
            geoms = [shapely.Point(g) if how == "point" else g for _, _, how, g in pl]
            ok = np.flatnonzero(s >= 0); sl = shapely.distance(np.asarray(geoms, object)[s[ok]], shapely.points(px[ok], py[ok]))
            short = sl - dist[ok]; isarea = np.array([how != "point" for _, _, how, _ in pl] + [False])[s[ok]]
            allowed = 5.0   # distances are rounded to 10 m
            info.setdefault("shorter_than_straight", {})[m] = dict(points=int((~isarea & (short > 5)).sum()), areas=int((isarea & (short > 5)).sum()),
                max_point=round(float(short[~isarea].max()), 1) if (~isarea).any() else None, max_area=round(float(short[isarea].max()), 1) if isarea.any() else None,
                over_allowed=int((short > allowed + 1e-6).sum()))
            print(m, "shorter than straight:", info["shorter_than_straight"][m], flush=True)
            ratio = dist[ok] / np.maximum(sl, 1.0)
            info.setdefault("walk_to_straight_median", {})[m] = round(float(np.median(ratio[sl > 200])), 3) if (sl > 200).any() else None
        if m != "coast":
            rp = [(m, oid, name, *(g if how == "point" else shapely.get_coordinates(shapely.point_on_surface(g))[0])) for oid, name, how, g in pl]
            place_rows.extend(rp)
        info["measures"][m] = dict(places=len(pl), unreached=sum(1 for j in js if not j), parcels_within_limit=int((s >= 0).sum()))
        print(f"{m}: {len(pl):,} places ({info['measures'][m]['unreached']:,} reach no path), {int((s >= 0).sum()):,} parcels within {LIMIT_M / 1000:.0f} km ({time.time() - t0:.0f} s)", flush=True)
    info["seconds"] = round(time.time() - t0)
    tmp = os.path.join(out, "parcel_walk.parquet.tmp"); res.to_parquet(tmp, index=False); os.replace(tmp, os.path.join(out, "parcel_walk.parquet"))
    over = {m: v["over_allowed"] for m, v in info.get("shorter_than_straight", {}).items() if v["over_allowed"]}
    assert not over, f"walks shorter than the straight line beyond the join allowance: {over}"
    tmp = os.path.join(out, "places.parquet.tmp")
    pd.DataFrame(place_rows, columns=["measure", "osm", "name", "x", "y"]).to_parquet(tmp, index=False); os.replace(tmp, os.path.join(out, "places.parquet"))
    json.dump(info, open(os.path.join(out, "walk.json"), "w"), indent=1)


def _dedupe(pl):
    """A place mapped as both a point and an area keeps one entry per OSM object (nodes and areas are different objects:
    both are kept; the nearest wins anyway)."""
    seen, out = set(), []
    for p in pl:
        if p[0] is not None and p[0] in seen: continue
        seen.add(p[0]); out.append(p)
    return out


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "build": build(*sys.argv[2:])
    else: print(__doc__); sys.exit(2)
