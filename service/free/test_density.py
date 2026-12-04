"""When the free Worker refuses a box as too dense, and how often (deploy of 5 Dec: "1 of 21 100 m boxes refused (over
2%)" after the tsunami and liquefaction notes were added, 0 of 21 before).

The Worker refuses a search when the cells its bbox meets hold more than max_read parcels: a count from the idx
entries, never the rows' bytes or CPU. These tests build the cells with build_cells.main from a made-up dense town
(25 m parcels, with long road parcels stretching some cells) with realistic note sizes and without notes, and check:
the idx (what the refusal reads) is the same either way; build_cells.reads counts what the Worker refuses (run in
node); density_check fails a build only on a real share of boxes, unlike test_free.py's 21 random boxes; test_free's
picked rows are the same on every run.
Run: python3 service/free/test_density.py (or pytest)."""
import contextlib, io, json, os, random, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE)); sys.path.insert(0, HERE)
import build_cells

TSUNAMI_NOTE = ("Red zone: the area to evacuate in any tsunami warning, natural or official. Evacuation zones show where "
                "to go in a warning; they are not a measure of risk. Christchurch City Council tsunami evacuation zones "
                "(CC BY 4.0). Share of the parcel in the zone as mapped.")                  # about 280 bytes, as on the laptop
LIQ_NOTE = ("Liquefaction Damage is Possible. Tasman District Council, Liquefaction Vulnerability Assessment (Level A, "
            "basic desktop assessment, 2021-11-28): a regional screening at a scale of 1:250,000 or coarser, not a "
            "substitute for a geotechnical investigation of a site. Contains data from Tasman District Council, "
            "licensed under CC BY 4.0. The assessment does not say whether damage will happen on this parcel.")  # about 470


def town(notes, side=160, step=25.0, roads=20, seed=3):
    """A prepared results folder (prepare_national output, from test_service.hazard_fixture) whose units.parquet is a
    made-up town: side x side parcels of step metres, and `roads` long thin parcels (1.5-3 km by 12 m) across it. notes:
    every parcel carries both hazard notes (realistic lengths), else none of the hazard columns hold a value."""
    import pandas as pd
    import test_service as T
    with contextlib.redirect_stdout(io.StringIO()): _, _, _, out = T.hazard_fixture()
    p = os.path.join(out, "units.parquet")
    base = pd.read_parquet(p).iloc[[0]]
    rnd, boxes = random.Random(seed), []
    for i in range(side):
        for j in range(side):
            x, y = 1_570_000 + i * step, 5_180_000 + j * step
            boxes.append((x, y, x + step - 1, y + step - 1))
    for _ in range(roads):
        L, x, y = rnd.uniform(1500, 3000), 1_570_000 + rnd.uniform(0, side * step), 5_180_000 + rnd.uniform(0, side * step)
        boxes.append((x - L / 2, y, x + L / 2, y + 12) if rnd.random() < 0.5 else (x, y - L / 2, x + 12, y + L / 2))
    df = base.loc[base.index.repeat(len(boxes))].reset_index(drop=True)
    df["unit_id"] = range(1000, 1000 + len(boxes))
    df["appellation"] = [f"Lot {k} DP 9" for k in range(len(boxes))]
    df[["bbox_xmin", "bbox_ymin", "bbox_xmax", "bbox_ymax"]] = boxes
    df["rep_x"] = (df.bbox_xmin + df.bbox_xmax) / 2; df["rep_y"] = (df.bbox_ymin + df.bbox_ymax) / 2
    if notes:
        df["tsunami_zone"], df["tsunami_zone_pct"], df["tsunami_zone_note"] = "Red", 100.0, TSUNAMI_NOTE
        df["liq_class"], df["liq_pct"], df["liq_note"] = "Possible", 100.0, LIQ_NOTE
    else:
        for c in ("tsunami_zone", "tsunami_zone_pct", "tsunami_zone_note", "liq_class", "liq_pct", "liq_note"): df[c] = None
    df.to_parquet(p)
    return out


def built(results):
    """build_cells.main's output folder for results, and what it printed."""
    out = tempfile.mkdtemp(); f = io.StringIO()
    with contextlib.redirect_stdout(f): build_cells.main(results, out)
    return out, f.getvalue()


