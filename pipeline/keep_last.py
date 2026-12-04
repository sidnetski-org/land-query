"""Keep last month's areas for a source whose new read fails or looks wrong (T-134 follow-up, 4 Dec 2026).

The monthly refetch of council hazard layers (tsunami.py, hazards.py) reads each source afresh. A source that fails,
yields no areas, holds a value it should not, or shrinks suspiciously (under SHRINK of last month's areas, by count or
by total area) must not silently drop its zones: its previous areas are kept, and its record says it is stale, since
when and why, and the date its areas were read ("as of"), which the map and service text then state.
A source with no previous areas fails as before: its districts are empty, never "outside".

Used per source:
    reason = shrunk(new_geoms, prev_geoms)          # None, or why the new read is not trusted
    rec = kept(current_meta, prev_meta, reason, now) # the record for a kept source, or None if nothing to keep
"""
import hashlib, json, os

SHRINK = 0.5   # a new read under half of last month's areas (count or total area) is not trusted


def total_area(geoms):
    return float(sum(g.area for g in geoms if g is not None))


def shrunk(new, prev, limit=SHRINK):
    """Why a new read of a source is not trusted against last month's, or None. new, prev: lists of geometries."""
    if not new: return "no areas read"
    if not prev: return None
    if len(new) < limit * len(prev):
        return f"shrunk to {len(new)} areas from {len(prev)} last time (under {limit:.0%})"
    a, b = total_area(new), total_area(prev)
    if b > 0 and a < limit * b:
        return f"shrunk to {a:,.0f} m2 of area from {b:,.0f} m2 last time (under {limit:.0%})"
    return None


def kept(current, prev_meta, reason, now, count_key):
    """The record of a source kept from last month, or None where there is nothing to keep. current: this run's
    description of the source (its configuration); prev_meta: last month's record (may itself be stale); reason: why
    the new read was not used; count_key: the record's field holding the number of areas."""
    if not prev_meta or prev_meta.get("failed") or not prev_meta.get(count_key) or not prev_meta.get("fetched"): return None
    was = prev_meta.get("stale") or {}
    rec = dict(current, **{k: prev_meta[k] for k in prev_meta if k not in current and k != "stale"})
    rec["fetched"] = prev_meta["fetched"]          # the areas are as of then
    rec["stale"] = dict(since=was.get("since") or now, last_tried=now, reason=str(reason)[:300])
    return rec


def as_of_text(rec):
    """Words for the map and service on a kept source; '' for a source read this time."""
    s = rec.get("stale")
    if not s: return ""
    return (f"as of {rec['fetched'][:10]}: the source could not be read correctly since {s['since'][:10]} "
            f"(last tried {s['last_tried'][:10]}), so the areas read on {rec['fetched'][:10]} are kept")


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def placed_record(index, parcel_file, meta, parcels):
    """What build.json says about a parcel file (tsunami.py, liquefaction.py; 5 Dec), so a reader can refuse a stale one
    (prepare_national.py): the index build it was placed on (index_built, index_commit from provenance.json beside
    index.parquet, as areas.json names them), its rows and sha256, and when each source it used was fetched (as
    zones.json or areas.json records it then). parcel_file: the file as written (its temporary name, before it moves)."""
    pf = os.path.join(os.path.dirname(os.path.abspath(index)), "provenance.json")
    iprov = json.load(open(pf)) if os.path.exists(pf) else {}
    return dict(index=os.path.abspath(index), index_built=iprov.get("built"), index_commit=iprov.get("commit"),
                parcels=int(parcels), sha256=file_sha256(parcel_file),
                sources={k: m.get("fetched") for k, m in meta.items() if not m.get("failed")})


def replace_together(pairs):
    """Write several files so a reader never sees a half-written one: each is written to a temporary name by its
    writer, then all are moved into place. pairs: [(final_path, writer(tmp_path))]."""
    tmps = []
    try:
        for path, write in pairs:
            tmp = path + ".tmp"; tmps.append((tmp, path)); write(tmp)
    except BaseException:
        for tmp, _ in tmps:
            if os.path.exists(tmp): os.remove(tmp)
        raise
    for tmp, path in tmps: os.replace(tmp, path)
