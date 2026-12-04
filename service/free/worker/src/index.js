// Free land-query service (T-26; docs/proposals/2026-12-03-free-query-service.md): MCP over HTTP at /mcp, stateless,
// JSON responses, reading the static files build_cells.py writes (served by this Worker's static assets, never public
// as raw files: assets are reached only through env.ASSETS here, see wrangler.toml run_worker_first).
// Same tools and answers as service/server.py + landquery.py on the national index, with the free plan's limits:
// a search reads at most MAX_CELLS cells (about MAX_CELLS * 300 parcels), so it needs a bbox unless it names a parcel.
const MAX_ROWS = 500, MAX_ROWS_ALL_COLUMNS = 100, MAX_CONDITIONS = 20, MAX_IN_VALUES = 1000, MAX_OFFSET = 100_000;
const MAX_BBOX_M = 20_000, WIDE_COLUMNS = 20, MAX_CELLS = 8, MAX_BODY = 64 * 1024;
// shown with a parcel, never a search condition (T-132 review finding 6; same list as service/landquery.py)
const NOT_FILTERABLE = new Set(["nzdep_decile"]);
const OPS = { "=": (a, b) => a === b, "!=": (a, b) => a !== b, "<": (a, b) => a < b, "<=": (a, b) => a <= b, ">": (a, b) => a > b, ">=": (a, b) => a >= b };
const WHOLE = new Set(["ww_pipe_year", "ww_pipe_condition_grade", "ww_pipe_dia_mm", "ws_pipe_dia_mm", "title_count", "easements_n",
  "land_covenants_n", "lidar_cells", "rbl_in_parcel_n"]);
const FIXED = ["unit_id", "appellation", "block_id", "geometry_source"];

class QueryError extends Error {}

async function asset(env, path) {
  const r = await env.ASSETS.fetch(new Request("https://assets.local/" + path));
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`asset ${path}: ${r.status}`);
  return r.json();
}

