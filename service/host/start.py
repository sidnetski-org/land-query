"""Fetch the newest published national index, prepare it for the service, and serve it over HTTP (T-26).

LANDQ_REPO (default aashtonnz/land-query) names the repository whose national-* releases are read; LANDQ_RESULTS is
where the prepared results go. A release is downloaded only if it is not there already, so a restart is quick.
LANDQ_AREAS_DIR (optional, T-132): a folder holding pipeline/areas.py's parcel_areas.parquet and areas.json for that
index. When both are there they are joined (each parcel's answer then has `area`); with neither, the service starts
without them and says so; one alone, or files of another index build, stop the start (prepare_national.area_files).
"""
import hashlib, json, os, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
REPO = os.environ.get("LANDQ_REPO", "aashtonnz/land-query")
OUT = os.environ.get("LANDQ_RESULTS", "/data/results")


def newest_release():
    """The newest release whose tag starts national-, with its assets {name: download url}."""
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases?per_page=100", headers={"Accept": "application/vnd.github+json"})
    for r in json.load(urllib.request.urlopen(req, timeout=60)):
        if r["tag_name"].startswith("national-") and not r.get("draft"):
            return r["tag_name"], {a["name"]: a["browser_download_url"] for a in r["assets"]}
    raise SystemExit(f"no national-* release in {REPO}")


def prepared_as(tag, areas):
    """What TAG.txt holds for results prepared from release `tag` with these area files (None: without), so new area
    files beside the same release prepare again."""
    if not areas: return tag
    return f"{tag} areas {hashlib.sha256(open(os.path.join(areas, 'areas.json'), 'rb').read()).hexdigest()[:16]}"


def prepare_release(tag, assets, areas_dir=None):
    """Download the release (unless that is already there) and prepare it, with the area files when present."""
    from prepare_national import area_files, prepare
    areas = area_files(areas_dir, if_present=True)
    want, tf = prepared_as(tag, areas), os.path.join(OUT, "TAG.txt")
    if os.path.exists(tf) and open(tf).read().strip() == want:
        print("prepared already:", want); return
    raw = os.path.join(os.path.dirname(OUT), "release"); os.makedirs(raw, exist_ok=True)
    have = os.path.join(raw, "TAG.txt")
    if not (os.path.exists(have) and open(have).read().strip() == tag):
        for name in ("index.parquet", "provenance.json", "run.json"):
            print("fetching", tag, name, flush=True)
            urllib.request.urlretrieve(assets[name], os.path.join(raw, name))
        open(have, "w").write(tag)
    prepare(raw, OUT, areas)
    open(tf, "w").write(want)


def main():
    tag, assets = newest_release()
    prepare_release(tag, assets, os.environ.get("LANDQ_AREAS_DIR"))
    import runpy
    sys.argv = [os.path.join(os.path.dirname(HERE), "server.py")]
    runpy.run_path(sys.argv[0], run_name="__main__")


if __name__ == "__main__":
    main()
