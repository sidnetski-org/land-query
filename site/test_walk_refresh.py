"""Tests for the monthly walking refresh (site/walk_refresh.sh, pipeline/walk_check.py, T-135) with stand-ins: no
network, no real build, no release. curl and gh-sid are replaced by scripts on PATH, pipeline/walking.py by one that
writes a given walk.json. Run: python3 site/test_walk_refresh.py"""
import copy, fcntl, hashlib, importlib.util, json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
spec = importlib.util.spec_from_file_location("walk_check", os.path.join(ROOT, "pipeline", "walk_check.py"))
C = importlib.util.module_from_spec(spec); spec.loader.exec_module(C)

MEASURES = ["school", "bus_stop", "supermarket", "gp", "park", "coast"]
OLD = dict(extract="2026-12-01T20:58:02Z", licence="ODbL 1.0", parcels=1000, parcels_joined=950,
           measures={m: dict(places=100, unreached=1, parcels_within_limit=800) for m in MEASURES},
           shorter_than_straight={m: dict(points=0, areas=0, over_allowed=0) for m in MEASURES})


def new_json(**change):
    j = copy.deepcopy(OLD); j["extract"] = "2027-01-01T20:41:10Z"
    for k, v in change.items():
        m, field = k.split("__"); j["measures"][m][field] = v
    return j


