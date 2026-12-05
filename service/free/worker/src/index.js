// Free land-query service (T-26; docs/proposals/2026-12-03-free-query-service.md): MCP over HTTP at /mcp, stateless,
// JSON responses, reading the static files build_cells.py writes (served by this Worker's static assets, never public
// as raw files: assets are reached only through env.ASSETS here, see wrangler.toml run_worker_first).
// Same tools and answers as service/server.py + landquery.py on the national index, with the free plan's limits:
// The free plan allows 10 ms of CPU a request, and parsing the cell files is most of it (about 4 ms a MB on the laptop):
// a request reads cells holding at most MAX_READ parcels (meta.max_read), so a search needs a bbox, a few km at most in
// towns (free-service review 5 Dec, finding 1).
const MAX_ROWS = 500, MAX_ROWS_ALL_COLUMNS = 100, MAX_CONDITIONS = 20, MAX_IN_VALUES = 1000, MAX_OFFSET = 100_000;
const MAX_BBOX_M = 20_000, WIDE_COLUMNS = 20, MAX_BODY = 64 * 1024, PARCEL_ROWS = 20;
const OPS = new Map([["=", (a, b) => a === b], ["!=", (a, b) => a !== b], ["<", (a, b) => a < b], ["<=", (a, b) => a <= b],
  [">", (a, b) => a > b], [">=", (a, b) => a >= b]]);   // a Map: "constructor" and "__proto__" are not ops (review finding 3)

class QueryError extends Error {}

async function asset(env, path, text = false) {
  const r = await env.ASSETS.fetch(new Request("https://assets.local/" + path));
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`asset ${path}: ${r.status}`);
  return text ? r.text() : r.json();
}

// build_cells.py's pack files: a JSON line {member: [offset, length]} (offsets from the byte after it), then the members'
// bytes. Static assets have no Range reads, so a pack is fetched whole (3 cells: about 1.3 MB at most on 5 Dec's data) once a request,
// and only the members asked for are decoded: each holds the bytes a file of its own held before packs (17,377 files
// on 5 Dec, against the free plan's 20,000 a deploy).
const UTF8 = new TextDecoder();
async function pack(env, path) {
  const r = await env.ASSETS.fetch(new Request("https://assets.local/" + path));
  if (r.status === 404) return null;
  if (!r.ok) throw new Error(`asset ${path}: ${r.status}`);
  const buf = new Uint8Array(await r.arrayBuffer()), nl = buf.indexOf(10);
  if (nl < 0) throw new Error(`asset ${path}: not a pack`);
  return { buf, at: nl + 1, head: JSON.parse(UTF8.decode(buf.subarray(0, nl))) };
}

// zlib.crc32, as build_cells.py's name_file
const CRC = (() => { const t = new Uint32Array(256); for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; t[n] = c >>> 0; } return t; })();
function crc32(s) { let c = 0xffffffff; for (const b of new TextEncoder().encode(s)) c = CRC[(c ^ b) & 0xff] ^ (c >>> 8); return (c ^ 0xffffffff) >>> 0; }

class Service {
  constructor(env, meta) {
    this.env = env; this.meta = meta; this.served = new Set(meta.columns); this.withheld = new Set(meta.withheld); this.all = new Set(meta.all_columns);
    // service/landquery.py's lists, written into meta.json by build_cells.py (review finding 4: one list, not a copy)
    this.notFilterable = new Set(meta.not_filterable); this.parcelOnly = new Set(meta.parcel_only); this.maxRead = meta.max_read;
    this.noteOnly = meta.note_only;   // {note column: its class column}: returned, never a condition (T-134)
    this.text = new Set(meta.text_columns); this.kinds = meta.column_kinds;
    // fail closed on a meta.json from before these lists (re-review 5 Dec): no rules would mean no limits
    for (const k of ["not_filterable", "parcel_only", "note_only", "max_read", "grid_m", "cell_pack", "idx_block", "prov_files", "text_columns", "column_kinds"])
      if (meta[k] == null) throw new Error(`meta.json lacks ${k}: rebuild it with build_cells.py`);
    this.packs = new Map();   // this request's packs, each fetched once (a Service serves one request)
  }

