"""After-deploy check of the live map (owner 2026-12-03: end-to-end tests after every deploy).

    check_live.py SITE_DIR [SITE_URL]

SITE_DIR is the build just published (OUT/site). Checks, against what is live:
  1. the page names this build and points at its data;
  2. meta.json and search.json answer and match the build's own copies;
  3. sample parcels' detail rows (fixed ones plus a seeded random few) are byte-identical to the build's, and their
     area values (NZDep decile, SA2, town) equal the area ladder's parquet (LQ_AREAS), the pilot area included;
     (regression: 2026-12-03 Porirua parcels lost their SA2 and town); walking distances equal
     pipeline/walking.py's parquet (LQ_WALK); tsunami zones and liquefaction classes, shares and notes equal
     pipeline/tsunami.py's and pipeline/liquefaction.py's parquet files (LQ_TSUNAMI, LQ_LIQUEFACTION; T-134), and
     conservation land's class, distances, share and the map's short note (cons_note_map, what the panel shows)
     pipeline/conservation.py's (LQ_CONSERVATION; T-139), a parcel missing from the file being empty; and the page's
     conservation group note (meta.json group_notes) is the one the build.json beside that file gives; DOC tracks'
     class, distance and short note pipeline/tracks.py's (LQ_TRACKS; T-139), and its group note likewise; the SA2 jobs and
     new dwellings file (meta.json area_stats, T-139) answers as the build's copy, and the sample parcels' SA2 lines
     are those pipeline/area_stats.py's files give (LQ_AREA_STATS).
Prints each failure and exits 1 on any; publish_full.sh then puts the previous page back.
Fetches use curl (the data worker refuses Python's default client), retrying any error: about 4% of TLS handshakes
to Cloudflare drop on this network (curl exit 35), which made the first live check fail a good build (3 Dec)."""
import json, os, random, subprocess, sys

FIXED = [3794867, 7206997, 3705645]   # Porirua pilot (Pukerua Bay), Ashburton rural, Marlborough run
N_RANDOM = 5
# T-134: the hazard join files (site/publish_full.sh exports both), their columns as the map's detail rows hold them
HAZARD_FILES = [("LQ_TSUNAMI", "tsunami", ["tsunami_zone", "tsunami_zone_pct", "tsunami_zone_note"]),
                ("LQ_LIQUEFACTION", "liquefaction", ["liq_class", "liq_pct", "liq_note"]),
                # T-139: conservation land (every parcel in the country; publish_full.sh exports LQ_CONSERVATION); the map
                # shows the short note, cons_note_map (the full cons_note is the query services')
                ("LQ_CONSERVATION", "conservation land", ["cons_type", "cons_dist_m", "cons_pct", "cons_strip_m", "cons_note_map"]),
                # T-139: DOC tracks (every parcel; publish_full.sh exports LQ_TRACKS); the map's short note
                ("LQ_TRACKS", "DOC tracks", ["track_type", "track_dist_m", "track_note_map"])]
# T-139: the groups whose fixed words are on the page once (meta.json group_notes), from the build.json beside each file:
# (environment variable, group, the map column that shows the group, pipeline module, build.json key, label)
GROUP_NOTES = [("LQ_CONSERVATION", "Conservation land (DOC)", "cons_note_map", "conservation", "lands", "conservation"),
               ("LQ_TRACKS", "DOC tracks", "track_note_map", "tracks", "tracks", "DOC tracks")]


def hazard_refs(cols, sample):
    """[(what, columns, {parcel id: values})] for each hazard file named and present whose columns the map shows; a
    sample parcel missing from a file is expected empty (the map's join leaves it so)."""
    out = []
    for env, what, hcols in HAZARD_FILES:
        f, use = os.environ.get(env), [c for c in hcols if c in cols]
        if not (f and os.path.exists(f) and use): continue
        import duckdb
        ids = ",".join(str(p) for p in sample)
        ref = {p: [None] * len(use) for p in sample}
        for pid, *vals in duckdb.sql(f"SELECT parcel_id, {', '.join(use)} FROM '{f}' WHERE parcel_id IN ({ids})").fetchall():
            ref[pid] = vals
        out.append((what, use, ref))
    return out


def same_hazard(c, g, w):
    """A live value against the file's: shares within the map's rounding (0.1), classes and notes exactly."""
    if c.endswith("_pct"): return (g is None) == (w is None) and (g is None or abs(g - w) <= 0.051)
    if c.endswith("_m"): return (g is None) == (w is None) and (g is None or abs(g - w) <= 0.5)   # metres (T-139), as walking's
    return g == w


def get(url):
    r = subprocess.run(["curl", "-sf", "--max-time", "60", "--retry", "5", "--retry-all-errors", "--retry-delay", "2", url], capture_output=True)
    if r.returncode: raise RuntimeError(f"{url}: curl exit {r.returncode}")
    return r.stdout


