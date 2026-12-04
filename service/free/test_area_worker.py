"""The free Worker's parcel answer carries the same `area` summary as service/landquery.py (T-132 step 2b), checked in
node against a few hand-made asset files (made-up codes and names), without wrangler or the national index.
Run: python3 service/free/test_area_worker.py   (needs node; test_free.py compares the whole answer on real data)."""
import json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import area_text
import build_cells  # write_cell: the cell files' text format
import landquery   # the lists of columns shown with a parcel only, as build_cells.py writes them into meta.json

COLS = ["unit_id", "appellation", "block_id", "geometry_source", "territorial_authority"] + area_text.AREA_COLS + \
       ["bbox_xmin", "bbox_ymin", "bbox_xmax", "bbox_ymax"]
ROWS = [[7, "Lot 1 DP 1", "0_0", None, "Testdale District", "0000001", "100100", "Testvale North", "Testtown", 9, 0, 0, 20, 30],
        [8, "Lot 2 DP 1", "0_0", None, "Testdale District", None, None, None, None, None, 500, 500, 540, 540],
        [9, "Lot 3 DP 1", "0_0", None, None, "0000002", "100200", "Elsewhere", None, None, 600, 600, 610, 610],
        [10, "Lot 4 DP 1", "0_0", None, None, "0000003", "100300", "Oddvale", None, 12, 700, 700, 710, 710]]   # no such decile


def assets(with_area=True):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "ids"))
    build_cells.write_pack(os.path.join(d, build_cells.cell_pack("h00000")), [("h00000", build_cells.cell_text(COLS, ROWS).encode())])
    json.dump({str(r[0]): "h00000" for r in ROWS}, open(os.path.join(d, "ids", "0.json"), "w"))
    build_cells.write_pack(os.path.join(d, build_cells.prov_pack("0_0")), [("0_0", json.dumps({"meshblocks": {"sha256": "mbsha"}, "nzdep": {"file": "nzdep.txt"}}).encode())])
    cm = {c: {"kind": "published", "meaning": c, "sources": ["parcels"] + (["meshblocks"] if c in area_text.AREA_COLS else []) + (["nzdep"] if c == "nzdep_decile" else []),
              "fit": "fit", "licence_cleared": True} for c in COLS}
    meta = {"run": "test", "all_columns": COLS, "columns": COLS, "withheld": [], "why": {}, "about": {"run": "test"},
            "column_meta": cm, "sources": {k: {"dataset": k, "licence": "✅ CC BY 4.0", "has_prov": True} for k in ("parcels", "meshblocks", "nzdep")},
            "id_files": 1, "name_files": 1, "grid_m": 20000, "cell_pack": build_cells.CELL_PACK, "idx_block": build_cells.IDX_BLOCK, "prov_files": build_cells.PROV_FILES, "max_read": 1500,
            "not_filterable": sorted(landquery.NOT_FILTERABLE), "parcel_only": sorted(landquery.PARCEL_ONLY), "note_only": landquery.NOTE_ONLY, "text_columns": [], "column_kinds": {}}
    if with_area: meta["area"] = area_text.meta()
    json.dump(meta, open(os.path.join(d, "meta.json"), "w"), ensure_ascii=False)
    return d


def worker_parcels(d, ids, columns=None):
    """Service.parcel for each id, run in node over the asset folder d (a copy of index.js that also exports Service)."""
    w = tempfile.mkdtemp()
    src = open(os.path.join(HERE, "worker", "src", "index.js"), encoding="utf-8").read()
    open(os.path.join(w, "index.mjs"), "w", encoding="utf-8").write(src + "\nexport { Service };\n")
    prog = f"""
import {{ Service }} from {json.dumps(os.path.join(w, "index.mjs"))};
import {{ readFileSync, existsSync }} from "node:fs";
const D = {json.dumps(d)};
const env = {{ ASSETS: {{ fetch: async req => {{ const p = D + new URL(req.url).pathname;
  return existsSync(p) ? new Response(readFileSync(p)) : new Response("", {{ status: 404 }}); }} }} }};
const meta = JSON.parse(readFileSync(D + "/meta.json", "utf8"));
const svc = new Service(env, meta);
const out = [];
for (const id of {json.dumps(ids)}) out.push(await svc.parcel(id, null, {json.dumps(columns)}));
process.stdout.write(JSON.stringify(out));
"""
    try:
        r = subprocess.run(["node", "--input-type=module", "-e", prog], capture_output=True, text=True)
        if r.returncode: raise RuntimeError(r.stderr)
        return json.loads(r.stdout)
    finally: shutil.rmtree(w, ignore_errors=True)


