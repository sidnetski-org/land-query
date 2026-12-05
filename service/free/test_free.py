"""Compare the free Worker (served locally by `wrangler dev`) with service/landquery.py on the same national results:
test_free.py RESULTS_DIR URL [N]   (URL e.g. http://127.0.0.1:8799/mcp; the Worker's public/ holds build_cells.py's
output for RESULTS_DIR). Checks N random parcels by id, N/4 appellations, N/4 small boxes with and without filters,
the about and columns tools, refusals both services share (decile, meshblock code, odd ops and columns), the free
service's own refusals, and the HTTP layer. Exit 1 on any difference, or when fewer than half the boxes could be
compared (free-service review 5 Dec, finding 8). The parcels and boxes are chosen by SEED (default 7) from the index
alone (picked), so a rerun checks the same ones; how often boxes are too dense is build_cells.py's density_check."""
import http.client, json, os, random, sys, urllib.error, urllib.parse, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from landquery import LandQuery, QueryError
from server_text import instructions

URL = None
UA = {"user-agent": "land-query-test/1"}   # Cloudflare refuses Python-urllib's own (error 1010) on workers.dev


def opened(req):
    """urlopen with retries on dropped TLS or connections (this network drops some handshakes to Cloudflare); an HTTP
    error status is an answer, returned as it is."""
    import ssl, time
    for i in range(5):
        try: return urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as e: return e
        except (urllib.error.URLError, ssl.SSLError, ConnectionError, TimeoutError) as e:
            if i == 4: raise
            print(f"retry after {type(e).__name__}", file=sys.stderr); time.sleep(2 + 3 * i)


def rpc(msg, raw=None, headers=None):
    """(HTTP status, parsed JSON or text) for one POST to /mcp."""
    body = raw if raw is not None else json.dumps(msg).encode()
    r = opened(urllib.request.Request(URL, body, {"content-type": "application/json", **UA, **(headers or {})}))
    text = r.read().decode()
    try: return r.status, json.loads(text)
    except ValueError: return r.status, text


def get(path):
    u = urllib.parse.urljoin(URL, path)
    r = opened(urllib.request.Request(u, headers=UA))
    return r.status, r.read().decode(errors="replace")


def call(name, args):
    return rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})[1]["result"]["structuredContent"]


def chunked_post(n):
    """A POST of n bytes with no content-length (chunked): the Worker must stop reading at its limit."""
    u = urllib.parse.urlparse(URL)
    c = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.hostname, u.port, timeout=30)
    c.putrequest("POST", u.path); c.putheader("content-type", "application/json"); c.putheader("user-agent", UA["user-agent"])
    c.putheader("transfer-encoding", "chunked"); c.endheaders()
    try:
        for i in range(0, n, 16384):
            part = b" " * min(16384, n - i)
            c.send(b"%x\r\n%s\r\n" % (len(part), part))
        c.send(b"0\r\n\r\n")
    except (BrokenPipeError, ConnectionResetError): pass   # the server may answer (413) before the body ends
    return c.getresponse().status


def http_checks(lq, bad):
    """The HTTP layer and the static files' privacy (run_worker_first: no file is served as it is)."""
    s, t = get("/")
    if s != 200 or "not advice" not in t or "github.com/sidnetski-org/land-query" not in t: bad.append(f"GET / {s}")
    for f in ("/meta.json", "/cells.json", "/idx/0_0.json", "/idx/0_0.pack", "/cells/0.pack", "/prov/0.pack", "/ids/0.json", "/names/0.json"):
        if get(f)[0] != 404: bad.append(f"{f} is served")
    if rpc(None, raw=b"{nope")[1].get("error", {}).get("code") != -32700: bad.append("bad JSON")
    if "batches" not in str(rpc([{"jsonrpc": "2.0", "id": 1, "method": "ping"}])[1]): bad.append("batch")
    if rpc(None, raw=b" " * 70_000)[0] != 413: bad.append("large body")
    if chunked_post(70_000) != 413: bad.append("large chunked body")
    if rpc({"jsonrpc": "2.0", "method": "ping"})[0] != 202: bad.append("notification")
    if rpc({"jsonrpc": "2.0", "id": 1, "method": "nope"})[1].get("error", {}).get("code") != -32601: bad.append("unknown method")
    if rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": [1]})[1].get("error", {}).get("code") != -32602: bad.append("params not an object")
    if rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "nope"}})[1].get("error", {}).get("code") != -32602: bad.append("unknown tool")
    init = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})[1]["result"]
    if init["instructions"] != instructions(lq): bad.append("initialize instructions")


