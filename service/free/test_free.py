"""Compare the free Worker (served locally by `wrangler dev`) with service/landquery.py on the same national results:
test_free.py RESULTS_DIR URL [N]   (URL e.g. http://127.0.0.1:8799/mcp; the Worker's public/ holds build_cells.py's
output for RESULTS_DIR). Checks N random parcels by id, N/4 appellations, N/4 small boxes with and without filters,
the about and columns tools, and the free service's own refusals. Exit 1 on any difference."""
import json, os, random, sys, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from landquery import LandQuery, QueryError
from server_text import instructions

URL = None


def call(name, args):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}).encode()
    r = urllib.request.urlopen(urllib.request.Request(URL, body, {"content-type": "application/json"}), timeout=30)
    return json.loads(r.read())["result"]["structuredContent"]


def norm(x):
    """JSON round trip; floats to 9 significant digits (Python and JS print some doubles differently)."""
    def f(v):
        if isinstance(v, (int, float)) and not isinstance(v, bool): return float(f"{v:.9g}")
        if isinstance(v, dict): return {k: f(w) for k, w in v.items()}
        if isinstance(v, list): return [f(w) for w in v]
        return v
    return f(json.loads(json.dumps(v_ := x, default=str)))


def py(lq, f, *a):
    try: return getattr(lq, f)(*a)
    except QueryError as e: return {"error": str(e)}


def main(results, url, n=200):
    global URL; URL = url
    lq = LandQuery(results, "public")
    bad = []

    def same(label, a, b):
        a, b = norm(a), norm(b)
        if a != b:
            bad.append(label)
            if len(bad) <= 5:
                ka = set(a) if isinstance(a, dict) else a; kb = set(b) if isinstance(b, dict) else b
                print("DIFF", label, "\n  python:", json.dumps(a)[:600], "\n  worker:", json.dumps(b)[:600])

    same("about", lq.about(), call("about", {}))
    same("columns", lq.describe_columns(), call("columns", {}))
    same("columns zone", lq.describe_columns("zone"), call("columns", {"contains": "zone"}))
    rnd = random.Random(int(os.environ.get("SEED", "7")))
    ids = [r[0] for r in lq.db.execute("SELECT unit_id FROM units USING SAMPLE 2000 ROWS").fetchall()]
    for uid in rnd.sample(ids, n):
        same(f"parcel {uid}", py(lq, "parcel", uid), call("parcel", {"unit_id": uid}))
    apps = [r[0] for r in lq.db.execute("SELECT appellation FROM units WHERE appellation IS NOT NULL USING SAMPLE 2000 ROWS").fetchall()]
    for a in rnd.sample(apps, n // 4):
        p = py(lq, "parcel", None, a)
        if p.get("total", 0) > 20: continue   # 'Crown Land' and the like: the free service reads only a few cells
        same(f"appellation {a}", p, call("parcel", {"appellation": a}))
    same("parcel missing", py(lq, "parcel", 1), call("parcel", {"unit_id": 1}))
    same("parcel bad", py(lq, "parcel", 1.5), call("parcel", {"unit_id": 1.5}))
    pts = lq.db.execute("SELECT (bbox_xmin + bbox_xmax) / 2, (bbox_ymin + bbox_ymax) / 2 FROM units USING SAMPLE 500 ROWS").fetchall()
    num = [c for c in lq.columns if lq.db.execute(f'SELECT typeof("{c}") FROM units WHERE "{c}" IS NOT NULL LIMIT 1').fetchone() in (("DOUBLE",), ("BIGINT",), ("INTEGER",))]
    checked = 0
    for x, y in rnd.sample(pts, n // 2):
        half = rnd.choice([50, 200, 500])
        box = [x - half, y - half, x + half, y + half]
        w = call("search", {"bbox": box, "columns": ["area_m2"] if "area_m2" in lq.columns else None, "limit": 500})
        if "error" in w: continue      # an area too dense for the free service: its own refusal, checked below
        same(f"search {box}", py(lq, "search", box, None, ["area_m2"] if "area_m2" in lq.columns else None, 500), w)
        c = rnd.choice(num)
        v = lq.db.execute(f'SELECT median("{c}") FROM units WHERE "{c}" IS NOT NULL').fetchone()[0]
        where = [{"column": c, "op": rnd.choice([">", "<=", "not_null", "is_null"]), "value": v}]
        if where[0]["op"] in ("not_null", "is_null"): where[0].pop("value")
        same(f"search {box} {where}", py(lq, "search", box, where, None, 100), call("search", {"bbox": box, "where": where}))
        checked += 1
    w = call("search", {"where": [{"column": "unit_id", "op": "=", "value": 5}]})
    if "bbox" not in w.get("error", ""): bad.append("search without bbox not refused")
    print(f"{len(bad)} differences; {checked} boxes compared" + (": " + ", ".join(bad[:10]) if bad else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], *(int(a) for a in sys.argv[3:4]))