def node():
    if shutil.which("node"): return True
    print("SKIPPED without node"); return False


def test_the_worker_parcel_answer_carries_the_same_area_summary_as_landquery():
    if not node(): return
    d = assets()
    try:
        p7, p8, p9, p10 = worker_parcels(d, [7, 8, 9, 10])
        for p in (p7, p8, p9, p10):
            row = p["rows"][0]
            want = area_text.area_summary(row["values"])
            assert row.get("area") == want, (row.get("area"), want)
        a = p7["rows"][0]["area"]
        assert (a["sa2"], a["town"], a["district"], a["nzdep_decile"]) == ("Testvale North", "Testtown", "Testdale District", 9)
        assert "Decile 9 of 10 (1 least, 10 most deprived)" in a["nzdep_meaning"] and "This work is based on Stats NZ's data" in a["credit"] and a["licence"] == "CC BY 4.0"
        assert {"meshblocks", "nzdep"} <= set(p7["sources"]) and p7["sources"]["meshblocks"]["by_block"]["0_0"] == {"sha256": "mbsha"}
        assert "area" not in p8["rows"][0]                                 # not placed by the area ladder
        assert p9["rows"][0]["area"]["sources"] == ["meshblocks"] and p9["rows"][0]["area"]["nzdep_meaning"] is None
        # a decile outside 1 to 10 is no decile, in both (review finding 15: the Worker used to pass 12 on)
        assert p10["rows"][0]["area"]["nzdep_decile"] is None and p10["rows"][0]["area"]["sources"] == ["meshblocks"]
        # only some columns asked for: the summary from those (as landquery.py)
        (q,) = worker_parcels(d, [7], ["nzdep_decile"])
        assert q["rows"][0]["area"] == area_text.area_summary(q["rows"][0]["values"]) and q["rows"][0]["area"]["sa2"] is None
    finally: shutil.rmtree(d, ignore_errors=True)


def sa2_stats():
    """prepare_national.py's area_stats.json for pipeline/test_area_stats.py's stand-ins (100100 has jobs and new
    dwellings; 100300's business-unit total is suppressed, so new dwellings only; no 100200 here, to test a missing SA2)."""
    import pandas as pd
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "pipeline"))
    import test_area_stats as TS, area_stats as AS
    d = tempfile.mkdtemp()
    try:
        mb = os.path.join(d, "mb"); os.makedirs(mb); TS.mbs().to_parquet(os.path.join(mb, "meshblocks.parquet"))
        df, meta = AS.build(mb, TS.write(d, "geographic-units-t.csv", TS.business_rows()),
                            TS.write(d, "New dwellings consented by 2023 statistical area 2 (Monthly).csv", TS.dwelling_rows()), os.path.join(d, "out"))
    finally: shutil.rmtree(d, ignore_errors=True)
    t = AS.sa2_table(df, meta); del t["sa2"]["100200"]
    return t