  // a pack's member (build_cells.write_pack): its text, or its JSON parsed; null when the pack or the member is missing
  async _member(path, name, text = false) {
    if (!this.packs.has(path)) this.packs.set(path, pack(this.env, path));
    const p = await this.packs.get(path);
    if (!p || !Object.hasOwn(p.head, name)) return null;
    const [o, n] = p.head[name], s = UTF8.decode(p.buf.subarray(p.at + o, p.at + o + n));
    return text ? s : JSON.parse(s);
  }

  _cellPack(key) { return `cells/${Math.floor(Number(key.slice(1)) / this.meta.cell_pack)}.pack`; }   // build_cells.cell_pack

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
      keys = m && Object.hasOwn(m, id) ? [m[id]] : [];
      where = [{ column: "unit_id", op: "=", value: id }];
    } else {
      const a = String(appellation);
      const m = await asset(this.env, `names/${crc32(a) % this.meta.name_files}.json`);
      where = [{ column: "appellation", op: "=", value: a }];
      if (m && Object.hasOwn(m, a)) {
        // {n: parcels with this appellation, first: [[unit_id, cell, parcels in the cell], ...] for the lowest
        // PARCEL_ROWS ids}: read those ids' cells, in id order, while the read budget lasts ('Crown Land' names
        // thousands of parcels: the total is exact, the rows may stop short and the note says so)
        const e = m[a]; let read = 0, cutoff = null; keys = [];
        for (const [u, k, n] of e.first) {
          if (keys.includes(k)) continue;
          if (keys.length && read + n > this.maxRead) { cutoff = u; break; }
          keys.push(k); read += n;
        }
        // cut short: only ids below the first unread one, so no later parcel takes a missing one's place
        if (cutoff !== null) where.push({ column: "unit_id", op: "<", value: cutoff });
        const short = cutoff !== null;
        const out = await this._search(keys, null, where, columns, PARCEL_ROWS, 0, true);
        out.total = e.n;
        if (short) out.note = `only ${out.count} of the first ${Math.min(PARCEL_ROWS, e.n)} parcels with this appellation could be read in one request (the free service's limit); the total is exact`;
        return this._withArea(out);
      }
      keys = [];
    }
    return this._withArea(await this._search(keys, null, where, columns, PARCEL_ROWS, 0, true));
  }

  async _withArea(out) {
    // the parcel's area in plain words, with its credit (T-132), as service/area_text.py's area_summary; with the area
    // stats (T-139), its SA2's jobs and new dwellings from area_stats/<code % files>.json (build_cells.py)
    const S = this.meta.area_stats;
    for (const r of out.rows) {
      const rec = S ? await this._sa2Stats(r.values.sa2_2023) : null;
      const a = areaSummary(r.values, this.meta.area, S, rec); if (a) r.area = a;
    }
    return out;
  }

  async _sa2Stats(code) {
    if (code == null || !/^\d+$/.test(String(code))) return null;
    const S = this.meta.area_stats, k = Number(code) % S.files;
    if (!this._statsFiles) this._statsFiles = new Map();
    if (!this._statsFiles.has(k)) this._statsFiles.set(k, asset(this.env, `area_stats/${k}.json`));
    const part = await this._statsFiles.get(k);
    return part && Object.prototype.hasOwnProperty.call(part, String(code)) ? part[String(code)] : null;
  }

  async search(bbox, where, columns, limit = 100, offset = 0) {
    if (bbox == null) throw new QueryError("this free service needs a bbox for a search (at most a few km across in towns); "
      + "for country-wide questions use the national index download");
    if (!Array.isArray(bbox) || bbox.length !== 4) throw new QueryError("bbox is [xmin, ymin, xmax, ymax] in NZTM2000 metres");
    if (bbox.some(v => typeof v !== "number")) throw new QueryError("bbox values must be numbers");
    const [x0, y0, x1, y1] = bbox;
    if (!bbox.every(Number.isFinite) || x1 < x0 || y1 < y0) throw new QueryError("bbox must be finite, with xmin <= xmax and ymin <= ymax");
    if (x1 - x0 > MAX_BBOX_M || y1 - y0 > MAX_BBOX_M) throw new QueryError(`bbox at most ${MAX_BBOX_M / 1000} km across`);
    // far outside New Zealand (NZTM is a few million metres): no parcels, and no endless loop over squares (re-review)
    const far = [x0, y0, x1, y1].some(v => Math.abs(v) > 1e8);
    // the cells whose parcels' box meets the bbox, from the grid squares it touches (member <gx>_<gy> of pack
    // idx/<gx // idx_block>_<gy // idx_block>.pack: [key, parcels, xmin, ymin, xmax, ymax] of each cell meeting that
    // square; only those squares are parsed, where one index of every cell took 14 ms: review finding 1)
    const G = this.meta.grid_m, B = this.meta.idx_block, tiles = [];
    if (!far) for (let gx = Math.floor(x0 / G); gx <= Math.floor(x1 / G); gx++)
      for (let gy = Math.floor(y0 / G); gy <= Math.floor(y1 / G); gy++) tiles.push([`idx/${Math.floor(gx / B)}_${Math.floor(gy / B)}.pack`, `${gx}_${gy}`]);
    const seen = new Map();
    for (const t of await Promise.all(tiles.map(([p, m]) => this._member(p, m))))
      for (const [k, n, a, b, c, d] of t || []) if (c >= x0 && a <= x1 && d >= y0 && b <= y1) seen.set(k, n);
    const keys = [...seen.keys()].sort(), read = [...seen.values()].reduce((a, b) => a + b, 0);
    return this._search(keys, [x0, y0, x1, y1], where, columns, limit, offset, false, read);
  }

  // as landquery.py's _columns, messages included (review finding 5)
  _columns(columns, parcel) {
    if (columns == null || (Array.isArray(columns) && !columns.length)) return this.meta.columns.filter(c => parcel || !this.parcelOnly.has(c));
    if (!Array.isArray(columns) || columns.some(c => typeof c !== "string")) throw new QueryError("columns is a list of column names");
    const bad = columns.filter(c => !this.all.has(c));
    if (bad.length) throw new QueryError(`unknown columns: ${pyList(bad)}`);
    const held = columns.filter(c => this.withheld.has(c));
    if (held.length) throw new QueryError(`withheld in public mode: [${held.map(c => `(${pyStr(c)}, ${pyStr(this.meta.why[c])})`).join(", ")}]`);
    const only = columns.filter(c => this.parcelOnly.has(c));
    if (only.length && !parcel) throw new QueryError(`shown with one parcel at a time (the parcel tool), never in a search: ${pyList(only)}`);
    return [...columns];
  }

  _condition(cond) {
    if (cond === null || typeof cond !== "object" || Array.isArray(cond)) throw new QueryError("each condition is an object: {column, op, value}");
    const c = cond.column, op = Object.hasOwn(cond, "op") ? cond.op : "=", v = cond.value;   // op: null is refused, as in Python
    if (typeof op !== "string") throw new QueryError("op is a string such as '=' or 'in'");
    if (typeof c !== "string") throw new QueryError("column is a column name (see the columns tool)");
    if (v !== null && typeof v === "object" && op !== "in") throw new QueryError(`op '${op}' takes a single value`);
    if (v == null && !["is_null", "not_null"].includes(op)) throw new QueryError(`op '${op}' needs a value; for empty values use is_null or not_null`);
    if (typeof v === "number" && !Number.isFinite(v)) throw new QueryError("values must be finite numbers");
    if (OPS.has(op) || op === "in") {   // as landquery.py: a value of another kind is refused, never silently unmatched
      const k = Object.hasOwn(this.kinds, c) ? this.kinds[c] : null;
      for (const w of op === "in" && Array.isArray(v) ? v : [v])
        if (w != null && k != null && kindOf(w) !== k) throw new QueryError(`${c} holds ${k} values: compare it with ${k}, not ${kindOf(w)}`);
    }
    if (!this.all.has(c)) throw new QueryError(`unknown column ${pyStr(c)}`);
    if (this.withheld.has(c)) throw new QueryError(`${c} is withheld in public mode, so it cannot be filtered on (${this.meta.why[c]})`);
    if (this.notFilterable.has(c)) throw new QueryError(`${c} is shown with each parcel but cannot be a search condition: it describes the neighbourhood, and searching by it would list addresses by deprivation`);
    if (Object.hasOwn(this.noteOnly, c)) throw new QueryError(`${c} is a note to read with each parcel, not a search condition: filter on ${this.noteOnly[c]}`);
    const i = c;   // resolved against a cell's own column list later
    if (OPS.has(op)) { const f = OPS.get(op); return { c: i, test: x => x != null && cmp(f, x, v) }; }
    if (op === "in") {
      if (!Array.isArray(v) || !v.length || v.length > 1000) throw new QueryError("'in' takes a list of 1 to 1000 values");
      // one set lookup a row, not one comparison a value (review finding 6); typeof keeps 1 and "1" apart, as cmp does
      const set = new Set(v.filter(w => w != null).map(w => typeof w + ":" + w));
      return { c: i, test: x => x != null && set.has(typeof x + ":" + x) };
    }
    if (op === "is_null") return { c: i, test: x => x == null };
    if (op === "not_null") return { c: i, test: x => x != null };
    if (op === "contains") {   // text columns only: a number's text differs between DuckDB (3.0) and JavaScript (3)
      if (!this.text.has(c)) throw new QueryError(`op 'contains' is for text columns; ${c} is not text`);
      const n = String(v).toLowerCase(); return { c: i, test: x => x != null && String(x).toLowerCase().includes(n) };
    }
    // landquery.py's message (it lists has_class, an overlay op the national index has no column for)
    throw new QueryError(`unknown op ${pyStr(op)}; use one of ${pyList([...[...OPS.keys()].sort(), "in", "is_null", "not_null", "contains", "has_class"])}`);
  }

  async _search(keys, box, where, columns, limit, offset, parcel, read = 0) {
    const cols = this._columns(columns, parcel);
    where = where ?? [];
    if (!Array.isArray(where) || where.length > MAX_CONDITIONS) throw new QueryError(`where is a list of at most ${MAX_CONDITIONS} conditions`);
    if (where.reduce((n, c) => n + (c && c.op === "in" && Array.isArray(c.value) ? c.value.length : 0), 0) > MAX_IN_VALUES)
      throw new QueryError(`at most ${MAX_IN_VALUES} values across all 'in' conditions`);
    const conds = where.map(c => this._condition(c));
    limit = whole(limit); offset = whole(offset);
    const cap = Array.isArray(columns) && columns.length && cols.length <= WIDE_COLUMNS ? MAX_ROWS : MAX_ROWS_ALL_COLUMNS;
    limit = Math.max(1, Math.min(limit, cap));
    if (!(offset >= 0 && offset <= MAX_OFFSET)) throw new QueryError(`offset must be between 0 and ${MAX_OFFSET}`);
    // after the request's own checks, so its errors are landquery.py's whatever the area
    if (read > this.maxRead) throw new QueryError(`this area holds too many parcels for the free service (about ${read}; at most ${this.maxRead} can be read in one request): use a smaller bbox`);
    // cells are text (build_cells.write_cell): the columns, then "xmin ymin xmax ymax unit_id<TAB>row" a parcel. The box
    // and any unit_id condition are tested on the prefix; only a parcel that passes has its row parsed (re-review 5 Dec)
    const idConds = conds.filter(k => k.c === "unit_id"), otherConds = conds.filter(k => k.c !== "unit_id");
    const hits = [];
    for (const text of await Promise.all(keys.map(k => this._member(this._cellPack(k), k, true)))) {
      if (!text) continue;
      let at = text.indexOf("\n");
      const ix = Object.fromEntries(JSON.parse(text.slice(0, at)).map((c, j) => [c, j]));
      while (at < text.length - 1) {
        const end = text.indexOf("\n", at + 1), line = text.slice(at + 1, end < 0 ? text.length : end);
        at = end < 0 ? text.length : end;
        const tab = line.indexOf("\t"), p = line.slice(0, tab).split(" ");
        if (box && !(+p[2] >= box[0] && +p[0] <= box[2] && +p[3] >= box[1] && +p[1] <= box[3])) continue;
        const uid = +p[4];
        if (!idConds.every(k => k.test(uid))) continue;
        const r = JSON.parse(line.slice(tab + 1));
        if (otherConds.every(k => k.test(r[ix[k.c]]))) hits.push({ r, ix });
      }
    }
    hits.sort((a, b) => a.r[a.ix.unit_id] - b.r[b.ix.unit_id]);
    const rows = hits.slice(offset, offset + limit).map(({ r, ix }) => ({
      unit_id: r[ix.unit_id], appellation: r[ix.appellation], block_id: r[ix.block_id],
      geometry_source: ix.geometry_source == null ? null : r[ix.geometry_source],
      values: Object.fromEntries(cols.map(c => [c, value(c, r[ix[c]])])) }));
    return this._envelope(rows, cols, hits.length, offset);
  }

  async _envelope(rows, cols, total, offset) {
    const keys = [...new Set(cols.flatMap(c => this.meta.column_meta[c].sources))].sort();
    const blocks = [...new Set(rows.map(r => r.block_id))].sort();
    const prov = Object.fromEntries(await Promise.all(blocks.map(async b => [b, await this._member(`prov/${crc32(String(b)) % this.meta.prov_files}.pack`, b)])));
    const sources = {};
    for (const k of keys) {
      const s = this.meta.sources[k] || {};
      sources[k] = { dataset: s.dataset ?? null, url: s.url ?? null, licence: s.licence ?? null, licence_status: s.licence_status ?? null, fit: s.fit ?? null,
        by_block: s.has_prov ? Object.fromEntries(blocks.map(b => [b, (prov[b] || {})[k] ?? null])) : null };
    }
    const out = { run: this.meta.about.run, audience: "public", total, offset, count: rows.length, rows,
      columns: Object.fromEntries(cols.map(c => [c, this.meta.column_meta[c]])), sources, withheld: this.meta.withheld };
    return out;
  }
}

