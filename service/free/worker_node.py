"""Run the free Worker's own code (an index.js) in node over a folder of build_cells.py's files, without wrangler: for
each query, the answer exactly as the Worker serialises it (JSON.stringify of the tool's result, or {"error": ...})
and what the request read through env.ASSETS (files, bytes fetched, by top folder) and decoded (bytes the code's
TextDecoder turned into text; an old Worker reading whole files with r.text()/r.json() decodes what it fetches).
Used by test_layout.py (old and new layout give the same answers) and service/perf/free_layout.py (the numbers).

answers(index_js, assets_dir, queries) -> [{"out": str, "files": n, "bytes": n, "decoded": n, "by": {folder: [files, bytes]}}]
queries: [[tool, arguments], ...] for about, columns, parcel, search (callTool's names)."""
import json, os, shutil, subprocess, tempfile

PROG = r"""
import { readFileSync, existsSync, statSync } from "node:fs";
const [D, src, qfile, outfile] = process.argv.slice(2);
let decoded = 0;
const TD = globalThis.TextDecoder;
globalThis.TextDecoder = class extends TD { decode(b, o) { if (b) decoded += b.byteLength; return super.decode(b, o); } };
const mod = await import(src);
let files = 0, bytes = 0, by = {};
const env = { ASSETS: { fetch: async req => {
  const rel = new URL(req.url).pathname, p = D + rel;
  if (!existsSync(p) || !statSync(p).isFile()) return new Response("", { status: 404 });
  const b = readFileSync(p), top = rel.split("/")[1].replace(/\.(pack|json)$/, "");
  if (rel !== "/meta.json") { files++; bytes += b.byteLength; by[top] = by[top] || [0, 0]; by[top][0]++; by[top][1] += b.byteLength; }
  return new Response(b);
} } };
const meta = JSON.parse(readFileSync(D + "/meta.json", "utf8"));
const out = [];
for (const [name, args] of JSON.parse(readFileSync(qfile, "utf8"))) {
  files = 0; bytes = 0; by = {}; decoded = 0;
  let r;
  try { r = await mod.callTool(new mod.Service(env, meta), name, args); if (r === null) r = { error: "unknown tool" }; }
  catch (e) { r = e instanceof mod.QueryError ? { error: e.message } : { internal: String(e && e.stack || e) }; }
  out.push({ out: JSON.stringify(r), files, bytes, decoded, by });
}
const { writeFileSync } = await import("node:fs");
writeFileSync(outfile, JSON.stringify(out));
"""


def answers(index_js, assets_dir, queries):
    w = tempfile.mkdtemp()
    try:
        src = open(index_js, encoding="utf-8").read()
        open(os.path.join(w, "index.mjs"), "w", encoding="utf-8").write(src + "\nexport { Service, callTool, QueryError };\n")
        open(os.path.join(w, "run.mjs"), "w", encoding="utf-8").write(PROG)
        q, o = os.path.join(w, "q.json"), os.path.join(w, "out.json")
        json.dump(queries, open(q, "w"))
        r = subprocess.run(["node", "--max-old-space-size=4096", os.path.join(w, "run.mjs"), os.path.abspath(assets_dir),
                            os.path.join(w, "index.mjs"), q, o], capture_output=True, text=True)
        if r.returncode: raise RuntimeError(r.stderr[-3000:])
        return json.load(open(o))
    finally: shutil.rmtree(w, ignore_errors=True)


def node():
    return shutil.which("node") is not None