def files(d, sub):
    return {f: open(os.path.join(d, sub, f), "rb").read() for f in sorted(os.listdir(os.path.join(d, sub)))}


def squares(d):
    """{square: bytes} of every idx square (members of the idx packs)."""
    return {k: v for f in sorted(os.listdir(os.path.join(d, "idx"))) for k, v in build_cells.read_pack(os.path.join(d, "idx", f)).items()}


def index_of(d):
    return list({c[0]: c for f in squares(d).values() for c in json.loads(f)}.values())


def test_the_density_the_worker_refuses_by_does_not_change_with_the_notes():
    """The 5 Dec deploy's guess (the notes' bytes made a 100 m box too dense) does not hold: with every parcel carrying
    both notes (~750 bytes more a row, as in Tasman), the cells are larger, but the idx files, the id files and the
    density the build reports are byte for byte the same as without notes."""
    try: plain, noted = town(False), town(True)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    a, la = built(plain); b, lb = built(noted)
    try:
        assert files(a, "idx") == files(b, "idx") and squares(a) == squares(b) and files(a, "ids") == files(b, "ids")
        da, db = [l for l in la.splitlines() if l.startswith("boxes over")], [l for l in lb.splitlines() if l.startswith("boxes over")]
        assert da and da == db, (la, lb)
        sa = sum(os.path.getsize(os.path.join(a, "cells", f)) for f in os.listdir(os.path.join(a, "cells")))
        sb = sum(os.path.getsize(os.path.join(b, "cells", f)) for f in os.listdir(os.path.join(b, "cells")))   # packs of cells
        assert sb > 1.5 * sa   # the notes are there: the rows grew, the refusals did not
    finally:
        for d in (a, b, plain, noted): shutil.rmtree(d, ignore_errors=True)


def node():
    return shutil.which("node") is not None


def test_reads_counts_what_the_worker_refuses():
    """build_cells.reads (the density check's count) gives the Worker's own refusal, run in node on the built files:
    refused exactly when the count is over max_read, and that count is the one the Worker's message gives."""
    if not node(): print("SKIPPED without node"); return
    try: res = town(True)
    except ImportError as e: print("SKIPPED without the pipeline's packages:", e); return
    d, _ = built(res); w = tempfile.mkdtemp()
    try:
        index = index_of(d)
        rnd = random.Random(5)
        boxes = []
        for _ in range(60):
            x, y, h = 1_570_000 + rnd.uniform(0, 4000), 5_180_000 + rnd.uniform(0, 4000), rnd.choice([50, 200, 500])
            boxes.append([x - h, y - h, x + h, y + h])
        want = [int(build_cells.reads(index, [(b[0] + b[2]) / 2], [(b[1] + b[3]) / 2], (b[2] - b[0]) / 2)[0]) for b in boxes]
        assert any(n > build_cells.MAX_READ for n in want) and any(n <= build_cells.MAX_READ for n in want)   # both kinds
        src = open(os.path.join(HERE, "worker", "src", "index.js"), encoding="utf-8").read()
        open(os.path.join(w, "index.mjs"), "w", encoding="utf-8").write(src + "\nexport { Service };\n")
        prog = f"""
import {{ Service }} from {json.dumps(os.path.join(w, "index.mjs"))};
import {{ readFileSync, existsSync }} from "node:fs";
const D = {json.dumps(d)};
const env = {{ ASSETS: {{ fetch: async req => {{ const p = D + new URL(req.url).pathname;
  return existsSync(p) ? new Response(readFileSync(p)) : new Response("", {{ status: 404 }}); }} }} }};
const svc = new Service(env, JSON.parse(readFileSync(D + "/meta.json", "utf8")));
const out = [];
for (const b of {json.dumps(boxes)}) {{ try {{ const r = await svc.search(b, null, ["area_m2"], 500); out.push(r.count); }} catch (e) {{ out.push(e.message); }} }}
process.stdout.write(JSON.stringify(out));
"""
        r = subprocess.run(["node", "--input-type=module", "-e", prog], capture_output=True, text=True)
        assert not r.returncode, r.stderr
        for n, got in zip(want, json.loads(r.stdout)):
            if n > build_cells.MAX_READ: assert got == f"this area holds too many parcels for the free service (about {n}; at most {build_cells.MAX_READ} can be read in one request): use a smaller bbox", (n, got)
            else: assert isinstance(got, int), (n, got)
    finally:
        for x in (d, w, res): shutil.rmtree(x, ignore_errors=True)