// service/area_text.py's area_summary, with its wording from meta.json (build_cells.py)
// a decile is a whole number 1 to 10, else none, as area_text.nzdep_decile and map.js nzdepDecile (review finding 15)
function nzdepDecile(d) {
  if (d == null || typeof d === "boolean" || (typeof d === "string" && !d.trim()) || !Number.isFinite(Number(d))) return null;
  d = Math.trunc(Number(d)); return d >= 1 && d <= 10 ? d : null;
}
function kindOf(v) { return typeof v === "boolean" ? "boolean" : typeof v === "number" ? "number" : typeof v === "string" ? "text" : "other"; }

// Python's repr of a string and a list of strings, for messages the same as landquery.py's
function pyStr(s) { s = String(s); return s.includes("'") && !s.includes('"') ? `"${s}"` : `'${s.replace(/\\/g, "\\\\").replace(/'/g, "\\'")}'`; }
function pyList(a) { return `[${a.map(pyStr).join(", ")}]`; }

// S: meta.area_stats (T-139), rec: the parcel's SA2 record from its file, as area_text.area_summary's stats
function areaSummary(v, A, S, rec) {
  const d = nzdepDecile(v.nzdep_decile);
  if (!A || (v.sa2_name == null && v.urban_rural_name == null && d == null)) return null;
  const out = { sa2: v.sa2_name ?? null, town: v.urban_rural_name ?? null, district: v.territorial_authority ?? null,
    nzdep_decile: d, nzdep_meaning: d == null ? null : (A.meanings[String(d)] ?? null),
    sources: d == null ? ["meshblocks"] : ["meshblocks", "nzdep"], licence: A.licence, credit: A.credit };
  if (S) {
    out.jobs = (rec && rec.jobs) || null; out.new_dwellings = (rec && rec.new_dwellings) || null;
    const shown = [["business", out.jobs], ["dwellings", out.new_dwellings]].filter(([, f]) => f).map(([k]) => k);
    out.sources = out.sources.concat(shown);
    out.stats_credits = Object.fromEntries(shown.map(k => [k, S.credits[k]]));
  }
  return out;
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
  return v;   // whole-number columns: JSON numbers already print 3.0 as 3
}