// zlib.crc32, as build_cells.py's name_file
const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
function crc32(s) { let c = 0xffffffff; for (const b of new TextEncoder().encode(s)) c = CRC[(c ^ b) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }

class Service {
  constructor(env, meta) { this.env = env; this.meta = meta; this.served = new Set(meta.columns); this.withheld = new Set(meta.withheld); this.all = new Set(meta.all_columns); }

  about() { return this.meta.about; }

  columns(contains) {
    if (contains != null && typeof contains !== "string") throw new QueryError("contains is text to look for in column names and meanings");
    const out = {};
    const q = contains ? contains.toLowerCase() : null;
    for (const c of this.meta.all_columns) {   // the index's own order, as landquery.py
      if (this.withheld.has(c)) {   // describing a withheld column can reveal its contents (T-52)
        if (q && !c.toLowerCase().includes(q)) continue;
        out[c] = { served: false, withheld: this.meta.why[c] }; continue;
      }
      const m = this.meta.column_meta[c];
      if (q && !c.toLowerCase().includes(q) && !String(m.meaning).toLowerCase().includes(q)) continue;
      out[c] = { ...m, served: true };
    }
    return out;
  }

  async parcel(unit_id, appellation, columns) {
    if (unit_id == null && !appellation) throw new QueryError("give unit_id or appellation");
    let keys, where;
    if (unit_id != null) {
      if (typeof unit_id === "boolean" || (typeof unit_id === "number" && !Number.isInteger(unit_id)) ||
          (typeof unit_id === "string" && !/^\s*[-+]?\d+\s*$/.test(unit_id)) || !["number", "string"].includes(typeof unit_id))
        throw new QueryError("unit_id is a LINZ parcel id, a whole number");
      const id = Number(unit_id);
      if (!Number.isSafeInteger(id)) throw new QueryError("unit_id is a LINZ parcel id, a whole number");
      const m = id >= 0 ? await asset(this.env, `ids/${id % this.meta.id_files}.json`) : null;
      keys = m && m[id] ? [m[id]] : [];
      where = [{ column: "unit_id", op: "=", value: id }];
    } else {
      const a = String(appellation);
      const m = await asset(this.env, `names/${crc32(a) % this.meta.name_files}.json`);
      keys = (m && Object.hasOwn(m, a)) ? m[a] : [];
      where = [{ column: "appellation", op: "=", value: a }];
    }
    if (keys.length > MAX_CELLS) keys = keys.slice(0, MAX_CELLS);   // 'Crown Land': the first cells' parcels (total says so)
    const out = await this._search(keys, null, where, columns, 20, 0, keys.length >= MAX_CELLS);
    // the parcel's area in plain words, with its credit (T-132), as service/area_text.py's area_summary
    for (const r of out.rows) { const a = areaSummary(r.values, this.meta.area); if (a) r.area = a; }
    return out;
  }

  async search(bbox, where, columns, limit = 100, offset = 0) {
    if (bbox == null) throw new QueryError("this free service needs a bbox for a search (at most a few km across in towns); "
      + "for country-wide questions use the national index download");
    if (!Array.isArray(bbox) || bbox.length !== 4) throw new QueryError("bbox is [xmin, ymin, xmax, ymax] in NZTM2000 metres");
    if (bbox.some(v => typeof v !== "number")) throw new QueryError("bbox values must be numbers");
    const [x0, y0, x1, y1] = bbox;
    if (!bbox.every(Number.isFinite) || x1 < x0 || y1 < y0) throw new QueryError("bbox must be finite, with xmin <= xmax and ymin <= ymax");
    if (x1 - x0 > MAX_BBOX_M || y1 - y0 > MAX_BBOX_M) throw new QueryError(`bbox at most ${MAX_BBOX_M / 1000} km across`);
    const index = await asset(this.env, "cells.json");
    const keys = index.filter(c => c.pbox[2] >= x0 && c.pbox[0] <= x1 && c.pbox[3] >= y0 && c.pbox[1] <= y1).map(c => c.key);
    if (keys.length > MAX_CELLS) throw new QueryError(`this area holds too many parcels for the free service (${keys.length} cells, at most ${MAX_CELLS}): use a smaller bbox`);
    return this._search(keys, [x0, y0, x1, y1], where, columns, limit, offset, false);
  }

  _columns(columns) {
    if (columns == null) return [...this.meta.columns];
    if (!Array.isArray(columns) || columns.some(c => typeof c !== "string")) throw new QueryError("columns is a list of column names");
    for (const c of columns) {
      if (!this.all.has(c)) throw new QueryError(`unknown column '${c}'`);
      if (this.withheld.has(c)) throw new QueryError(`${c} is withheld in public mode (${this.meta.why[c] || "licence"})`);
    }
    const cols = [...new Set(columns)];
    return cols.length > WIDE_COLUMNS ? [...this.meta.columns] : cols;
  }

  _condition(cond) {
    if (cond === null || typeof cond !== "object" || Array.isArray(cond)) throw new QueryError("each condition is an object: {column, op, value}");
    const c = cond.column, op = cond.op ?? "=", v = cond.value;
    if (typeof op !== "string") throw new QueryError("op is a string such as '=' or 'in'");
    if (typeof c !== "string") throw new QueryError("column is a column name (see the columns tool)");
    if (v !== null && typeof v === "object" && op !== "in") throw new QueryError(`op '${op}' takes a single value`);
    if (v == null && !["is_null", "not_null"].includes(op)) throw new QueryError(`op '${op}' needs a value; for empty values use is_null or not_null`);
    if (typeof v === "number" && !Number.isFinite(v)) throw new QueryError("values must be finite numbers");
    if (!this.all.has(c)) throw new QueryError(`unknown column '${c}'`);
    if (this.withheld.has(c)) throw new QueryError(`${c} is withheld in public mode, so it cannot be filtered on (${this.meta.why[c] || "licence"})`);
    if (NOT_FILTERABLE.has(c)) throw new QueryError(`${c} is shown with each parcel but cannot be a search condition: it describes the neighbourhood, and searching by it would list addresses by deprivation`);
    const i = c;   // resolved against a cell's own column list later
    if (OPS[op]) return { c: i, test: x => x != null && cmp(OPS[op], x, v) };
    if (op === "in") {
      if (!Array.isArray(v) || !v.length || v.length > 1000) throw new QueryError("'in' takes a list of 1 to 1000 values");
      return { c: i, test: x => x != null && v.some(w => cmp(OPS["="], x, w)) };
    }
    if (op === "is_null") return { c: i, test: x => x == null };
    if (op === "not_null") return { c: i, test: x => x != null };
    if (op === "contains") { const n = String(v).toLowerCase(); return { c: i, test: x => x != null && String(x).toLowerCase().includes(n) }; }
    throw new QueryError(`unknown op '${op}'; use one of ${JSON.stringify([...Object.keys(OPS), "in", "is_null", "not_null", "contains"].sort())}`);
  }

  async _search(keys, box, where, columns, limit, offset, truncated) {
    const cols = this._columns(columns);
    where = where ?? [];
    if (!Array.isArray(where) || where.length > MAX_CONDITIONS) throw new QueryError(`where is a list of at most ${MAX_CONDITIONS} conditions`);
    if (where.reduce((n, c) => n + (c && c.op === "in" && Array.isArray(c.value) ? c.value.length : 0), 0) > MAX_IN_VALUES)
      throw new QueryError(`at most ${MAX_IN_VALUES} values across all 'in' conditions`);
    const conds = where.map(c => this._condition(c));
    limit = whole(limit); offset = whole(offset);
    const cap = columns && cols.length <= WIDE_COLUMNS ? MAX_ROWS : MAX_ROWS_ALL_COLUMNS;
    limit = Math.max(1, Math.min(limit, cap));
    if (!(offset >= 0 && offset <= MAX_OFFSET)) throw new QueryError(`offset must be between 0 and ${MAX_OFFSET}`);
    const hits = [];
    for (const cell of await Promise.all(keys.map(k => asset(this.env, `cells/${k}.json`)))) {
      if (!cell) continue;
      const ix = Object.fromEntries(cell.cols.map((c, j) => [c, j]));
      const bx = box && ["x0", "y0", "x1", "y1"].map(k => ix["bbox_" + { x0: "xmin", y0: "ymin", x1: "xmax", y1: "ymax" }[k]]);
      for (const r of cell.rows) {
        if (box && !(r[bx[2]] >= box[0] && r[bx[0]] <= box[2] && r[bx[3]] >= box[1] && r[bx[1]] <= box[3])) continue;
        if (conds.every(k => k.test(r[ix[k.c]]))) hits.push({ r, ix });
      }
    }
    hits.sort((a, b) => a.r[a.ix.unit_id] - b.r[b.ix.unit_id]);
    const rows = hits.slice(offset, offset + limit).map(({ r, ix }) => ({
      unit_id: r[ix.unit_id], appellation: r[ix.appellation], block_id: r[ix.block_id],
      geometry_source: ix.geometry_source == null ? null : r[ix.geometry_source],
      values: Object.fromEntries(cols.map(c => [c, value(c, r[ix[c]])])) }));
    return this._envelope(rows, cols, hits.length, offset, truncated);
  }

  async _envelope(rows, cols, total, offset, truncated) {
    const keys = [...new Set(cols.flatMap(c => this.meta.column_meta[c].sources))].sort();
    const blocks = [...new Set(rows.map(r => r.block_id))].sort();
    const prov = Object.fromEntries(await Promise.all(blocks.map(async b => [b, await asset(this.env, `prov/${b}.json`)])));
    const sources = {};
    for (const k of keys) {
      const s = this.meta.sources[k] || {};
      sources[k] = { dataset: s.dataset ?? null, url: s.url ?? null, licence: s.licence ?? null, licence_status: s.licence_status ?? null, fit: s.fit ?? null,
        by_block: s.has_prov ? Object.fromEntries(blocks.map(b => [b, (prov[b] || {})[k] ?? null])) : null };
    }
    const out = { run: this.meta.about.run, audience: "public", total, offset, count: rows.length, rows,
      columns: Object.fromEntries(cols.map(c => [c, this.meta.column_meta[c]])), sources, withheld: this.meta.withheld };
    if (truncated) out.note = `only the first ${MAX_CELLS} map cells holding this appellation were read: the total covers those only`;
    return out;
  }
}

// service/area_text.py's area_summary, with its wording from meta.json (build_cells.py)
// a decile is a whole number 1 to 10, else none, as area_text.nzdep_decile and map.js nzdepDecile (review finding 15)
function nzdepDecile(d) {
  if (d == null || typeof d === "boolean" || (typeof d === "string" && !d.trim()) || !Number.isFinite(Number(d))) return null;
  d = Math.trunc(Number(d)); return d >= 1 && d <= 10 ? d : null;
}
function areaSummary(v, A) {
  const d = nzdepDecile(v.nzdep_decile);
  if (!A || (v.sa2_name == null && v.urban_rural_name == null && d == null)) return null;
  return { sa2: v.sa2_name ?? null, town: v.urban_rural_name ?? null, district: v.territorial_authority ?? null,
    nzdep_decile: d, nzdep_meaning: d == null ? null : (A.meanings[String(d)] ?? null),
    sources: d == null ? ["meshblocks"] : ["meshblocks", "nzdep"], licence: A.licence, credit: A.credit };
}

// DuckDB compares a number column with a number, and text with text; a mismatch there is an error, here no match
function cmp(f, x, v) { return typeof x === typeof v ? f(x, v) : false; }
function whole(v) {
  if (typeof v === "boolean") v = Number(v);
  const n = typeof v === "string" ? Number(v.trim()) : v;
  if (typeof n !== "number" || !Number.isFinite(n)) throw new QueryError("limit and offset must be whole numbers");
  return Math.trunc(n);
}
function value(c, v) {
  if (typeof v === "string" && (v[0] === "[" || v[0] === "{")) { try { return JSON.parse(v); } catch { return v; } }
  return v;   // WHOLE columns: JSON numbers already print 3.0 as 3
}

// ---- MCP over HTTP (stateless, JSON responses) ----
const TOOLS = [
  { name: "about", description: "What the data is, which build it comes from, the audience mode and licence notes.", inputSchema: { type: "object", properties: {} } },
  { name: "columns", description: "Columns with their kind, meaning, sources, fit-for-parcel flag, licence status and whether they are served. Optional `contains` filters by name or meaning.",
    inputSchema: { type: "object", properties: { contains: { type: ["string", "null"] } } } },
  { name: "parcel", description: "Parcels by LINZ parcel id (`unit_id`: at most one) or by appellation (for example 'Lot 2 DP 58242'; matched exactly, case and spaces included; one appellation can name many parcels, such as 'Crown Land', and the first 20 are returned with the total), with every served column and its provenance. `columns` limits the columns returned. Where the area columns are served, each parcel also has `area`: its SA2, town, district and NZDep2023 decile in plain words, with the source and licence.",
    inputSchema: { type: "object", properties: { unit_id: { type: ["integer", "null"] }, appellation: { type: ["string", "null"] }, columns: { type: ["array", "null"], items: { type: "string" } } } } },
  { name: "search", description: `Parcels in an area matching filters. \`bbox\` is [xmin, ymin, xmax, ymax] in NZTM2000 metres, required here (at most 20 km across, and at most ${MAX_CELLS} map cells of about 300 parcels: a few km in towns). \`where\` is a list of {column, op, value}; ops: =, !=, <, <=, >, >=, in, is_null, not_null, contains. Up to 500 rows per call when \`columns\` names 20 or fewer columns, else 100 (the response's count says how many came); page with \`offset\`.`,
    inputSchema: { type: "object", required: ["bbox"], properties: { bbox: { type: "array", items: { type: "number" } }, where: { type: ["array", "null"], items: { type: "object" } },
      columns: { type: ["array", "null"], items: { type: "string" } }, limit: { type: "integer", default: 100 }, offset: { type: "integer", default: 0 } } } },
];

async function callTool(svc, name, a) {
  a = a ?? {};
  if (typeof a !== "object" || Array.isArray(a)) throw new QueryError("arguments must be an object");
  if (name === "about") return svc.about();
  if (name === "columns") return svc.columns(a.contains);
  if (name === "parcel") return svc.parcel(a.unit_id, a.appellation, a.columns);
  if (name === "search") return svc.search(a.bbox, a.where, a.columns, a.limit ?? 100, a.offset ?? 0);
  return null;
}

async function rpc(env, msg) {
  const { id, method, params } = msg ?? {};
  const ok = result => ({ jsonrpc: "2.0", id, result }), err = (code, message) => ({ jsonrpc: "2.0", id: id ?? null, error: { code, message } });
  if (msg?.jsonrpc !== "2.0" || typeof method !== "string") return err(-32600, "invalid request");
  if (id === undefined) return null;   // a notification
  if (method === "initialize") return ok({ protocolVersion: params?.protocolVersion === "2025-03-26" ? "2025-03-26" : "2025-06-18",
    capabilities: { tools: {} }, serverInfo: { name: "land-query", version: "free-1" }, instructions: (await meta(env)).instructions });
  if (method === "ping") return ok({});
  if (method === "tools/list") return ok({ tools: TOOLS });
  if (method === "tools/call") {
    const svc = new Service(env, await meta(env));
    let out;
    try { out = await callTool(svc, params?.name, params?.arguments); if (out === null) return err(-32602, `unknown tool ${params?.name}`); }
    catch (e) { out = e instanceof QueryError ? { error: e.message } : (console.error(e), { error: "the service could not answer this request: try again later" }); }
    return ok({ content: [{ type: "text", text: JSON.stringify(out) }], structuredContent: out, isError: "error" in out && Object.keys(out).length === 1 });
  }
  return err(-32601, `method not found: ${method}`);
}

let META = null;
async function meta(env) { return META ??= await asset(env, "meta.json"); }

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === "/health") return new Response("ok");
    if (url.pathname !== "/mcp") return new Response("land-query: MCP at /mcp\n", { status: 404 });
    if (req.method !== "POST") return new Response("POST JSON-RPC to /mcp", { status: 405, headers: { allow: "POST" } });
    const len = Number(req.headers.get("content-length") || 0);
    if (len > MAX_BODY) return new Response("request too large", { status: 413 });
    const text = await req.text();
    if (text.length > MAX_BODY) return new Response("request too large", { status: 413 });
    let body;
    try { body = JSON.parse(text); } catch { return Response.json({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error" } }, { status: 400 }); }
    if (Array.isArray(body)) return Response.json({ jsonrpc: "2.0", id: null, error: { code: -32600, message: "batches are not supported" } }, { status: 400 });
    const out = await rpc(env, body);
    return out === null ? new Response(null, { status: 202 }) : Response.json(out);
  },
};