def main(site, site_url="https://landquery.sidnetski.com"):
    fails = []
    build = open(os.path.join(site, "BUILD.txt")).read().strip()
    page = get(f"{site_url}/?nocache={random.randrange(10**9)}").decode()
    if build not in page: fails.append(f"live page does not name build {build}")
    data = f"{(os.environ.get('LQ_DATA_URL') or 'https://landquery-data.seal-relay.workers.dev').rstrip('/')}/builds/{build}/"
    if data not in page: fails.append(f"live page does not point at {data}")
    v = f"?v={build}"
    meta = json.load(open(os.path.join(site, "data", "meta.json")))
    # search: one file, or split by key (whole-country build): the first, last and a seeded random key
    keys = meta.get("search_keys") or []
    names = ["meta.json"] + ([meta["area_stats"]] if meta.get("area_stats") else []) + ([f"search/{k}.json" for k in dict.fromkeys([keys[0], keys[-1], random.Random(build).choice(keys)])] if keys else ["search.json"])
    for name in names:
        try:
            live = get(data + name + v); json.loads(live)
            if live != open(os.path.join(site, "data", name), "rb").read(): fails.append(f"{name}: live copy differs from the build's")
        except Exception as e: fails.append(f"{name}: {e}")
    cols = meta["detail_fields"]
    for env, group, col, module, key, label in GROUP_NOTES:   # T-139: each group's words, once on the page, from build.json
        f = os.environ.get(env)
        if not (f and os.path.exists(f) and col in cols): continue
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
        import importlib
        b = os.path.join(os.path.dirname(os.path.abspath(f)), "build.json")
        rec = json.load(open(b)).get(key) if os.path.exists(b) else None
        want = importlib.import_module(module).page_note(rec) if rec else None
        got = (meta.get("group_notes") or {}).get(group)
        if got != want: fails.append(f"{label} group note on the page {got!r}, build.json gives {want!r}")

    # where each parcel's detail row lives in this build
    ddir = os.path.join(site, "data", "detail"); where = {}
    for f in os.listdir(ddir):
        for pid in json.load(open(os.path.join(ddir, f))): where[int(pid)] = f
    rnd = random.Random(build); sample = [p for p in FIXED if p in where] + rnd.sample(sorted(where), N_RANDOM)
    missing = [p for p in FIXED if p not in where]
    if missing: fails.append(f"fixed sample parcels not in the build: {missing}")

    areas = os.environ.get("LQ_AREAS")
    ref = {}
    if areas and os.path.exists(areas):
        import duckdb
        ids = ",".join(str(p) for p in sample)
        for pid, *vals in duckdb.sql(f"SELECT parcel_id, nzdep_decile, sa2_name, urban_rural_name FROM '{areas}' WHERE parcel_id IN ({ids})").fetchall():
            ref[pid] = vals
    acols = [c for c in ("nzdep_decile", "sa2_name", "urban_rural_name") if c in cols]
    walk = os.environ.get("LQ_WALK"); wref = {}   # T-135: walking distances (metres) equal pipeline/walking.py's parquet
    wcols = [c for c in cols if c.startswith("walk_") and c.endswith("_m")]
    if walk and os.path.exists(walk) and wcols:
        import duckdb
        ids = ",".join(str(p) for p in sample)
        for pid, *vals in duckdb.sql(f"SELECT parcel_id, {', '.join(wcols)} FROM '{walk}' WHERE parcel_id IN ({ids})").fetchall():
            wref[pid] = vals
    hrefs = hazard_refs(cols, sample)
    sline = sfile = None   # T-139: LQ_AREA_STATS (the ladder's out folder) beside meta.area_stats
    st_dir = os.environ.get("LQ_AREA_STATS")
    if st_dir and meta.get("area_stats") and os.path.exists(os.path.join(st_dir, "area_stats.json")):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "pipeline"))
        import area_stats
        try:
            sdf, _ = area_stats.load(st_dir)
            sline = {r["name"]: [area_stats.jobs_text(r), area_stats.dwellings_text(r)] for r in sdf[sdf.level == "sa2"].to_dict("records")}
            sfile = json.load(open(os.path.join(site, "data", meta["area_stats"])))["sa2"]
        except Exception as e: fails.append(f"area stats: {e}")
    fetched = {}
    for pid in sample:
        f = where[pid]
        if f not in fetched:
            try: fetched[f] = get(data + "detail/" + f + v)
            except Exception as e: fails.append(f"detail/{f}: {e}"); continue
            if fetched[f] != open(os.path.join(ddir, f), "rb").read(): fails.append(f"detail/{f}: live copy differs from the build's")
        row = json.loads(fetched[f]).get(str(pid))
        if row is None: fails.append(f"parcel {pid}: not in live detail/{f}"); continue
        if pid in ref and len(acols) == 3:
            got = [row[cols.index(c)] for c in acols]
            if got != ref[pid]: fails.append(f"parcel {pid}: area values {got}, source says {ref[pid]}")
        if sline is not None and "sa2_name" in cols:   # T-139: the panel's SA2 lines are area_stats.parquet's
            n = row[cols.index("sa2_name")]
            if n is not None and (sfile.get(n) or [None, None]) != sline.get(n, [None, None]):
                fails.append(f"parcel {pid}: SA2 {n!r} lines {sfile.get(n)}, area_stats.parquet gives {sline.get(n)}")
        if pid in wref:
            got = [row[cols.index(c)] for c in wcols]
            if any((g is None) != (w is None) or (g is not None and abs(g - w) > 0.5) for g, w in zip(got, wref[pid])):
                fails.append(f"parcel {pid}: walking distances {got}, source says {wref[pid]}")
        for what, use, href in hrefs:
            got = [row[cols.index(c)] for c in use]
            if not all(same_hazard(c, g, w) for c, g, w in zip(use, got, href[pid])):
                fails.append(f"parcel {pid}: {what} values {got}, source says {href[pid]}")
    for m in fails: print("FAIL", m)
    print(f"live check of build {build}: {len(sample)} parcels, {len(fetched)} detail files, "
          f"{'all ok' if not fails else str(len(fails)) + ' failure(s)'}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