// ---- MCP over HTTP (stateless, JSON responses) ----
const TOOLS = [
  { name: "about", description: "What the data is, which build it comes from, the audience mode and licence notes.", inputSchema: { type: "object", properties: {} } },
  { name: "columns", description: "Columns with their kind, meaning, sources, fit-for-parcel flag, licence status and whether they are served. Optional `contains` filters by name or meaning.",
    inputSchema: { type: "object", properties: { contains: { type: ["string", "null"] } } } },
  { name: "parcel", description: "Parcels by LINZ parcel id (`unit_id`: at most one) or by appellation (for example 'Lot 2 DP 58242'; matched exactly, case and spaces included; one appellation can name many parcels, such as 'Crown Land', and the first 20 are returned with the total), with every served column and its provenance. `columns` limits the columns returned. Where the area columns are served, each parcel also has `area`: its SA2, town, district and NZDep2023 decile in plain words, with the source and licence; and, where prepared with them, the SA2's jobs and top industries (Stats NZ business demography, February) and new dwellings consented (last 12 months and the 12 before), each with its period and its credit once.",
    inputSchema: { type: "object", properties: { unit_id: { type: ["integer", "null"] }, appellation: { type: ["string", "null"] }, columns: { type: ["array", "null"], items: { type: "string" } } } } },
  { name: "search", description: `Parcels in an area matching filters. \`bbox\` is [xmin, ymin, xmax, ymax] in NZTM2000 metres, required here (at most 20 km across, and holding at most about 1,400 parcels: a few hundred metres in city centres, a few km in towns). The NZDep2023 decile is shown by the parcel tool only, and neither it nor the meshblock code can be a condition. \`where\` is a list of {column, op, value}; ops: =, !=, <, <=, >, >=, in, is_null, not_null, contains. Up to 500 rows per call when \`columns\` names 20 or fewer columns, else 100 (the response's count says how many came); page with \`offset\`.`,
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
  if (msg === null || typeof msg !== "object") return { jsonrpc: "2.0", id: null, error: { code: -32600, message: "invalid request" } };
  const { id, method, params } = msg;
  const ok = result => ({ jsonrpc: "2.0", id, result }), err = (code, message) => ({ jsonrpc: "2.0", id: id ?? null, error: { code, message } });
  if (msg?.jsonrpc !== "2.0" || typeof method !== "string") return err(-32600, "invalid request");
  if (id === undefined) return null;   // a notification
  if (method === "initialize") return ok({ protocolVersion: params?.protocolVersion === "2025-03-26" ? "2025-03-26" : "2025-06-18",
    capabilities: { tools: {} }, serverInfo: { name: "land-query", version: "free-1" }, instructions: (await meta(env)).instructions });
  if (method === "ping") return ok({});
  if (method === "tools/list") return ok({ tools: TOOLS });
  if (method === "tools/call") {
    if (params === null || typeof params !== "object" || Array.isArray(params)) return err(-32602, "params must be an object");
    let out;
    try { out = await callTool(new Service(env, await meta(env)), params.name, params.arguments); if (out === null) return err(-32602, `unknown tool ${params.name}`); }
    catch (e) { out = e instanceof QueryError ? { error: e.message } : (console.error(e), { error: "the service could not answer this request: try again later" }); }
    // the answer serialised once and placed twice (text content and structuredContent): serialising a 100-row answer
    // twice took a third of a request's CPU (measured 5 Dec)
    const s = JSON.stringify(out), isError = "error" in out && Object.keys(out).length === 1;
    return { raw: `{"jsonrpc":"2.0","id":${JSON.stringify(id ?? null)},"result":{"content":[{"type":"text","text":${JSON.stringify(s)}}],"structuredContent":${s},"isError":${isError}}}` };
  }
  return err(-32601, `method not found: ${method}`);
}

let META = null;
async function meta(env) {
  if (!META) { META = await asset(env, "meta.json"); if (!META) throw new Error("meta.json missing"); }
  return META;
}

// the body, read up to MAX_BODY bytes and no further (a chunked request has no content-length: review finding 7)
async function body(req) {
  if (Number(req.headers.get("content-length") || 0) > MAX_BODY) return null;
  if (!req.body) return "";
  const reader = req.body.getReader(), parts = []; let n = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    n += value.byteLength;
    if (n > MAX_BODY) { await reader.cancel(); return null; }
    parts.push(value);
  }
  const all = new Uint8Array(n); let o = 0;
  for (const p of parts) { all.set(p, o); o += p.byteLength; }
  return new TextDecoder().decode(all);
}