def test_the_worker_gives_the_same_sa2_jobs_and_new_dwellings_as_landquery():
    """T-139: with build_cells.py's area_stats/<code % files>.json and meta.json's area_stats (credits), the Worker's
    `area` equals area_text.area_summary(values, stats): jobs, new dwellings, sources, each credit once; an SA2 not in
    the files has none; asked without sa2_2023, none."""
    if not node(): return
    stats = sa2_stats(); d = assets()
    meta = json.load(open(os.path.join(d, "meta.json")))
    meta["area_stats"] = dict(credits=stats["credits"], files=build_cells.AREA_STATS_FILES)
    json.dump(meta, open(os.path.join(d, "meta.json"), "w"), ensure_ascii=False)
    os.makedirs(os.path.join(d, "area_stats"))
    parts = {}
    for code, rec in stats["sa2"].items(): parts.setdefault(int(code) % build_cells.AREA_STATS_FILES, {})[code] = rec
    for k, part in parts.items(): json.dump(part, open(os.path.join(d, "area_stats", f"{k}.json"), "w"), ensure_ascii=False)
    try:
        p7, p9, p10 = worker_parcels(d, [7, 9, 10])
        for p in (p7, p9, p10):
            row = p["rows"][0]
            assert row["area"] == area_text.area_summary(row["values"], stats), (row["area"], area_text.area_summary(row["values"], stats))
        a7, a9, a10 = (p["rows"][0]["area"] for p in (p7, p9, p10))
        assert a7["jobs"]["employees"] == 120 and a7["new_dwellings"]["total"] == 36 and set(a7["stats_credits"]) == {"business", "dwellings"}
        assert a9["jobs"] is None and a9["new_dwellings"] is None and a9["stats_credits"] == {}     # 100200: not in the files
        assert a10["jobs"] is None and a10["new_dwellings"]["total"] == 12 and a10["sources"] == ["meshblocks", "dwellings"]
        (q,) = worker_parcels(d, [7], ["sa2_name"])
        assert q["rows"][0]["area"] == area_text.area_summary(q["rows"][0]["values"], stats) and q["rows"][0]["area"]["jobs"] is None
    finally: shutil.rmtree(d, ignore_errors=True)


def test_a_worker_on_files_built_before_the_area_summary_answers_without_it():
    """meta.json from an older build_cells.py has no `area`: no summary, and no error."""
    if not node(): return
    d = assets(with_area=False)
    try: assert "area" not in worker_parcels(d, [7])[0]["rows"][0]
    finally: shutil.rmtree(d, ignore_errors=True)


def test_the_worker_has_no_wording_of_its_own():
    """The meanings and the credit come from meta.json (area_text.meta(), written by build_cells.py), so the Worker
    cannot drift from landquery.py."""
    src = open(os.path.join(HERE, "worker", "src", "index.js"), encoding="utf-8").read()
    for words in ("deprived areas", "University of Otago", "a tenth of people", "This work is based on", "Relative, not absolute",
                  "Source: Stats NZ", "business units (February", "consented November"):   # T-139: area_stats files only
        assert words not in src, words                                     # findings 8 and 9's wording: meta.json only
    assert '"area": area_text.meta()' in open(os.path.join(HERE, "build_cells.py")).read()


def test_the_worker_refuses_the_decile_as_a_search_condition():
    """T-132 review finding 6 (4 Dec): the decile is shown with a parcel but is never a search condition, so the service
    cannot list addresses by how deprived their neighbourhood is. The same rule as landquery.py's NOT_FILTERABLE."""
    if not node(): return
    d = assets(); w = tempfile.mkdtemp()
    try:
        src = open(os.path.join(HERE, "worker", "src", "index.js"), encoding="utf-8").read()
        open(os.path.join(w, "index.mjs"), "w", encoding="utf-8").write(src + "\nexport { Service };\n")
        prog = f"""
import {{ Service }} from {json.dumps(os.path.join(w, "index.mjs"))};
import {{ readFileSync }} from "node:fs";
const svc = new Service({{}}, JSON.parse(readFileSync({json.dumps(d)} + "/meta.json", "utf8")));
const out = {{}};
for (const [c, op, v] of [["nzdep_decile", "=", 9], ["nzdep_decile", "in", [9, 10]], ["nzdep_decile", "not_null", null], ["sa2_name", "=", "x"]]) {{
  try {{ svc._condition({{ column: c, op, value: v }}); out[c + op] = "ok"; }} catch (e) {{ out[c + op] = e.message; }}
}}
process.stdout.write(JSON.stringify(out));
"""
        r = subprocess.run(["node", "--input-type=module", "-e", prog], capture_output=True, text=True)
        assert not r.returncode, r.stderr
        out = json.loads(r.stdout)
        assert out.pop("sa2_name=") == "ok"
        assert all("cannot be a search condition" in m for m in out.values()), out
    finally: shutil.rmtree(d, ignore_errors=True); shutil.rmtree(w, ignore_errors=True)