def cells(every):
    """Index entries for a made-up grid of 100 x 100 cells of 100 parcels, 300 m apart (a 400 m box meets at most 9:
    900 parcels), with 15 more cells of 100 stacked on the middle of every `every`-th one (a box there reads 1,600, over
    the budget); and one parcel centre a grid cell, its middle (unit_id, x, y)."""
    index, uid, cx, cy = [], [], [], []
    for i in range(100):
        for j in range(100):
            x, y, k = i * 300.0, j * 300.0, i * 100 + j
            index.append([f"c{k}", 100, x, y, x + 299, y + 299]); uid.append(k); cx.append(x + 150); cy.append(y + 150)
            if k % every == 0: index += [[f"d{k}_{m}", 100, x + 149, y + 149, x + 151, y + 151] for m in range(15)]
    return index, uid, cx, cy


def test_the_density_check_gates_on_a_share_of_many_fixed_boxes():
    """test_free.py's old gate (2% of about 21 random 100 m boxes) failed on any one refusal: at the design's 1% it fails
    about one deploy in five, whatever changed. density_check counts DENSITY_N fixed boxes a size: the same build gives
    the same answer, ~1% passes, and a build with many dense spots fails with the shares."""
    import numpy as np
    index, uid, cx, cy = cells(97)   # about 1% of the boxes
    d = build_cells.density(index, uid, cx, cy)
    assert 0 < d[50] <= build_cells.DENSITY_MAX[50], d          # a few boxes refused, under the limit
    assert d == build_cells.density(index, uid, cx, cy)        # the same boxes every time
    assert build_cells.density_check(index, uid, cx, cy).startswith("boxes over the read budget (2000 parcel-centred")
    # the old gate on 21 boxes drawn at random at this share: fails often (a flaky deploy gate)
    p = d[50]; fail21 = 1 - (1 - p) ** 21
    assert fail21 > 0.05, fail21
    # the order the rows come in does not change the boxes (they are picked in unit_id order)
    perm = np.random.default_rng(0).permutation(len(uid))
    assert build_cells.density(index, [uid[i] for i in perm], [cx[i] for i in perm], [cy[i] for i in perm]) == d
    index, uid, cx, cy = cells(31)   # about 3%
    try: build_cells.density_check(index, uid, cx, cy); assert False, "a dense build must be refused"
    except SystemExit as e: assert "too dense for the free service's read budget (1400 parcels): 100 m boxes" in str(e), str(e)


def test_test_free_picks_the_same_rows_on_every_run_whatever_the_columns():
    """test_free.picked: the same parcels for the same index and seed, in two files with other columns and another row
    order (DuckDB's USING SAMPLE gave new boxes on every run, so the deploy of 5 Dec compared other boxes than the run
    before the notes), and other parcels for another seed."""
    import duckdb, test_free
    class L: pass
    a, b = L(), L()
    a.db, b.db = duckdb.connect(), duckdb.connect()
    a.db.execute("CREATE TABLE units AS SELECT range AS unit_id, range * 1.5 AS bbox_xmin FROM range(50000)")
    b.db.execute("CREATE TABLE units AS SELECT unit_id, bbox_xmin, repeat('note ', 100) AS liq_note FROM "
                 "(SELECT range AS unit_id, range * 1.5 AS bbox_xmin FROM range(50000)) ORDER BY unit_id DESC")
    pa = test_free.picked(a, "unit_id, bbox_xmin", 500, 7)
    assert pa == test_free.picked(a, "unit_id, bbox_xmin", 500, 7) == test_free.picked(b, "unit_id, bbox_xmin", 500, 7)
    assert len(set(pa)) == 500 and pa != test_free.picked(a, "unit_id, bbox_xmin", 500, 8)
    assert "USING SAMPLE" not in open(os.path.join(HERE, "test_free.py")).read().split('"""', 2)[2].replace("DuckDB's USING SAMPLE", "")


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