def norm(x):
    """JSON round trip; floats to 9 significant digits (Python and JS print some doubles differently)."""
    def f(v):
        if isinstance(v, (int, float)) and not isinstance(v, bool): return float(f"{v:.9g}")
        if isinstance(v, dict): return {k: f(w) for k, w in v.items()}
        if isinstance(v, list): return [f(w) for w in v]
        return v
    return f(json.loads(json.dumps(v_ := x, default=str)))


def picked(lq, cols, k, seed, where="TRUE"):
    """k rows of cols (SQL) from units, chosen by a hash of unit_id and seed: the same rows for the same index and
    seed, whatever columns or row groups the file has (DuckDB's USING SAMPLE drew new rows on every run, so a rerun
    after a change tested other boxes than the run before it)."""
    return lq.db.execute(f"SELECT {cols} FROM units WHERE {where} ORDER BY hash(unit_id, {int(seed)}), unit_id LIMIT {int(k)}").fetchall()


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

    http_checks(lq, bad)
    same("about", lq.about(), call("about", {}))
    same("columns", lq.describe_columns(), call("columns", {}))
    same("columns zone", lq.describe_columns("zone"), call("columns", {"contains": "zone"}))
    seed = int(os.environ.get("SEED", "7"))
    rnd = random.Random(seed)
    ids = [r[0] for r in picked(lq, "unit_id", 2000, seed)]
    for uid in rnd.sample(ids, n):
        same(f"parcel {uid}", py(lq, "parcel", uid), call("parcel", {"unit_id": uid}))
    apps = [r[0] for r in picked(lq, "appellation", 2000, seed, "appellation IS NOT NULL")]
    apps = rnd.sample(apps, n // 4) + ["Crown Land", "Otarāua B2E Block"]   # the second: CRC-32 of non-ASCII text
    if not py(lq, "parcel", None, "Otarāua B2E Block").get("total"): bad.append("no 'Otarāua B2E Block' parcel: pick another macron name")
    for a in apps:
        p, w = py(lq, "parcel", None, a), call("parcel", {"appellation": a})
        if "note" in w:   # many parcels in many cells: an exact total, and the first rows, never others in their place
            k = w["count"]
            same(f"appellation {a} (cut short)", (p["total"], p["rows"][:k]), (w["total"], w["rows"]))
            if k == 0: bad.append(f"appellation {a}: no rows at all")
        else: same(f"appellation {a}", p, w)
    same("parcel missing", py(lq, "parcel", 1), call("parcel", {"unit_id": 1}))
    same("parcel bad", py(lq, "parcel", 1.5), call("parcel", {"unit_id": 1.5}))
    pts = picked(lq, "(bbox_xmin + bbox_xmax) / 2, (bbox_ymin + bbox_ymax) / 2", 500, seed)
    num = [c for c in lq.columns if lq.db.execute(f'SELECT typeof("{c}") FROM units WHERE "{c}" IS NOT NULL LIMIT 1').fetchone() in (("DOUBLE",), ("BIGINT",), ("INTEGER",))]
    checked, ok_box = 0, None
    tried, refused = {50: 0, 200: 0, 500: 0}, {50: 0, 200: 0, 500: 0}
    for x, y in rnd.sample(pts, n // 2):
        half = rnd.choice([50, 200, 500])
        box = [x - half, y - half, x + half, y + half]; tried[half] += 1
        w = call("search", {"bbox": box, "columns": ["area_m2"] if "area_m2" in lq.columns else None, "limit": 500})
        if "too many parcels for the free service" in w.get("error", ""): refused[half] += 1; continue   # its own refusal
        # any other error is a difference (unless Python gives the same one)
        same(f"search {box}", py(lq, "search", box, None, ["area_m2"] if "area_m2" in lq.columns else None, 500), w)
        c = rnd.choice(num)
        v = lq.db.execute(f'SELECT median("{c}") FROM units WHERE "{c}" IS NOT NULL').fetchone()[0]
        where = [{"column": c, "op": rnd.choice([">", "<=", "not_null", "is_null"]), "value": v}]
        if where[0]["op"] in ("not_null", "is_null"): where[0].pop("value")
        same(f"search {box} {where}", py(lq, "search", box, where, None, 100), call("search", {"bbox": box, "where": where}))
        for cols in ([], [c], lq.columns[:25]):   # empty means all; more than 20 named: those, with the 100-row cap
            same(f"search {box} columns {len(cols)}", py(lq, "search", box, None, cols, 500), call("search", {"bbox": box, "columns": cols, "limit": 500}))
        checked += 1; ok_box = box
    print("refused as too dense for the free service: " + ", ".join(f"{2 * h} m boxes {refused[h]} of {tried[h]}" for h in tried))
    if checked < n // 4 or ok_box is None: bad.append(f"only {checked} of {n // 2} boxes compared")
    # how often small boxes may be refused is build_cells.py's density_check (2,000 fixed boxes a size): on these ~21
    # boxes a size, its 2% for 100 m failed on any one refusal, about one run in five at the design's 1% (5 Dec)
    # refusals both services share, in the last box both answered
    box = ok_box or [0, 0, 1, 1]
    for label, where, cols in [
            ("decile filter", [{"column": "nzdep_decile", "op": "=", "value": 9}], None),
            ("meshblock filter", [{"column": "mb2023", "op": "in", "value": ["0000100", "0000200"]}], None),
            ("decile column in a search", None, ["nzdep_decile"]),
            ("meshblock column in a search", None, ["mb2023"]),
            ("text for a number", [{"column": "unit_id", "op": "=", "value": "123"}], None),
            ("number for text", [{"column": "appellation", "op": "in", "value": ["Lot 1 DP 1", 5]}], None),
            ("op constructor", [{"column": "area_m2", "op": "constructor", "value": 1}], None),
            ("op __proto__", [{"column": "area_m2", "op": "__proto__", "value": 1}], None),
            ("op hasOwnProperty", [{"column": "area_m2", "op": "hasOwnProperty", "value": 1}], None),
            ("op null", [{"column": "area_m2", "op": None, "value": 1}], None),
            ("contains on a number", [{"column": "area_m2", "op": "contains", "value": "."}], None),
            ("unknown column", None, ["nope"]),
            ("unknown filter column", [{"column": "nope", "op": "=", "value": 1}], None)]:
        if label.startswith(("meshblock", "decile")) and "mb2023" not in lq.all_columns: continue
        p, w = py(lq, "search", box, where, cols, 100), call("search", {"bbox": box, "where": where, "columns": cols})
        same(f"refusal: {label}", p, w)
        if "error" not in w: bad.append(f"not refused: {label}")
    if any("nzdep_decile" in r["values"] or "mb2023" in r["values"] for r in call("search", {"bbox": box, "limit": 5}).get("rows", [])):
        bad.append("a search returns the decile or the meshblock code")
    for far in ([2e20, 0, 2e20, 0], [-1e9, -1e9, -1e9, -1e9], [-20000, -20000, 0, 0], [1760000, 5440000, 1760000, 5440000]):
        same(f"search far or on a square's edge {far}", py(lq, "search", far, None, None, 100), call("search", {"bbox": far}))
    for col in ("appellation", "suburb_locality"):   # text columns: contains and in agree, on a value in the box
        got = call("search", {"bbox": box, "columns": [col], "where": [{"column": col, "op": "not_null"}], "limit": 1})["rows"]
        if not got: continue
        v = got[0]["values"][col]
        for where in ([{"column": col, "op": "contains", "value": v[:3]}], [{"column": col, "op": "in", "value": [v, "x"]}]):
            same(f"search {where}", py(lq, "search", box, where, None, 100), call("search", {"bbox": box, "where": where}))
    w = call("search", {"where": [{"column": "unit_id", "op": "=", "value": 5}]})
    if "bbox" not in w.get("error", ""): bad.append("search without bbox not refused")
    w = call("search", {"bbox": [1.75e6, 5.91e6, 1.77e6, 5.93e6]})   # 20 km of central Auckland
    if "too many parcels for the free service" not in w.get("error", ""): bad.append("a dense 20 km box not refused")
    print(f"{len(bad)} differences; {checked} boxes compared" + (": " + ", ".join(bad[:10]) if bad else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], *(int(a) for a in sys.argv[3:4]))