class Rig:
    """A stand-in laptop: HOME with the publish lock's folder, LQ with a python and pipeline/walking.py stand-in (the real
    walk_check.py), the walking folder with last month's build and extract, a national index, and Geofabrik's two
    files served by a stand-in curl from SRC."""
    def __init__(self, served=b"new extract", md5=None, built=None, build_fails=False):
        t = self.t = tempfile.mkdtemp()
        self.home, self.lq, self.src, self.bin = (os.path.join(t, n) for n in ("home", "lq", "src", "bin"))
        self.w = os.path.join(t, "walk"); self.out = os.path.join(self.w, "out"); self.osm = os.path.join(self.w, "osm")
        self.nat = os.path.join(t, "nat"); self.pbf = os.path.join(self.osm, "new-zealand-latest.osm.pbf")
        for d in (self.home, self.src, self.bin, self.out, self.osm, self.nat, os.path.join(self.lq, ".venv/bin"), os.path.join(self.lq, "pipeline")):
            os.makedirs(d, exist_ok=True)
        os.makedirs(os.path.join(self.home, ".local/state/claude"))
        self.script(os.path.join(self.lq, ".venv/bin/python"), f'exec {sys.executable} "$@"')
        shutil.copy(os.path.join(ROOT, "pipeline", "walk_check.py"), os.path.join(self.lq, "pipeline"))
        json.dump(built or new_json(), open(os.path.join(t, "built.json"), "w"))
        self.script(os.path.join(self.lq, "pipeline/walking.py"),   # run as "python walking.py build PBF INDEX OUT"
                    "import os, shutil, sys\n"
                    f"open({os.path.join(self.home, 'ran')!r}, 'a').write('build ' + open(sys.argv[2]).read() + '\\n')\n"
                    + ("sys.exit('MemoryError: stand-in')\n" if build_fails else "")
                    + "os.makedirs(sys.argv[4], exist_ok=True)\n"
                    "for f in ('parcel_walk.parquet', 'places.parquet'): open(os.path.join(sys.argv[4], f), 'w').write('new')\n"
                    f"shutil.copy({os.path.join(t, 'built.json')!r}, os.path.join(sys.argv[4], 'walk.json'))\n", shebang="")
        for f in ("parcel_walk.parquet", "places.parquet"): open(os.path.join(self.out, f), "w").write("old")
        json.dump(OLD, open(os.path.join(self.out, "walk.json"), "w"))
        open(self.pbf, "wb").write(b"old extract")
        open(self.pbf + ".md5", "w").write(hashlib.md5(b"old extract").hexdigest() + "  new-zealand-latest.osm.pbf\n")
        open(os.path.join(self.nat, "index.parquet"), "w").write("index")
        open(os.path.join(self.src, "new-zealand-latest.osm.pbf"), "wb").write(served)
        open(os.path.join(self.src, "new-zealand-latest.osm.pbf.md5"), "w").write((md5 or hashlib.md5(served).hexdigest()) + "  new-zealand-latest.osm.pbf\n")
        # curl: logs its arguments, copies SRC/<last part of the URL> to -o's file; 22 (as --fail) when it is missing
        self.script(os.path.join(self.bin, "curl"),
                    f'echo "$*" >> {self.home}/curl.log; o=; u=\n'
                    'while [ $# -gt 0 ]; do case "$1" in -o) o=$2; shift;; http*) u=$1;; esac; shift; done\n'
                    f'[ -f "{self.src}/$(basename "$u")" ] || exit 22; cp "{self.src}/$(basename "$u")" "$o"')
        self.script(os.path.join(self.bin, "gh-sid"), f'echo "gh-sid $*" >> {self.home}/ran; exit 1')

    @staticmethod
    def script(path, body, shebang="#!/bin/sh\n"):
        open(path, "w").write(shebang + body + "\n"); os.chmod(path, 0o755)

    def run(self, *args):
        env = dict(os.environ, HOME=self.home, LQ=self.lq, LQ_NATIONAL=self.nat, LQ_WALK=os.path.join(self.out, "parcel_walk.parquet"),
                   LQ_WALK_LOCK_WAIT="1", LQ_NEXT=os.path.join(self.home, "NEXT.md"), PATH=self.bin + os.pathsep + os.environ["PATH"])
        r = subprocess.run(["bash", os.path.join(HERE, "walk_refresh.sh"), *args], env=env, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout + r.stderr

    def read(self, *p): return open(os.path.join(self.w, *p), "rb").read()
    def extract(self): return json.load(open(os.path.join(self.out, "walk.json")))["extract"]
    def ran(self):
        f = os.path.join(self.home, "ran"); return open(f).read().splitlines() if os.path.exists(f) else []
    def curls(self):
        f = os.path.join(self.home, "curl.log"); return open(f).read().splitlines() if os.path.exists(f) else []
    def leftovers(self): return sorted(n for n in os.listdir(self.w) if n.startswith("incoming") or n.endswith(".new"))

    def unchanged(self):
        """Last month's build and extract are in place, untouched."""
        assert self.extract() == OLD["extract"] and self.read("out", "parcel_walk.parquet") == b"old"
        assert self.read("osm", "new-zealand-latest.osm.pbf") == b"old extract"
        assert self.read("osm", "new-zealand-latest.osm.pbf.md5").decode().startswith(hashlib.md5(b"old extract").hexdigest())
        assert not os.path.exists(os.path.join(self.w, "out.prev")) and self.leftovers() == [], self.leftovers()


def have_tools(): return all(shutil.which(t) for t in ("bash", "flock", "md5sum"))


def test_check_accepts_a_like_build_and_refuses_shrinks():
    ok, notes = C.compare(OLD, new_json(school__parcels_within_limit=761, gp__places=90))   # -4.9 %, -10 %
    assert ok == [] and any("school: parcels within the limit: 800 -> 761" in n for n in notes), (ok, notes)
    p, _ = C.compare(OLD, new_json(school__parcels_within_limit=759))
    assert len(p) == 1 and "school: parcels within the limit fell from 800 to 759" in p[0], p
    p, _ = C.compare(OLD, new_json(park__places=89))
    assert len(p) == 1 and "park: places fell from 100 to 89" in p[0], p
    j = new_json(); j["parcels_joined"] = 900
    assert "parcels joined to the network fell" in C.compare(OLD, j)[0][0]
    assert C.compare(OLD, new_json(bus_stop__parcels_within_limit=5000))[0] == []   # growth is fine


def test_check_refuses_walks_shorter_than_straight_and_missing_parts():
    j = new_json(); j["shorter_than_straight"]["coast"]["over_allowed"] = 3
    assert C.compare(OLD, j)[0] == ["coast: 3 walks shorter than the straight line beyond the rounding allowance"]
    j = new_json(); del j["shorter_than_straight"]["gp"]
    assert C.compare(OLD, j)[0] == ["gp: the new build has no shorter-than-straight check"]
    j = new_json(); del j["measures"]["park"]
    assert C.compare(OLD, j)[0] == ["park: missing from the new build"]
    j = new_json(); j["licence"] = "CC BY 4.0"; j["extract"] = None
    assert len(C.compare(OLD, j)[0]) == 2
    assert C.compare(None, new_json()) == ([], [])   # a first build: only the checks that need no old file


def test_check_measures_match_walking_py():
    src = open(os.path.join(ROOT, "pipeline", "walking.py")).read()
    assert f"MEASURES = {C.MEASURES!r}".replace("'", '"') in src


def test_md5_mismatch_keeps_last_month():
    if not have_tools(): print("SKIPPED without bash, flock, md5sum"); return
    r = Rig(md5="0" * 32)
    code, out = r.run()
    assert code == 1 and "md5" in out and "is not the published one" in out and "stay as they were (extract 2026-12-01T20:58:02Z)" in out, out
    r.unchanged(); assert r.ran() == []
    assert "md5" in open(os.path.join(r.home, "NEXT.md")).read()   # noted for Sid under the timer (no terminal)


def test_unchanged_md5_downloads_only_the_md5_and_does_not_rebuild():
    if not have_tools(): print("SKIPPED without bash, flock, md5sum"); return
    r = Rig(served=b"old extract")
    code, out = r.run()
    assert code == 0 and "unchanged" in out and "no rebuild" in out, out
    assert [c.split()[-1] for c in r.curls()] == ["https://download.geofabrik.de/australia-oceania/new-zealand-latest.osm.pbf.md5"], r.curls()
    r.unchanged(); assert r.ran() == []
    code, out = r.run("--force")   # --force builds anyway
    assert code == 0 and r.ran() == ["build old extract"] and r.extract() == "2027-01-01T20:41:10Z", out


def test_a_shrunken_build_is_refused_and_last_month_kept():
    if not have_tools(): print("SKIPPED without bash, flock, md5sum"); return
    r = Rig(built=new_json(supermarket__parcels_within_limit=700))
    code, out = r.run()
    assert code == 1 and "refused" in out and "supermarket: parcels within the limit fell from 800 to 700" in out, out
    assert r.ran() == ["build new extract"]; r.unchanged()


def test_a_failed_build_keeps_last_month():
    if not have_tools(): print("SKIPPED without bash, flock, md5sum"); return
    r = Rig(build_fails=True)
    code, out = r.run()
    assert code == 1 and "the build failed" in out and "MemoryError" in out, out
    r.unchanged()


def test_a_good_build_is_swapped_in_with_the_previous_kept():
    if not have_tools(): print("SKIPPED without bash, flock, md5sum"); return
    r = Rig()
    code, out = r.run()
    assert code == 0 and "walking distances refreshed: extract 2027-01-01T20:41:10Z (was 2026-12-01T20:58:02Z)" in out, out
    assert r.extract() == "2027-01-01T20:41:10Z" and r.read("out", "parcel_walk.parquet") == b"new"
    assert json.load(open(os.path.join(r.w, "out.prev", "walk.json")))["extract"] == OLD["extract"]
    assert r.read("osm", "new-zealand-latest.osm.pbf") == b"new extract" and r.read("osm", "new-zealand-latest.osm.pbf.prev") == b"old extract"
    assert r.read("osm", "new-zealand-latest.osm.pbf.md5").decode().startswith(hashlib.md5(b"new extract").hexdigest())
    assert r.leftovers() == [] and r.ran() == ["build new extract"]
    curl = r.curls()[1]   # the extract's download: one plain request, --fail, retried, with a User-Agent
    assert all(f in curl for f in ("--fail", "--retry 5", "--user-agent walk-refresh/1")) and curl.endswith("new-zealand-latest.osm.pbf"), curl
    code, out = r.run()   # a second run: nothing new
    assert code == 0 and "unchanged" in out and r.ran() == ["build new extract"], out
    assert not os.path.exists(os.path.join(r.home, "NEXT.md"))


def test_a_held_publish_lock_stops_the_refresh_before_anything():
    if not have_tools(): print("SKIPPED without bash, flock, md5sum"); return
    r = Rig()
    with open(os.path.join(r.home, ".local/state/claude/landquery-publish.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)   # as publish_full.sh holds it
        code, out = r.run()
    assert code == 1 and "waiting for it" in out and "still held the publish lock after 1 s" in out, out
    assert r.curls() == [] and r.ran() == []; r.unchanged()


def test_release_dry_run_names_the_tag_and_files_and_releases_nothing():
    if not have_tools(): print("SKIPPED without bash, flock, md5sum"); return
    r = Rig()
    code, out = r.run("--release", "--dry-run")
    assert code == 0 and "gh-sid release create walking-2026-12-01 " in out and "(dry run: nothing released)" in out, out
    for f in ("parcel_walk.parquet", "places.parquet", "walk.json", "-R sidnetski-org/land-query", "Open\\ Database\\ Licence\\ 1.0"): assert f in out, (f, out)
    assert r.ran() == [] and r.curls() == []   # gh-sid never called


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("ok", n)
