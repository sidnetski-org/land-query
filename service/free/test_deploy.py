"""worker/deploy.sh's live check waits for the new Worker version before comparing (5 Dec: the check ran while the old
version still answered, found 31 differences and rolled back; a re-run minutes later found none). Run with stand-ins and
no network: a fake wrangler (dev, deploy, rollback), a fake python (build_cells.py, test_free.py) and a fake curl
playing the local dev server and the live Worker, whose /health names the old deploy until the test lets it name the new one. A copy of deploy.sh runs in a
throwaway git repository (it refuses uncommitted service code).
Run: python3 service/free/test_deploy.py   (the Worker's /health header part needs node)."""
import json, os, shutil, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))

WRANGLER = r"""#!/usr/bin/env bash
echo "wrangler $*" >> "$T/log"
case "$1" in
  dev) touch "$T/dev_up"; exec sleep 600 ;;
  deploy) while [ $# -gt 0 ]; do case "$1" in --var) echo "${2#DEPLOY_ID:}" > "$T/deployed_id";; esac; shift; done ;;
  rollback) echo rolled > "$T/rolled_back" ;;
esac
"""

PYTHON = r"""#!/usr/bin/env bash
case "$1" in
  */build_cells.py) mkdir -p "$3" && echo '{"run": "test run"}' > "$3/meta.json" ;;
  */test_free.py) case "$3" in
      http://127.0.0.1:8799/*) echo "local $3" >> "$T/log" ;;
      *) echo "live $3 after $(cat "$T/polls") polls, serving $(cat "$T/serving")" >> "$T/log"; exit "$(cat "$T/live_result")" ;;
    esac ;;
  *) exec python3 "$@" ;;
esac
"""

# curl (the sandbox, like the tests' "no network", allows no sockets): the local dev server answers once the fake
# `wrangler dev` has started; the live Worker's /health names the old deploy for the first `old_for` polls after
# deploying (absent: never the new one), then the new one; or `pattern` gives each poll's answer (new/old), then new.
CURL = r"""#!/usr/bin/env python3
import json, os, sys
t = os.environ["T"]; url = [a for a in sys.argv[1:] if a.startswith("http")][-1]
if url.startswith("http://127.0.0.1:8799/"):
    sys.exit(0 if url.endswith("/health") and os.path.exists(os.path.join(t, "dev_up")) else 7)
if not url.startswith("https://live.invalid/health"): sys.exit(6)
cfg = json.load(open(os.path.join(t, "cfg.json")))
p = os.path.join(t, "polls"); n = (int(open(p).read()) if os.path.exists(p) else 0) + 1; open(p, "w").write(str(n))
if cfg["pattern"] is not None: new_now = n > len(cfg["pattern"]) or cfg["pattern"][n - 1] == "new"
else: new_now = cfg["old_for"] is not None and n > cfg["old_for"]
d = os.path.join(t, "deployed_id"); new = open(d).read().strip() if os.path.exists(d) else None
serving = new if new_now and new else "old-deploy-id"
open(os.path.join(t, "serving"), "w").write(serving)
sys.stdout.write("HTTP/2 200\r\ncontent-type: text/plain\r\nX-Landquery-Deploy: " + serving + "\r\n\r\n")
"""