// GET /: what this is, the credit, the notice (owner's rule: plain notices where reliance matters), the terms and a
// contact. The same text as service/free/server_text.py's HOME, which the hosted service answers (test_area_worker.py checks)
const HOME = `land-query: New Zealand land parcel facts from public data, as an MCP server (streamable HTTP, JSON) at /mcp.
Tools: about, columns, parcel, search. The about tool lists every source, its licence and the credit it asks for.

Notice: information only, not advice. Derived and modelled values are estimates from public data; check against the
sources (and with the council) before relying on them. Provided as is, without warranty of any kind.
Terms of use: https://landquery.sidnetski.com/terms.html
Contains LINZ data (CC BY 4.0), Stats NZ data (CC BY 4.0), the NZDep2023 index (Otago, CC BY 4.0), and council
zoning, hazard, tsunami zone and liquefaction data (CC BY 4.0; Wairarapa's tsunami zones CC BY 3.0 NZ; each credit in
about); DOC public conservation land and DOC tracks (CC BY 4.0, Department of Conservation); OpenStreetMap-derived
walking distances under the ODbL.
Contact and source code: https://github.com/sidnetski-org/land-query (issues).
`;

export default {
  async fetch(req, env) {
    try { return await handle(req, env); }
    catch (e) {   // never Cloudflare's error page: a JSON-RPC error for /mcp, plain text elsewhere (review, low)
      console.error(e);
      return new URL(req.url).pathname === "/mcp"
        ? Response.json({ jsonrpc: "2.0", id: null, error: { code: -32603, message: "the service could not answer this request: try again later" } }, { status: 500 })
        : new Response("the service could not answer this request: try again later\n", { status: 500 });
    }
  },
};