def test_the_worker_links_the_terms_from_get_slash_and_about():
    """T-138: GET / gives the same text as the hosted service's (server_text.HOME), with the terms of use; `about` is
    meta.json's, which build_cells.py writes from landquery's about() (which carries `terms`)."""
    import re
    from server_text import HOME
    src = open(os.path.join(HERE, "worker", "src", "index.js"), encoding="utf-8").read()
    assert re.search(r"^const HOME = `(.*?)`;$", src, re.M | re.S).group(1) == HOME
    assert landquery.TERMS_URL in HOME and "about = lq.about()" in open(os.path.join(HERE, "build_cells.py")).read()
    if not node(): return
    d = assets(); w = tempfile.mkdtemp()
    meta = json.load(open(os.path.join(d, "meta.json"))); meta["about"]["terms"] = landquery.TERMS_URL
    json.dump(meta, open(os.path.join(d, "meta.json"), "w"))
    try:
        open(os.path.join(w, "index.mjs"), "w", encoding="utf-8").write(src + "\nexport { Service };\n")
        prog = f"""
import worker, {{ Service }} from {json.dumps(os.path.join(w, "index.mjs"))};
import {{ readFileSync }} from "node:fs";
const r = await worker.fetch(new Request("https://lq.example/"), {{}});
const svc = new Service({{}}, JSON.parse(readFileSync({json.dumps(d)} + "/meta.json", "utf8")));
process.stdout.write(JSON.stringify({{ status: r.status, type: r.headers.get("content-type"), text: await r.text(), about: svc.about() }}));
"""
        r = subprocess.run(["node", "--input-type=module", "-e", prog], capture_output=True, text=True)
        assert not r.returncode, r.stderr
        out = json.loads(r.stdout)
        assert out["status"] == 200 and out["type"].startswith("text/plain") and out["text"] == HOME
        assert out["about"]["terms"] == landquery.TERMS_URL
    finally: shutil.rmtree(d, ignore_errors=True); shutil.rmtree(w, ignore_errors=True)


def test_the_worker_returns_hazard_notes_but_refuses_them_as_conditions():
    """T-134: tsunami_zone_note and liq_note are read with the class, never a search condition (landquery.NOTE_ONLY, in
    meta.json as note_only); the classes are conditions. A meta.json without note_only (older build_cells.py) fails
    closed, like the other lists."""
    if not node(): return
    d = assets(); w = tempfile.mkdtemp()
    meta = json.load(open(os.path.join(d, "meta.json")))
    meta["all_columns"] += ["tsunami_zone", "tsunami_zone_note", "liq_class", "liq_note"]
    json.dump(meta, open(os.path.join(d, "meta.json"), "w"))
    del meta["note_only"]; json.dump(meta, open(os.path.join(d, "old.json"), "w"))
    try:
        src = open(os.path.join(HERE, "worker", "src", "index.js"), encoding="utf-8").read()
        open(os.path.join(w, "index.mjs"), "w", encoding="utf-8").write(src + "\nexport { Service };\n")
        prog = f"""
import {{ Service }} from {json.dumps(os.path.join(w, "index.mjs"))};
import {{ readFileSync }} from "node:fs";
const svc = new Service({{}}, JSON.parse(readFileSync({json.dumps(d)} + "/meta.json", "utf8")));
const out = {{}};
for (const [c, op, v] of [["liq_note", "contains", "Possible"], ["tsunami_zone_note", "=", "x"], ["liq_note", "not_null", null],
                          ["liq_class", "=", "Possible"], ["tsunami_zone", "in", ["Red", "Orange"]]]) {{
  try {{ svc._condition({{ column: c, op, value: v }}); out[c + op] = "ok"; }} catch (e) {{ out[c + op] = e.message; }}
}}
try {{ new Service({{}}, JSON.parse(readFileSync({json.dumps(d)} + "/old.json", "utf8"))); out.old = "ok"; }} catch (e) {{ out.old = e.message; }}
process.stdout.write(JSON.stringify(out));
"""
        r = subprocess.run(["node", "--input-type=module", "-e", prog], capture_output=True, text=True)
        assert not r.returncode, r.stderr
        out = json.loads(r.stdout)
        assert out.pop("liq_class=") == "ok" and out.pop("tsunami_zonein") == "ok"
        assert "meta.json lacks note_only" in out.pop("old")
        for k, m in out.items():
            col = "liq_note" if k.startswith("liq") else "tsunami_zone_note"
            assert m == f"{col} is a note to read with each parcel, not a search condition: filter on {landquery.NOTE_ONLY[col]}", (k, m)
    finally: shutil.rmtree(d, ignore_errors=True); shutil.rmtree(w, ignore_errors=True)


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