def run(old_for, live_result=0, wait=3, pattern=None):
    """deploy.sh in a throwaway repository with the stand-ins: (exit code, output, log lines, rolled back?, public/ kept)."""
    t = tempfile.mkdtemp()
    try:
        lq = os.path.join(t, "lq"); w = os.path.join(lq, "service", "free", "worker"); os.makedirs(w)
        shutil.copy(os.path.join(HERE, "worker", "deploy.sh"), w)
        os.makedirs(os.path.join(w, "public")); open(os.path.join(w, "public", "meta.json"), "w").write('{"run": "previous"}')
        open(os.path.join(lq, ".gitignore"), "w").write("service/free/worker/public*\nservice/free/worker/.d*\n")
        g = ["git", "-C", lq, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(g[:3] + ["init", "-q"], check=True); subprocess.run(g + ["add", "-A"], check=True)
        subprocess.run(g + ["commit", "-qm", "x"], check=True)
        bins = os.path.join(t, "bin"); os.makedirs(bins)
        for name, text in (("wrangler", WRANGLER), ("python", PYTHON), ("curl", CURL)):
            open(os.path.join(bins, name), "w").write(text); os.chmod(os.path.join(bins, name), 0o755)
        st = os.path.join(t, "state"); os.makedirs(st)
        open(os.path.join(st, "live_result"), "w").write(str(live_result))
        json.dump({"old_for": old_for, "pattern": pattern}, open(os.path.join(st, "cfg.json"), "w"))
        res = os.path.join(t, "results"); os.makedirs(res)
        env = dict(os.environ, T=st, WRANGLER=os.path.join(bins, "wrangler"), LQ_PYTHON=os.path.join(bins, "python"),
                   LIVE_URL="https://live.invalid/mcp", LQ_FREE_DEPLOY="yes", PATH=bins + os.pathsep + os.environ["PATH"],
                   LQ_LIVE_WAIT=str(wait), LQ_LIVE_POLL="0.05", LQ_LIVE_CONFIRM="3")
        r = subprocess.run(["bash", os.path.join(w, "deploy.sh"), res], env=env, capture_output=True, text=True, timeout=120)
        log = open(os.path.join(st, "log")).read().splitlines()
        deployed = open(os.path.join(st, "deployed_id")).read().strip() if os.path.exists(os.path.join(st, "deployed_id")) else None
        return dict(code=r.returncode, out=r.stdout + r.stderr, log=log, rolled=os.path.exists(os.path.join(st, "rolled_back")),
                    run=json.load(open(os.path.join(w, "public", "meta.json")))["run"], deployed=deployed, polls=int(open(os.path.join(st, "polls")).read()) if os.path.exists(os.path.join(st, "polls")) else 0)
    finally: shutil.rmtree(t, ignore_errors=True)


def live_lines(r): return [l for l in r["log"] if l.startswith("live ")]


def test_new_version_visible_at_once_is_checked_and_kept():
    r = run(old_for=0)
    assert r["code"] == 0 and not r["rolled"], r["out"]
    assert r["deployed"] and r["deployed"].count("-") >= 3, r["deployed"]   # commit-time-pid-random: one id a deploy
    assert any(l.startswith("wrangler deploy ") and f"--var DEPLOY_ID:{r['deployed']}" in l for l in r["log"]), r["log"]
    (line,) = live_lines(r)
    assert line.endswith(f"after 3 polls, serving {r['deployed']}"), line   # 3 answers in a row, then the comparison
    assert r["run"] == "test run" and "new version live after" in r["out"], r["out"]


def test_new_version_visible_after_some_polls_waits_then_checks():
    r = run(old_for=7)
    assert r["code"] == 0 and not r["rolled"], r["out"]
    (line,) = live_lines(r)
    assert line.endswith(f"after 10 polls, serving {r['deployed']}"), line   # 7 old answers, then 3 new in a row
    assert r["run"] == "test run"


def test_a_mixed_rollout_needs_answers_in_a_row():
    r = run(old_for=None, pattern=["new", "new", "old", "new", "old", "new", "new"])
    assert r["code"] == 0 and not r["rolled"], r["out"]
    (line,) = live_lines(r)
    assert line.endswith(f"after 8 polls, serving {r['deployed']}"), line   # polls 6, 7, 8 are the first three in a row


def test_never_visible_rolls_back_without_comparing():
    r = run(old_for=None, wait=2)
    assert r["code"] == 2 and r["rolled"], r["out"]
    assert live_lines(r) == [], r["log"]   # no comparison against the old version
    assert "NEW VERSION NOT LIVE after 2s" in r["out"] and "old-deploy-id" in r["out"] and r["deployed"] in r["out"], r["out"]
    assert any(l.startswith("wrangler rollback ") and "new version not live" in l for l in r["log"]), r["log"]
    assert r["run"] == "previous", r["run"]   # public/ back to the previous files
    assert r["polls"] > 3


def test_differences_once_the_new_version_answers_roll_back_at_once():
    r = run(old_for=2, live_result=1)
    assert r["code"] == 2 and r["rolled"], r["out"]
    (line,) = live_lines(r)   # compared once, against the new version: no retry of real differences
    assert line.endswith(f"after 5 polls, serving {r['deployed']}"), line
    assert "LIVE CHECK FAILED: rolling the Worker back" in r["out"], r["out"]
    assert any(l.startswith("wrangler rollback ") and "live check failed" in l for l in r["log"]), r["log"]
    assert r["run"] == "previous"


def test_the_worker_names_its_deploy_on_health():
    if not shutil.which("node"): print("SKIPPED without node"); return
    w = tempfile.mkdtemp()
    try:
        shutil.copy(os.path.join(HERE, "worker", "src", "index.js"), os.path.join(w, "index.mjs"))
        prog = f'''import w from {json.dumps(os.path.join(w, "index.mjs"))};
const a = await w.fetch(new Request("https://x/health?d=1"), {{ DEPLOY_ID: "abc-1" }});
const b = await w.fetch(new Request("https://x/health"), {{}});
console.log(JSON.stringify([await a.text(), a.headers.get("x-landquery-deploy"), a.headers.get("cache-control"), await b.text(), b.headers.get("x-landquery-deploy")]));'''
        r = subprocess.run(["node", "--input-type=module", "-e", prog], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        assert json.loads(r.stdout) == ["ok", "abc-1", "no-store", "ok", "none"], r.stdout
    finally: shutil.rmtree(w, ignore_errors=True)


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