async function handle(req, env) {
  const url = new URL(req.url);
  // the deploy's id (deploy.sh: wrangler deploy --var DEPLOY_ID:...), so deploy.sh waits for the new version to answer
  // before its live check: on 5 Dec the old version still answered for minutes after deploying (31 false differences)
  if (url.pathname === "/health") return new Response("ok", { headers: { "x-landquery-deploy": env.DEPLOY_ID || "none", "cache-control": "no-store" } });
  if (url.pathname === "/" && (req.method === "GET" || req.method === "HEAD")) return new Response(HOME, { headers: { "content-type": "text/plain; charset=utf-8" } });
  if (url.pathname !== "/mcp") return new Response("land-query: MCP at /mcp\n", { status: 404 });
  if (req.method === "GET" && !(req.headers.get("accept") || "").includes("text/event-stream"))   // a browser: what this is
    return new Response(HOME, { headers: { "content-type": "text/plain; charset=utf-8" } });
  if (req.method !== "POST") return new Response("POST JSON-RPC to /mcp (no event stream)", { status: 405, headers: { allow: "POST" } });
  const text = await body(req);
  if (text === null) return new Response("request too large", { status: 413 });
  let body_;
  try { body_ = JSON.parse(text); } catch { return Response.json({ jsonrpc: "2.0", id: null, error: { code: -32700, message: "parse error" } }, { status: 400 }); }
  if (Array.isArray(body_)) return Response.json({ jsonrpc: "2.0", id: null, error: { code: -32600, message: "batches are not supported" } }, { status: 400 });
  const out = await rpc(env, body_);
  if (out === null) return new Response(null, { status: 202 });
  return out.raw ? new Response(out.raw, { headers: { "content-type": "application/json" } }) : Response.json(out);
}
