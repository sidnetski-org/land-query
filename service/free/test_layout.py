"""The free service's files are packs (build_cells.write_pack) so a deploy stays far under the free plan's 20,000 asset
files (17,377 one file a cell on 5 Dec). Checks, on a small national stand-in (service/perf/free_standin.py's made-up
geography, test_service's prepared row): the Worker gives byte-identical answers from the packed files and from the
files of the last commit before packs (its build_cells.py and index.js, from git), for test_free's query shapes; the
build is deterministic; the file count is under MAX_FILES (and the build stops over it); the national count fits.
Run: python3 service/free/test_layout.py (or pytest; needs node, the pipeline's packages and the git history)."""
import contextlib, hashlib, io, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, "service", "perf"))
import build_cells, worker_node

BEFORE_PACKS = "04d4ad8b"   # the last commit with one file a cell, square, block and area_stats part
N = 30_000


def standin():
    """A prepared results folder of N parcels over a few made-up districts (towns, farms, roads), with appellations
    that repeat: 'Crown Land' on 600 parcels across the country, and pairs."""
    import numpy as np, pandas as pd
    import test_service as T, free_standin
    with contextlib.redirect_stdout(io.StringIO()): _, _, _, out = T.hazard_fixture()
    p = os.path.join(out, "units.parquet")
    base = pd.read_parquet(p).iloc[[0]]
    rng = np.random.default_rng(4)
    dist = rng.choice(6, N, p=[0.4, 0.2, 0.15, 0.1, 0.1, 0.05])
    x0, y0, x1, y1, rx, ry = free_standin.geography(dist, seed=5)
    df = base.loc[base.index.repeat(N)].reset_index(drop=True)
    df["unit_id"] = np.arange(5000, 5000 + N)
    app = np.array([f"Lot {k // 2} DP 7" for k in range(N)], dtype=object)
    app[rng.choice(N, 600, replace=False)] = "Crown Land"
    df["appellation"] = app
    df["bbox_xmin"], df["bbox_ymin"], df["bbox_xmax"], df["bbox_ymax"], df["rep_x"], df["rep_y"] = x0, y0, x1, y1, rx, ry
    df["area_m2"] = (rng.integers(100, 5000, N)).astype(float)
    df.to_parquet(p)
    return out


def build(results, script=os.path.join(HERE, "build_cells.py")):
    out = tempfile.mkdtemp()
    r = subprocess.run([sys.executable, script, results, out], capture_output=True, text=True)
    assert not r.returncode, r.stderr[-2000:]
    return out, r.stdout


def digest(d):
    h = hashlib.sha256()
    for dp, _, fs in sorted(os.walk(d)):
        for f in sorted(fs):
            p = os.path.join(dp, f); h.update(os.path.relpath(p, d).encode() + b"\0" + open(p, "rb").read() + b"\0")
    return h.hexdigest()


def count(d):
    return sum(len(fs) for _, _, fs in os.walk(d))


def old_tree():
    """The project at BEFORE_PACKS (about 5 MB) in a temporary folder, or None without that commit."""
    if subprocess.run(["git", "-C", ROOT, "cat-file", "-e", BEFORE_PACKS + "^{commit}"], capture_output=True).returncode: return None
    t = tempfile.mkdtemp()
    a = subprocess.run(["git", "-C", ROOT, "archive", BEFORE_PACKS], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", t], input=a, check=True)
    return t


def test_packed_files_give_the_same_answers_as_one_file_each_and_build_the_same_bytes():
    if not worker_node.node(): print("SKIPPED without node"); return
    try: res = standin()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    old = old_tree()
    if old is None: print("SKIPPED without commit", BEFORE_PACKS); return
    import free_layout
    a = b = b2 = None
    try:
        a, la = build(res, os.path.join(old, "service", "free", "build_cells.py"))
        b, lb = build(res); b2, _ = build(res)
        assert digest(b) == digest(b2)                                           # deterministic
        ca = len(os.listdir(os.path.join(a, "cells")))
        assert count(b) <= build_cells.MAX_FILES and len(os.listdir(os.path.join(b, "cells"))) == -(-ca // build_cells.CELL_PACK)
        assert count(b) < count(a) - ca / 2, (count(a), count(b))
        # the density gate reads the same index entries: the same shares refused
        assert [l for l in la.splitlines() if l.startswith("boxes over")] == [l for l in lb.splitlines() if l.startswith("boxes over")]
        x, y, ids, apps = free_layout.picks(res, 300)
        q = free_layout.queries(x, y, ids[:150], apps[:40] + ["Crown Land", "Lot 3 DP 7", "No Such Lot"])
        q += [("crown columns", None, "parcel", {"appellation": "Crown Land", "columns": ["area_m2"]}),
              ("parcel by text id", None, "parcel", {"unit_id": str(ids[0])})]
        ra = worker_node.answers(os.path.join(old, "service", "free", "worker", "src", "index.js"), a, [[t, g] for _, _, t, g in q])
        rb = worker_node.answers(os.path.join(HERE, "worker", "src", "index.js"), b, [[t, g] for _, _, t, g in q])
        diff = [lab for (lab, *_), x_, y_ in zip(q, ra, rb) if x_["out"] != y_["out"]]
        assert not diff, diff[:5]
        assert not any(r["out"].startswith('{"internal"') for r in ra + rb)
        # both kinds of answer were compared: rows, the free service's refusal, a cut-short appellation
        outs = [r["out"] for r in rb]
        assert sum('"rows":[{' in o for o in outs) > 100 and any("too many parcels for the free service" in o for o in outs)
        assert any("could be read in one request" in o for o in outs)
        # never more files read than before, for any query
        assert all(y_["files"] <= x_["files"] for x_, y_ in zip(ra, rb))
    finally:
        for d in (a, b, b2, old, res):
            if d: shutil.rmtree(d, ignore_errors=True)


def test_the_build_stops_over_its_file_ceiling():
    try: res = standin()
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    out, keep = tempfile.mkdtemp(), build_cells.MAX_FILES
    try:
        build_cells.MAX_FILES = 10
        with contextlib.redirect_stdout(io.StringIO()): build_cells.main(res, out)
        assert False, "a build over MAX_FILES must stop"
    except SystemExit as e: assert "over the build's limits (10 files" in str(e), str(e)
    finally:
        build_cells.MAX_FILES = keep
        shutil.rmtree(out, ignore_errors=True); shutil.rmtree(res, ignore_errors=True)


def test_a_national_build_fits_the_ceiling_with_room():
    """3 million parcels (2.47M on 5 Dec) at most: cell packs, the id and name files, every idx pack the root square can
    hold, the area_stats files, the prov packs and meta.json stay under MAX_FILES, and MAX_FILES under the plan's 20,000."""
    cells = -(-3_000_000 // build_cells.CELL_N)
    side = -(-build_cells.ROOT_SIDE // (build_cells.GRID_M * build_cells.IDX_BLOCK)) + 1   # not aligned to the root
    n = -(-cells // build_cells.CELL_PACK) + build_cells.ID_FILES + build_cells.NAME_FILES + side * side + \
        build_cells.AREA_STATS_FILES + build_cells.PROV_FILES + 1
    assert n <= build_cells.MAX_FILES <= 8_000, n


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"): f(); print("ok", k)
