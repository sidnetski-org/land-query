"""Tests for the map build (site/build_map.py) that need no network. Run: python3 site/test_site.py"""
import importlib.util, os, sys, tempfile, time
# These tests never read the caller's LQ_* (publish_full.sh runs them with LQ_TRACKS, LQ_AREA_STATS, ... exported, and
# build_map.py reads them at import): on 5 Dec two publishes stopped on tests that saw a real layer's file (area stats,
# then DOC tracks). Cleared before anything is imported; each test sets what it needs.
for _k in [k for k in os.environ if k.startswith("LQ_")]: del os.environ[_k]
from shapely.geometry import box
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = [sys.argv[0], "/nonexistent"]
spec = importlib.util.spec_from_file_location("build_map", os.path.join(HERE, "build_map.py"))
B = importlib.util.module_from_spec(spec); spec.loader.exec_module(B)
sys.path.insert(0, HERE)
from test_popup import *   # the panel's area block (T-132 step 2b): node only, also runnable on its own
import test_walk_refresh as _walk_refresh   # the monthly walking refresh (T-135), also runnable on its own
globals().update({n: f for n, f in vars(_walk_refresh).items() if n.startswith("test_")})


def test_only_the_sea_part_of_a_part_water_parcel_is_drawn_as_water():
    land = [box(0, 0, 100, 100)]
    geoms = {1: box(50, 0, 150, 100), 2: box(90, 10, 110, 20), 3: box(300, 300, 310, 310)}   # 2 and 3 reach past the outline
    P = {1: {}, 2: {}, 3: {}}
    out = B.sea_parts(P, geoms, {1: 50.0, 2: 0, 3: None}, land)
    assert len(out) == 1 and abs(out[0].area - 5000) < 1 and out[0].bounds[0] == 100   # half of parcel 1; nothing for 2 (measured 0) or 3 (unknown)


def test_area_and_walking_columns_join_the_national_rows_without_adding_or_losing_any():
    import duckdb, pandas as pd
    d = tempfile.mkdtemp(); nf, af, wf = (os.path.join(d, n + ".parquet") for n in ("i", "a", "w"))
    pd.DataFrame(dict(parcel_id=[1, 2, 3], area_m2=[10.0, 20.0, 30.0])).to_parquet(nf)
    pd.DataFrame(dict(parcel_id=[1, 2], nzdep_decile=[3, 9], sa2_name=["A", "B"], urban_rural_name=["X", "Y"])).to_parquet(af)
    w = {c: [None, None] for c in B.WALK_COLS}; w["walk_school_m"] = [810.0, None]; w["walk_school_name"] = ["Kura", None]
    pd.DataFrame(dict(parcel_id=[1, 3], **w)).to_parquet(wf)
    rows = duckdb.sql(f"SELECT parcel_id, nzdep_decile, walk_school_m, walk_school_name FROM {B.national_source(nf, [(af, B.AREA_COLS), (wf, B.WALK_COLS)])} ORDER BY parcel_id").fetchall()
    assert rows == [(1, 3, 810.0, "Kura"), (2, 9, None, None), (3, None, None, None)], rows
    assert B.national_source(nf, []) == f"'{nf}'"


def test_walking_measures_and_their_notes_come_from_the_walking_file():
    walk = [k for k in B.MKEYS if k.startswith("walk_")]
    assert len(walk) == 6 and set(walk) <= set(B.WALK_COLS)
    assert all(n in B.WALK_COLS for k in walk for n in B.NOTES.get(k, []))
    assert all(k in B.FIXED for k in walk)


def test_tsunami_zones_join_the_national_rows_and_draw_in_their_own_colours():
    import duckdb, pandas as pd
    d = tempfile.mkdtemp(); nf, tf = os.path.join(d, "i.parquet"), os.path.join(d, "t.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2, 3], area_m2=[10.0, 20.0, 30.0])).to_parquet(nf)
    pd.DataFrame(dict(parcel_id=[1, 2], tsunami_zone=["Red", "Outside"], tsunami_zone_pct=[40.0, 0.0], tsunami_zone_note=["n", "n"])).to_parquet(tf)
    rows = duckdb.sql(f"SELECT parcel_id, tsunami_zone, tsunami_zone_pct FROM {B.national_source(nf, [(tf, B.TSUNAMI_COLS)])} ORDER BY parcel_id").fetchall()
    assert rows == [(1, "Red", 40.0), (2, "Outside", 0.0), (3, None, None)], rows   # a district without open zones stays empty
    assert {"tsunami_zone", "tsunami_zone_pct"} <= set(B.MKEYS) and B.NOTES["tsunami_zone"] == ["tsunami_zone_note"]
    assert len(B.CAT_PAL["tsunami_zone"]) == len(B.CATS["tsunami_zone"]) <= 8   # the page's shader holds 8 colours
    assert "tsunami" in B.CAT_NONE["tsunami_zone"] and "zoning" in B.CAT_NONE["zone_class"]   # the grey key says what is missing
    import sys; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline")); import tsunami
    assert B.CATS["tsunami_zone"] == tsunami.ORDER + [tsunami.NONE]   # the map's classes are the pipeline's, in order


def test_liquefaction_classes_join_the_national_rows_as_a_hazards_measure_in_their_own_colours():
    """T-134: liq_class and liq_pct come from LQ_LIQUEFACTION's parquet as tsunami's do; the classes are the pipeline's,
    in its order, with Outside last; no class is drawn green (council screening, never a "safe" colour)."""
    import duckdb, pandas as pd, sys
    d = tempfile.mkdtemp(); nf, lf = os.path.join(d, "i.parquet"), os.path.join(d, "l.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2, 3], area_m2=[10.0, 20.0, 30.0])).to_parquet(nf)
    pd.DataFrame(dict(parcel_id=[1, 2], liq_class=["Possible", "Outside"], liq_pct=[80.0, 0.0], liq_note=["n", "n"])).to_parquet(lf)
    rows = duckdb.sql(f"SELECT parcel_id, liq_class, liq_pct FROM {B.national_source(nf, [(lf, B.LIQ_COLS)])} ORDER BY parcel_id").fetchall()
    assert rows == [(1, "Possible", 80.0), (2, "Outside", 0.0), (3, None, None)], rows   # not assessed stays empty
    m = {k: (label, group, scale) for k, label, _, group, scale in B.MEASURES}
    assert m["liq_class"][1:] == ("Hazards", "cat") and m["liq_pct"][1:] == ("Hazards", "lin") and "not site-specific" in m["liq_class"][0]
    assert B.NOTES["liq_class"] == ["liq_note"] and B.FIXED["liq_pct"] == (0, 100)
    sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import liquefaction
    assert B.CATS["liq_class"] == liquefaction.ORDER + [liquefaction.NONE]
    pal = B.CAT_PAL["liq_class"]; assert len(pal) == len(B.CATS["liq_class"]) <= 8   # the page's shader holds 8 colours
    for c in pal:   # no green: green above both red and blue by a margin
        r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5)); assert not (g > r + 20 and g > b + 20), c
    assert pal[-1] == B.CAT_PAL["tsunami_zone"][-1]   # Outside: the same neutral slate as tsunami
    # Undetermined (Auckland, T-134): its own key, last before Outside, a neutral grey of its own (neither a warm
    # "damage possible" colour nor the blue-greys of Unlikely and Very low), named in the measure's label
    u = B.CATS["liq_class"].index("Undetermined"); assert u == len(B.CATS["liq_class"]) - 2
    r, g, b = (int(pal[u][i:i + 2], 16) for i in (1, 3, 5)); assert max(r, g, b) - min(r, g, b) <= 24 and r >= b, pal[u]
    assert len(set(pal)) == len(pal) and "Undetermined" in m["liq_class"][0]
    assert "Not assessed" in B.CAT_NONE["liq_class"]
    src = open(os.path.join(HERE, "build_map.py")).read()
    assert "(LIQUEFACTION, LIQ_COLS)" in src and "if NATIONAL and f]" in src and "TSUNAMI_COLS + LIQ_COLS" in src   # joined and checked


def test_a_liquefaction_file_naming_a_parcel_twice_stops_the_build():
    import pandas as pd
    d = tempfile.mkdtemp(); nf, lf = os.path.join(d, "index.parquet"), os.path.join(d, "parcel_liquefaction.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2])).to_parquet(nf)
    pd.DataFrame(dict(parcel_id=[1, 1], liq_class=["Possible", "Unlikely"], liq_pct=[1.0, 1.0], liq_note=["n", "n"])).to_parquet(lf)
    try: B.check_joins(nf, [(lf, B.LIQ_COLS)]); assert False
    except SystemExit as e: assert "more than once" in str(e)


def test_the_map_page_credits_every_enabled_liquefaction_council():
    page = open(os.path.join(HERE, "map.html"), encoding="utf-8").read()
    sources = page[page.index('id="sources"'):page.index("</section>", page.index('id="sources"'))]
    footer = page[page.index("<footer"):page.index("</footer>")]
    assert "not site-specific" in sources
    import sys; sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import liquefaction
    on = [s["credit"] for s in liquefaction.SOURCES if s["enabled"]]   # the same words in each parcel's note
    assert "Contains data from Tasman District Council, licensed under CC BY 4.0" in on
    assert "Contains data from Christchurch City Council, licensed under CC BY 4.0" in on
    assert "Contains data from Auckland Council, licensed under CC BY 4.0" in on
    for credit in on: assert credit in sources and credit in footer, credit


def area_stats_dir(d, names=None):
    """pipeline/area_stats.py's files for the stand-in ladder of pipeline/test_area_stats.py, in d/stats."""
    sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import test_area_stats as TS, area_stats as AS
    mb = os.path.join(d, "mb"); os.makedirs(mb, exist_ok=True); m = TS.mbs()
    if names: m["sa2_name"] = m.sa2_2023.map(names).fillna(m.sa2_name)
    m.to_parquet(os.path.join(mb, "meshblocks.parquet"))
    AS.build(mb, TS.write(d, "geographic-units-t.csv", TS.business_rows()),
             TS.write(d, "New dwellings consented by 2023 statistical area 2 (Monthly).csv", TS.dwelling_rows()), os.path.join(d, "stats"))
    return os.path.join(d, "stats")


def with_build_env(**kw):
    """Set build_map's module settings for a test; returns a function that puts them back."""
    old = {k: getattr(B, k) for k in kw}
    for k, v in kw.items(): setattr(B, k, v)
    return lambda: [setattr(B, k, v) for k, v in old.items()]


def test_the_sa2_jobs_and_dwellings_lines_go_to_one_file_with_each_credit_once():
    """T-139: LQ_AREA_STATS gives data/area_sa2.json, {sa2: {name: [jobs, dwellings]}, credits: [jobs, dwellings]},
    the lines pipeline/area_stats.py writes; meta.json names it; nothing is drawn (no colour layer)."""
    import json
    sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import area_stats as AS
    d = tempfile.mkdtemp(); st = area_stats_dir(d); out = os.path.join(d, "site"); os.makedirs(os.path.join(out, "data"))
    undo = with_build_env(NATIONAL="x", AREAS="x", AREA_STATS=st, OUT=out)
    try: name = B.area_stats_file()
    finally: undo()
    assert name == "area_sa2.json"
    f = json.load(open(os.path.join(out, "data", name)))
    df, meta = AS.load(st)
    alpha = df[(df.level == "sa2") & (df.code == "100100")].iloc[0].to_dict()
    assert f["sa2"]["Alpha"] == [AS.jobs_text(alpha), AS.dwellings_text(alpha)] and "Inlet Epsilon" not in f["sa2"]
    assert f["credits"] == [meta["credits"]["business"], meta["credits"]["dwellings"]]
    assert not any("employ" in k or "dw_" in k for k in B.MKEYS)   # not a colour measure
    undo = with_build_env(NATIONAL=None, AREAS="x", AREA_STATS=st, OUT=out)
    try: assert B.area_stats_file() is None      # the councils' own builds have no SA2 names to look up
    finally: undo()


def test_two_sa2s_of_one_name_or_stale_stats_files_stop_the_map_build():
    import pandas as pd
    d = tempfile.mkdtemp(); st = area_stats_dir(d, names={"100200": "Alpha"}); out = os.path.join(d, "site"); os.makedirs(os.path.join(out, "data"))
    undo = with_build_env(NATIONAL="x", AREAS="x", AREA_STATS=st, OUT=out)
    try:
        try: B.area_stats_file(); assert False, "two SA2s of one name must stop the build"
        except SystemExit as e: assert "appear twice" in str(e) and "Alpha" in str(e)
        d2 = tempfile.mkdtemp(); st2 = area_stats_dir(d2)
        pd.read_parquet(os.path.join(st2, "area_stats.parquet")).head(3).to_parquet(os.path.join(st2, "area_stats.parquet"))
        B.AREA_STATS = st2
        try: B.area_stats_file(); assert False, "a parquet file area_stats.json does not describe must stop the build"
        except SystemExit as e: assert "not the file area_stats.json describes" in str(e)
    finally: undo()


def test_conservation_land_joins_the_national_rows_in_its_own_group_and_colours():
    """T-139: cons_type, cons_dist_m, cons_pct and cons_strip_m come from LQ_CONSERVATION's parquet as liquefaction's
    do, in a group of their own; the classes are the pipeline's, in order, with "None within 5 km" last (the neutral
    slate); the map's short note (cons_note_map, never the services' full cons_note) is shown under the class; joined
    and checked like the other files."""
    import duckdb, pandas as pd, sys
    d = tempfile.mkdtemp(); nf, cf = os.path.join(d, "i.parquet"), os.path.join(d, "c.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2, 3], area_m2=[10.0, 20.0, 30.0])).to_parquet(nf)
    pd.DataFrame(dict(parcel_id=[1, 2], cons_type=["Marginal strip", "None within 5 km"], cons_dist_m=[0.0, None],
                      cons_pct=[0.0, 0.0], cons_strip_m=[0.0, None], cons_note=["n", "n"], cons_note_map=["m", None])).to_parquet(cf)
    rows = duckdb.sql(f"SELECT parcel_id, cons_type, cons_dist_m, cons_strip_m, cons_note_map FROM {B.national_source(nf, [(cf, B.CONS_COLS)])} ORDER BY parcel_id").fetchall()
    assert rows == [(1, "Marginal strip", 0.0, 0.0, "m"), (2, "None within 5 km", None, None, None), (3, None, None, None, None)], rows
    assert "cons_note" not in B.CONS_COLS and "cons_note" not in B.DETAIL   # the full note stays out of the side panel
    m = {k: (label, group, scale) for k, label, _, group, scale in B.MEASURES}
    assert m["cons_type"][1:] == ("Conservation land (DOC)", "cat") and "indicative boundaries" in m["cons_type"][0]
    assert all(m[k][1:] == ("Conservation land (DOC)", "lin") for k in ("cons_dist_m", "cons_pct", "cons_strip_m"))
    assert B.NOTES["cons_type"] == ["cons_note_map"] and B.FIXED["cons_pct"] == (0, 100) and B.FIXED["cons_dist_m"] == (0, 5000)
    sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import conservation
    assert B.CATS["cons_type"] == conservation.CLASSES + [conservation.NONE]
    assert B.FIXED["cons_strip_m"] == B.FIXED["cons_dist_m"] == (0, conservation.CAP)
    pal = B.CAT_PAL["cons_type"]; assert len(pal) == len(B.CATS["cons_type"]) <= 8 and len(set(pal)) == len(pal)
    assert pal[-1] == B.CAT_PAL["tsunami_zone"][-1]   # none within 5 km: the neutral slate
    assert set(B.CONS_COLS) - {"cons_note_map"} <= set(B.MKEYS) and "cons_note_map" in B.NOTE_FIELDS
    src = open(os.path.join(HERE, "build_map.py")).read()
    assert "(CONSERVATION, CONS_COLS)" in src and "if NATIONAL and f]" in src and "LIQ_COLS + CONS_COLS" in src   # joined and checked


def test_a_conservation_file_naming_a_parcel_twice_stops_the_build():
    import pandas as pd
    d = tempfile.mkdtemp(); nf, cf = os.path.join(d, "index.parquet"), os.path.join(d, "parcel_conservation.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2])).to_parquet(nf)
    pd.DataFrame(dict(parcel_id=[2, 2], cons_type=["Reserve", "Reserve"], cons_dist_m=[0.0, 0.0], cons_pct=[1.0, 1.0],
                      cons_strip_m=[9.0, 9.0], cons_note=["n", "n"], cons_note_map=["m", "m"])).to_parquet(cf)
    try: B.check_joins(nf, [(cf, B.CONS_COLS)]); assert False
    except SystemExit as e: assert "more than once" in str(e)


def test_a_conservation_file_from_before_the_map_note_stops_the_build_with_a_reason():
    """5 Dec: a parcel_conservation.parquet built before cons_note_map existed is refused by name, not by a SQL error."""
    import pandas as pd
    d = tempfile.mkdtemp(); nf, cf = os.path.join(d, "index.parquet"), os.path.join(d, "parcel_conservation.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2])).to_parquet(nf)
    pd.DataFrame(dict(parcel_id=[1], cons_type=["Reserve"], cons_dist_m=[0.0], cons_pct=[1.0], cons_strip_m=[9.0],
                      cons_note=["n"])).to_parquet(cf)
    try: B.check_joins(nf, [(cf, B.CONS_COLS)]); assert False
    except SystemExit as e: assert "no column cons_note_map" in str(e) and "rebuild" in str(e)


def test_the_conservation_groups_fixed_words_are_once_on_the_page_from_build_json():
    """T-139 (5 Dec): DOC's edit and fetch dates, the credit, the caveat and what a marginal strip is are in meta.json's
    group_notes (from the lands' record in build.json beside the parcel file), shown by map.js in the legend and once
    under the group in the panel, never in each parcel's row; the Sources table says what a marginal strip is."""
    import json, sys
    sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import conservation
    d = tempfile.mkdtemp(); cf = os.path.join(d, "parcel_conservation.parquet"); open(cf, "w").close()
    rec = dict(conservation.SOURCE, fetched="2026-12-05T02:00:00Z", edited="2026-12-04", areas=10953)
    json.dump(dict(parcels=1, lands=rec), open(os.path.join(d, "build.json"), "w"))
    n = B.cons_page_note(cf)
    assert n == ("DOC Public Conservation Land (layer last edited 2026-12-04), fetched 2026-12-05. " + conservation.SOURCE["credit"]
                 + ". Indicative boundaries; check with DOC and the title. A marginal strip is land along a river, lake or the sea"
                 " kept for conservation and public access (Conservation Act 1987, Part 4A).")
    old = (B.NATIONAL, B.CONSERVATION)
    try:
        B.NATIONAL, B.CONSERVATION = "x", cf; assert B.group_notes() == {"Conservation land (DOC)": n}
        B.CONSERVATION = None; assert B.group_notes() == {}
    finally: B.NATIONAL, B.CONSERVATION = old
    json.dump(dict(parcels=1), open(os.path.join(d, "build.json"), "w")); assert B.cons_page_note(cf) is None   # older build.json
    src = open(os.path.join(HERE, "build_map.py")).read(); assert "group_notes=group_notes()" in src
    js = open(os.path.join(HERE, "map.js")).read()
    assert js.count("+ groupNoteHtml(mode)") == 2 and "const gn = groupNote(grp)" in js   # both legends, the panel's group
    page = open(os.path.join(HERE, "map.html")).read(); sources = page[page.index('id="sources"'):page.index('id="status"')]
    assert "Conservation Act 1987, Part 4A" in sources and "check with DOC and the title" in sources


def test_the_map_page_credits_doc_for_conservation_land():
    page = open(os.path.join(HERE, "map.html"), encoding="utf-8").read()
    sources = page[page.index('id="sources"'):page.index("</section>", page.index('id="sources"'))]
    footer = page[page.index("<footer"):page.index("</footer>")]
    import sys; sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import conservation
    credit = conservation.SOURCE["credit"]   # the same words in each parcel's note
    assert credit == "Contains DOC Public Conservation Land data from the Department of Conservation, licensed CC BY 4.0"
    assert credit in sources and credit in footer and "check with DOC and the title" in sources


# ---- T-139: DOC tracks ----

def test_doc_tracks_join_the_national_rows_in_their_own_group_and_colours():
    """track_type and track_dist_m come from LQ_TRACKS's parquet as conservation land's do, in a group of their own
    ("DOC tracks", beside "Conservation land (DOC)"); the eight classes are the pipeline's, in order (the shader holds 8
    colours), "None within 5 km" drawn as no value with its own legend words; the short note (track_note_map, never
    the services' track_note) under the class; joined and checked like the other files."""
    import duckdb, pandas as pd, sys
    d = tempfile.mkdtemp(); nf, tf = os.path.join(d, "i.parquet"), os.path.join(d, "t.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2, 3], area_m2=[10.0, 20.0, 30.0])).to_parquet(nf)
    pd.DataFrame(dict(parcel_id=[1, 2], track_type=["Great Walk", "None within 5 km"], track_dist_m=[0.0, None],
                      track_name=["G", None], track_note=["n", "n"], track_note_map=["m", None])).to_parquet(tf)
    rows = duckdb.sql(f"SELECT parcel_id, track_type, track_dist_m, track_note_map FROM {B.national_source(nf, [(tf, B.TRACK_COLS)])} ORDER BY parcel_id").fetchall()
    assert rows == [(1, "Great Walk", 0.0, "m"), (2, "None within 5 km", None, None), (3, None, None, None)], rows
    assert "track_note" not in B.DETAIL and "track_name" not in B.DETAIL   # the services' columns stay out of the panel
    m = {k: (label, group, scale) for k, label, _, group, scale in B.MEASURES}
    assert m["track_type"][1:] == ("DOC tracks", "cat") and "not track status: check doc.govt.nz before going" in m["track_type"][0]
    assert m["track_dist_m"][1:] == ("DOC tracks", "lin") and "not a walking distance" in m["track_dist_m"][0]
    order = [g for _, _, _, g, _ in B.MEASURES]; assert order.index("DOC tracks") == len(order) - order[::-1].index("Conservation land (DOC)")
    sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import tracks
    assert B.CATS["track_type"] == tracks.CLASSES and B.num("track_type", tracks.NONE) is None   # drawn as no value
    assert "No DOC track within 5 km" in B.CAT_NONE["track_type"] and B.FIXED["track_dist_m"] == (0, tracks.CAP)
    pal = B.CAT_PAL["track_type"]; assert len(pal) == len(B.CATS["track_type"]) <= 8 and len(set(pal)) == len(pal)
    assert B.NOTES["track_type"] == ["track_note_map"] and set(B.TRACK_COLS) - {"track_note_map"} <= set(B.MKEYS)
    src = open(os.path.join(HERE, "build_map.py")).read()
    assert "(TRACKS, TRACK_COLS)] if NATIONAL and f]" in src and "CONS_COLS + TRACK_COLS:" in src   # joined and checked


def test_a_tracks_file_naming_a_parcel_twice_or_without_the_map_note_stops_the_build():
    import pandas as pd
    d = tempfile.mkdtemp(); nf, tf = os.path.join(d, "index.parquet"), os.path.join(d, "parcel_tracks.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2])).to_parquet(nf)
    pd.DataFrame(dict(parcel_id=[2, 2], track_type=["Route", "Route"], track_dist_m=[0.0, 0.0], track_note_map=["m", "m"])).to_parquet(tf)
    try: B.check_joins(nf, [(tf, B.TRACK_COLS)]); assert False
    except SystemExit as e: assert "more than once" in str(e)
    pd.DataFrame(dict(parcel_id=[2], track_type=["Route"], track_dist_m=[0.0])).to_parquet(tf)
    try: B.check_joins(nf, [(tf, B.TRACK_COLS)]); assert False
    except SystemExit as e: assert "no column track_note_map" in str(e)


def test_the_tracks_groups_fixed_words_are_once_on_the_page_from_build_json():
    """DOC's edit date, when the tracks were acquired, "it may now be out of date" (the licence asks for both), the
    credit and "DOC's asset record, not track status" are in meta.json's group_notes once (from build.json's tracks
    record), never in each parcel's row; both groups' notes sit side by side."""
    import json, sys
    sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import tracks, conservation
    d = tempfile.mkdtemp(); tf = os.path.join(d, "parcel_tracks.parquet"); open(tf, "w").close()
    rec = dict(tracks.SOURCE, fetched="2026-12-05T02:00:00Z", edited="2026-12-04", tracks=3259)
    json.dump(dict(parcels=1, tracks=rec), open(os.path.join(d, "build.json"), "w"))
    n = B.tracks_page_note(tf)
    assert n.startswith("DOC Tracks (layer last edited 2026-12-04), acquired from DOC on 2026-12-05; it may now be out of date. "
                        "Contains DOC Tracks data from the Department of Conservation, licensed CC BY 4.0. "
                        "DOC's asset record, not track status: check doc.govt.nz before going."), n
    assert n.count(tracks.SOURCE["credit"]) == 1
    c = tempfile.mkdtemp(); cf = os.path.join(c, "parcel_conservation.parquet"); open(cf, "w").close()
    json.dump(dict(parcels=1, lands=dict(conservation.SOURCE, fetched="2026-12-05T02:00:00Z", edited="2026-12-04")), open(os.path.join(c, "build.json"), "w"))
    old = (B.NATIONAL, B.CONSERVATION, B.TRACKS)
    try:
        B.NATIONAL, B.CONSERVATION, B.TRACKS = "x", None, tf; assert B.group_notes() == {"DOC tracks": n}
        B.CONSERVATION = cf; g = B.group_notes(); assert list(g) == ["Conservation land (DOC)", "DOC tracks"] and g["DOC tracks"] == n
        B.TRACKS = None; assert list(B.group_notes()) == ["Conservation land (DOC)"]
    finally: B.NATIONAL, B.CONSERVATION, B.TRACKS = old
    json.dump(dict(parcels=1), open(os.path.join(d, "build.json"), "w")); assert B.tracks_page_note(tf) is None   # no record


def test_the_map_page_credits_doc_for_tracks_and_says_it_may_be_out_of_date():
    page = open(os.path.join(HERE, "map.html"), encoding="utf-8").read()
    sources = page[page.index('id="sources"'):page.index("</section>", page.index('id="sources"'))]
    footer = page[page.index("<footer"):page.index("</footer>")]
    import sys; sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import tracks
    credit = tracks.SOURCE["credit"]
    assert credit == "Contains DOC Tracks data from the Department of Conservation, licensed CC BY 4.0"
    assert sources.count(credit) == 1 and footer.count(credit) == 1 and tracks.CAVEAT in sources
    assert "may now be out of date" in sources and "may now be out of date" in footer
    assert "Deprecated" not in page and "EAM" not in page

def test_the_page_script_parses():
    """A syntax error in map.js leaves the page stuck on "Loading the map" (10 Nov 2026: a comment swallowed a line's end)."""
    import shutil, subprocess
    if shutil.which("node"): subprocess.run(["node", "--check", os.path.join(HERE, "map.js")], check=True)


def test_search_files_take_parcels_without_an_address_and_split_large_groups():
    import json, tempfile
    B.OUT = tempfile.mkdtemp()
    rows = [(1, 0, 0, "n", "Lot 1 DP 100", float("nan")), (2, 5, 5, "n", "Lot 2 DP 100", "2 Kōwhai Road, Ōtaki"), (3, 9, 9, "n", None, None)]
    rows += [(10 + i, i, i, "n", f"Section {i} Block II", None) for i in range(4000)]
    keys = B.write_search_shards(iter(rows), max_bytes=20_000)
    assert "lot" in keys and "2kowha" in keys or "2ko" in keys, keys[:10]
    assert len([k for k in keys if k.startswith("sec")]) > 1                 # a large group is split by more letters
    every = [e for k in keys for e in json.load(open(os.path.join(B.OUT, "data", "search", k + ".json")))]
    assert {1, 2} <= {e[0] for e in every} and 3 not in {e[0] for e in every}   # nothing to search by: left out
    assert next(e for e in every if e[0] == 1)[4] == "Lot 1 DP 100"


def test_the_r2_upload_sends_changed_data_once_and_keeps_the_newest_three_builds():
    """D-26: every data file under builds/BUILD/ with its type and a year's caching, meta.json last; a build whose data
    is already there sends only meta.json; the newest three complete builds kept, incomplete ones deleted."""
    import tempfile, threading, itertools
    import upload_s3 as U
    clock = itertools.count(100)
    class Forbidden(Exception):
        response = {"Error": {"Code": "403"}}
    class Bucket:
        def __init__(self, keys): self.objs, self.lock, self.deletes, self.puts = {k: (b"", None, None, next(clock)) for k in keys}, threading.Lock(), 0, []
        def put_object(self, Bucket, Key, Body, CacheControl, ContentType):
            with self.lock: self.objs[Key] = (Body, CacheControl, ContentType, next(clock)); self.puts.append(Key)
        def head_object(self, Bucket, Key):   # the bucket's key refuses this (21 Nov)
            raise Forbidden()
        def list_objects_v2(self, Bucket, Prefix, Delimiter=None, ContinuationToken=None, MaxKeys=1500):
            keys = sorted(k for k in self.objs if k.startswith(Prefix))
            if Delimiter: return dict(CommonPrefixes=[dict(Prefix=p) for p in sorted({Prefix + k[len(Prefix):].split("/")[0] + "/" for k in keys})])
            after = [k for k in keys if ContinuationToken is None or k > ContinuationToken]   # paged by key, as a bucket pages
            page, more = after[:min(1500, MaxKeys)], len(after) > min(1500, MaxKeys)
            return dict(Contents=[dict(Key=k, LastModified=self.objs[k][3]) for k in page], IsTruncated=more, **(dict(NextContinuationToken=page[-1]) if more else {}))
        def delete_objects(self, Bucket, Delete):
            assert len(Delete["Objects"]) <= 1000; self.deletes += 1
            for o in Delete["Objects"]: self.objs.pop(o["Key"])
    # four complete builds, oldest first ("old" holds 2,500 files), and one a cancelled upload left without meta.json
    old = [f"builds/old/x{i}.bin" for i in range(2500)] + ["builds/old/meta.json"]
    old += [f"builds/{b}/{n}" for b in ("b1", "b2", "b3") for n in ("x.bin", "meta.json")] + ["builds/cut/x.bin"]
    b = Bucket(old)
    d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, "L0"))
    for name in ("meta.json", "L0/a.bin", "L0/b.bin"): open(os.path.join(d, name), "wb").write(b"x")
    assert U.upload(b, "bk", d, "new", threads=4) == 3 and b.puts[-1] == "builds/new/meta.json"   # meta.json last
    assert b.objs["builds/new/L0/a.bin"][:3] == (b"x", U.CACHE, "application/octet-stream")
    assert b.objs["builds/new/meta.json"][2] == "application/json"
    assert sorted(U.prune(b, "bk", current="new")) == ["b1", "cut", "old"]          # 2,500 files: 1,000 a request
    assert U.builds(b, "bk") == (["b2", "b3", "new"], []) and b.deletes == 6
    b.puts.clear()
    assert U.upload(b, "bk", d, "b2", threads=4) == 1 and b.puts == ["builds/b2/meta.json"]   # unchanged data: one write
    assert U.builds(b, "bk")[0] == ["b3", "new", "b2"]                                # and it counts as newest
    BM = B
    e = tempfile.mkdtemp(); os.makedirs(os.path.join(e, "L0"))
    for name in ("meta.json", "L0/a.bin", "L0/b.bin"): open(os.path.join(e, name), "wb").write(b"x")
    assert BM.data_id(d) == BM.data_id(e) and len(BM.data_id(d)) == 16
    open(os.path.join(e, "L0/b.bin"), "wb").write(b"y"); assert BM.data_id(d) != BM.data_id(e)


def test_a_category_is_coloured_by_its_class_and_cells_take_the_main_class():
    """T-38: the zone class is drawn by category; zoomed out, a cell takes the class covering most of its area, never
    an average of class numbers (residential and industrial must not blend into business)."""
    import numpy as np
    assert B.num("zone_class", "residential") == 1.0 and B.num("zone_class", "nonsense") is None and B.num("ground_mean_m", 3) == 3.0
    P = {1: dict(rep_x=10, rep_y=10, area_m2=300, c="n"), 2: dict(rep_x=20, rep_y=20, area_m2=100, c="n"), 3: dict(rep_x=30, rep_y=30, area_m2=100, c="n")}
    V = {"zone_class": np.array([1, 4, 4], "f4")}   # residential 300 m2; industrial 200 m2
    small, cells = B.blend_cells(P, [1, 2, 3], V, 100)
    assert small.all() and cells["vals"]["zone_class"].tolist() == [1.0]


def test_the_nzdep_decile_is_not_drawn_on_the_map_but_reaches_the_panel():
    """Review finding 7 (chief of staff, 5 Dec): the decile was a colour measure drawn parcel by parcel, which read as a
    statement about each parcel. It is now in the side panel only: no measure, no legend or menu entry, no colour
    file, no zoomed-out cell value; the panel's fields still carry it with the SA2 and town."""
    import numpy as np
    assert "nzdep_decile" not in B.MKEYS and "nzdep_decile" not in B.FIXED and "nzdep_decile" not in B.NOTES
    assert not [m for m in B.MEASURES if m[3] == "Area" or "NZDep" in m[1] or "depriv" in m[1].lower()]
    assert not hasattr(B, "RANKS")
    for c in B.AREA_COLS: assert B.DETAIL.count(c) == 1, c          # in the panel's fields, once each
    # a council parcel takes the area fields from the national index, as it takes measures it lacks
    row = B.fill_from_national(dict(ground_mean_m=4.0), dict(nzdep_decile=3, sa2_name="Kelburn", urban_rural_name="Wellington", ground_mean_m=9.0))
    assert row == dict(ground_mean_m=4.0, nzdep_decile=3, sa2_name="Kelburn", urban_rural_name="Wellington")
    # with a decile in the values, no colour file and no menu entry is written for it
    out = tempfile.mkdtemp(); old = B.OUT; B.OUT = out
    try:
        V = {k: np.array([1.0, 2.0, 3.0], "f4") for k in B.MKEYS}; V["nzdep_decile"] = np.array([2, 9, 5], "f4")
        menu = B.colour_files(V)
    finally: B.OUT = old
    assert "nzdep_decile" not in [m["key"] for m in menu] and not os.path.exists(os.path.join(out, "data", "v", "nzdep_decile.bin.gz"))


def test_map_joins_refuse_duplicate_ids_and_area_files_from_another_index():
    """T-132 review finding 12 (4 Dec): the map build joined LQ_AREAS with no check; a duplicate id added rows and
    stale area files put another build's areas on the map."""
    import json, pandas as pd
    d = tempfile.mkdtemp(); nat = os.path.join(d, "nat"); ar = os.path.join(d, "areas"); os.makedirs(nat); os.makedirs(ar)
    nf = os.path.join(nat, "index.parquet"); pd.DataFrame(dict(parcel_id=[1, 2])).to_parquet(nf)
    json.dump(dict(built="2026-12-01", commit="abc"), open(os.path.join(nat, "provenance.json"), "w"))
    af = os.path.join(ar, "parcel_areas.parquet")
    pd.DataFrame(dict(parcel_id=[1, 2], sa2_name=["a", "b"])).to_parquet(af)
    json.dump(dict(index_built="2026-12-01", index_commit="abc"), open(os.path.join(ar, "areas.json"), "w"))
    B.check_joins(nf, [(af, ["sa2_name"])])                       # same build, unique ids: fine
    json.dump(dict(), open(os.path.join(ar, "areas.json"), "w"))
    B.check_joins(nf, [(af, ["sa2_name"])])                       # older area files name no build: allowed
    json.dump(dict(index_built="2026-11-01", index_commit="old"), open(os.path.join(ar, "areas.json"), "w"))
    try: B.check_joins(nf, [(af, ["sa2_name"])]); assert False, "stale area files must stop the build"
    except SystemExit as e: assert "rebuild them" in str(e)
    wf = os.path.join(d, "walk.parquet"); pd.DataFrame(dict(parcel_id=[1, 1, 2])).to_parquet(wf)
    try: B.check_joins(nf, [(wf, [])]); assert False, "a duplicate id must stop the build"
    except SystemExit as e: assert "more than once" in str(e)


def test_map_data_is_gzipped_the_same_bytes_every_build():
    import gzip
    d = tempfile.mkdtemp(); a, b = os.path.join(d, "a.bin.gz"), os.path.join(d, "b.bin.gz")
    B.write_gz(a, b"\x01\x02" * 1000); time.sleep(1.1); B.write_gz(b, b"\x01\x02" * 1000)
    assert open(a, "rb").read() == open(b, "rb").read()   # no time stamp inside: the build id stays stable
    assert gzip.decompress(open(a, "rb").read()) == b"\x01\x02" * 1000

def test_the_fast_encoder_gives_the_same_bytes_as_the_slow_one():
    # the whole-piece encoder (array functions) must match the per-ring one byte for byte; a first version set the
    # first ring's hole flag the wrong way round (caught only by comparing full builds)
    from shapely.geometry import Polygon, MultiPolygon, GeometryCollection, LineString
    sq = lambda x, y, s: [(x, y), (x + s, y), (x + s, y + s), (x, y + s)]
    with_hole = Polygon(sq(0, 0, 100), [sq(10, 10, 20), sq(50, 50, 10)])
    multi = MultiPolygon([Polygon(sq(200, 0, 30)), Polygon(sq(300, 0, 40), [sq(305, 5, 5)])])
    long_edge = Polygon([(0, 0), (40000, 0), (40000, 10), (0, 10)])   # a step over 32000 half-metres: slow path
    mixed = GeometryCollection([Polygon(sq(0, 0, 5)), LineString([(0, 0), (1, 1)])])
    pieces = [[(1, 0, [1.0], with_hole)], [(1, 0, [1.0], with_hole), (2, 3, [2.0], multi), (-1, 9, [-1.0], box(0, 0, 7, 7))],
              [(5, 1, [0.5], long_edge), (6, 1, [0.5], with_hole)], [(7, 2, [3.0], mixed), (8, 2, [4.0], multi)], []]
    for items in pieces:
        assert B.encode(items) == B.encode_slow(items), items
    import random
    rnd = random.Random(7)
    for _ in range(200):   # random pieces: long and short edges, holes, several parts, odd coordinates
        items = []
        for q in range(rnd.randint(1, 6)):
            x, y, w = rnd.uniform(1e6, 2e6), rnd.uniform(4e6, 6e6), rnd.choice([3.3, 120.7, 17000.1, 61000.9])
            outer = [(x, y), (x + w, y + rnd.uniform(-5, 5)), (x + w, y + w), (x + rnd.uniform(0, 3), y + w)]
            holes = [[(x + w * .2, y + w * .2), (x + w * .4, y + w * .2), (x + w * .4, y + w * .4)]] if rnd.random() < .4 else []
            g = Polygon(outer, holes)
            if rnd.random() < .3: g = MultiPolygon([g, Polygon(sq(x - 9e4, y, rnd.choice([2.0, 70000.0])))])
            items.append((q, rnd.randint(0, 9), [rnd.random()], g))
        assert B.encode(items) == B.encode_slow(items), items

def test_outside_layers_are_fetched_once_and_the_saved_copy_is_drawn_the_same():
    from shapely.geometry import Polygon
    calls = []
    lake = Polygon([(0.1, 0.2), (10.123456789, 0.3), (5.5, 7.000000001)])
    real = B.coastline, B.water, B.land_outline, B.NATIONAL, os.environ.get("LQ_LAYERS")
    B.coastline = lambda b: calls.append("c") or [[[0, 0, 5, 0, 5, 5]]]
    B.water = lambda b: calls.append("w") or [(lake, True)]
    B.land_outline = lambda b: calls.append("l") or [box(0, 0, 3, 3)]
    try:
        with tempfile.TemporaryDirectory() as d:
            B.NATIONAL = None; os.environ["LQ_LAYERS"] = d
            first = B.outside_layers((0, 0, 10, 10)); second = B.outside_layers((0, 0, 10, 10))
            assert calls == ["c", "w", "l"]   # the second build reads the saved copy
            assert first[0] == second[0] and first[1][0][0].equals_exact(lake, 0) and second[1][0][0].wkb == lake.wkb and second[1][0][1] is True
            assert first[2][0].wkb == second[2][0].wkb
            B.outside_layers((0, 0, 10, 11)); assert len(calls) == 6   # other bounds: fetched again
    finally:
        B.coastline, B.water, B.land_outline, B.NATIONAL, old = real
        if old is None: os.environ.pop("LQ_LAYERS", None)
        else: os.environ["LQ_LAYERS"] = old


def test_places_stay_put_gone_places_are_reused_and_a_full_section_renumbers():
    import numpy as np
    out, st = B.stable_places(None, [("det", [10, 20, 30], 0), ("cell", [7, 8], 0), ("rest", [40], 0)])
    assert [out[k].tolist() for k in ("det", "cell", "rest")] == [[0, 1, 2], [3, 4], [5]] and st["total"] == 6   # no spare: the plain numbering
    out, st = B.stable_places(None, [("det", [10, 20, 30], 0.5), ("cell", [7, 8], 0.5), ("rest", [40], 0.5)])
    assert [out[k].tolist() for k in ("det", "cell", "rest")] == [[0, 1, 2], [5, 6], [8]] and st["total"] == 10
    # 20 gone; 25 and 35 new: 25 takes 20's place, 35 the spare one; the others keep theirs; cell 9 new, rest unchanged
    out2, st2 = B.stable_places(st, [("det", [10, 25, 30, 35], 0.5), ("cell", [7, 8, 9], 0.5), ("rest", [40], 0.5)])
    assert out2["det"].tolist() == [0, 1, 2, 3] and out2["cell"].tolist() == [5, 6, 7] and out2["rest"].tolist() == [8]
    # a section without room: numbered afresh
    out3, st3 = B.stable_places(st2, [("det", [10, 25, 30, 35, 36, 37], 0.5), ("cell", [7], 0.5), ("rest", [40], 0.5)])
    assert out3["det"].tolist() == [0, 1, 2, 3, 4, 5] and out3["cell"].tolist() == [9] and st3["total"] == 13
    # the saved state reads back the same
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "p.npz"); np.savez(f, **st2)
        with np.load(f) as z: back = {k: z[k] for k in z.files}
        assert B.stable_places(back, [("det", [10, 25, 30, 35], 0.5), ("cell", [7, 8, 9], 0.5), ("rest", [40], 0.5)])[0]["det"].tolist() == [0, 1, 2, 3]


def test_bulk_rounding_and_search_keys_match_the_one_by_one_versions():
    # clean_column (side panel values, a column at a time) and search_key's ASCII path must give exactly what the
    # one-value versions gave: same JSON text, same types (int above 1e5, None for NaN), halves left to round()
    import json, random, unicodedata
    import numpy as np, pandas as pd
    rng = np.random.default_rng(1)
    vals = np.concatenate([rng.normal(0, 1e3, 50000), rng.uniform(-1e6, 1e6, 50000), np.round(rng.uniform(-1e5, 1e5, 50000), 2),
                           np.arange(-2000, 2000) / 20, np.arange(-2000, 2000) / 100 + 0.05,
                           [0.0, -0.0, np.nan, np.inf, -np.inf, 1e5, -1e5, 99999.95, 1e5 - 1e-9, 2.5e5 + .5, 0.05, 0.15, 0.25, 1.45, 2.675]])
    for dt in ("f8", "f4"):
        col = pd.Series(vals.astype(dt)); want = [B.clean(v) for v in col.tolist()]; got = B.clean_column(col)
        assert json.dumps(want) == json.dumps(got) and [type(v) for v in want] == [type(v) for v in got], dt
    col = pd.Series(["a", None, np.nan, "b"], dtype=object); assert B.clean_column(col) == ["a", None, None, "b"]
    def old_key(text, n):
        t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
        return "".join(ch for ch in t if ch.isalnum())[:n]
    rnd = random.Random(2); al = "abcXYZ019 -/&'.,ĀāēīōūŌ²½Ⅻﬁß\u0301İ"
    for t in [None, "", "Section 12 Block II", "Ōtaki Gorge Rd", "²½Ⅻﬁ", "İstanbul"] + ["".join(rnd.choice(al) for _ in range(rnd.randint(0, 30))) for _ in range(20000)]:
        for n in (2, 3, 12): assert B.search_key(t, n) == old_key(t, n), (t, n)


def test_shared_name_columns_write_the_same_side_panel_values():
    # 4 Dec: walking/area names kept as categories and distances as floats with NaN, not one Python
    # object a row (+1.4 GB); clean_column must still write exactly what the old object columns gave
    import json
    import numpy as np, pandas as pd
    dist = pd.Series([12.25, np.nan, 3000.0, 0.05], dtype="f4")
    ids = [0, 1, 2, 3, 99]
    for col in [pd.Series(["Ōtaki School", None, "Ōtaki School", "Te Horo"], dtype=d) for d in ("string", "str", object)] + [dist]:
        old = col.astype(object).where(col.notna(), None).reindex(ids)
        if col.dtype.kind == "f": new = col.reindex(ids)
        else:
            codes, uniq = col.factorize(); new = pd.Series(pd.Categorical.from_codes(codes, categories=pd.Index(list(uniq), dtype=object))).reindex(ids)
        assert json.dumps(B.clean_column(old)) == json.dumps(B.clean_column(new))


def test_positions_are_the_dict_lookup_for_many_ids_at_once():
    import random
    ids = random.Random(1).sample(range(10**9), 20000); at = B.Positions(ids); d = {p: i for i, p in enumerate(ids)}
    q = random.Random(2).choices(ids, k=5000); assert at(q).tolist() == [d[x] for x in q] and at([]).tolist() == []
    try: at([ids[0], -5]); assert False, "an unknown id must fail as the dict did"
    except KeyError: pass


def test_publish_places_tsunami_parcels_again_after_a_zones_refetch_not_only_a_new_index():
    """T-134 follow-up (4 Dec): a monthly zones refetch (a failed source kept "as of" its date) must reach the map;
    publish_full.sh used to place parcels again only when the national index was newer. Runs the script's own test."""
    import re, subprocess
    line = next(l for l in open(os.path.join(HERE, "publish_full.sh")) if "tsunami.py\" build" not in l and 'zones.parquet" ]' in l)
    cond = re.search(r"if (.*); then", line).group(1)
    d = tempfile.mkdtemp(); T = os.path.join(d, "parcel_tsunami.parquet"); idx = os.path.join(d, "index.parquet")
    def touch(path, t): open(path, "a").write("x"); os.utime(path, (t, t))
    def rebuilds(): return subprocess.run(["bash", "-c", f"if {cond}; then echo yes; fi"], env=dict(os.environ, NAT=d, TSUNAMI=T),
                                          capture_output=True, text=True).stdout.strip() == "yes"
    touch(idx, 100); touch(os.path.join(d, "zones.parquet"), 100); touch(os.path.join(d, "zones.json"), 100); touch(T, 200)
    assert not rebuilds()                              # nothing newer than the parcel file
    touch(os.path.join(d, "zones.json"), 300); assert rebuilds()   # zones refetched
    touch(os.path.join(d, "zones.json"), 100); touch(idx, 300); assert rebuilds()   # a newer index


def test_publish_places_liquefaction_parcels_again_after_a_refetch_or_a_new_index():
    """As tsunami's: liquefaction.py fetch (monthly) writes areas.json; the next publish places parcels again."""
    import re, subprocess
    line = next(l for l in open(os.path.join(HERE, "publish_full.sh")) if 'LIQ")/areas.parquet" ]' in l)
    assert 'liquefaction.py" build "$NAT/index.parquet" "$(dirname "$LIQ")"' in open(os.path.join(HERE, "publish_full.sh")).read()
    cond = re.search(r"if (.*); then", line).group(1)
    d = tempfile.mkdtemp(); T = os.path.join(d, "parcel_liquefaction.parquet"); idx = os.path.join(d, "index.parquet")
    def touch(path, t): open(path, "a").write("x"); os.utime(path, (t, t))
    def rebuilds(): return subprocess.run(["bash", "-c", f"if {cond}; then echo yes; fi"], env=dict(os.environ, NAT=d, LIQ=T),
                                          capture_output=True, text=True).stdout.strip() == "yes"
    touch(idx, 100); touch(os.path.join(d, "areas.parquet"), 100); touch(os.path.join(d, "areas.json"), 100); touch(T, 200)
    assert not rebuilds()
    touch(os.path.join(d, "areas.json"), 300); assert rebuilds()
    touch(os.path.join(d, "areas.json"), 100); touch(idx, 300); assert rebuilds()
    pub = open(os.path.join(HERE, "publish_full.sh")).read()
    assert pub.count('[ -s "$LIQ" ] && export LQ_LIQUEFACTION="$LIQ"') == 2   # the build and the live check


def test_publish_places_conservation_parcels_again_after_a_refetch_or_a_new_index():
    """As liquefaction's (T-139): conservation.py fetch (monthly) writes lands.json; the next publish places parcels again."""
    import re, subprocess
    line = next(l for l in open(os.path.join(HERE, "publish_full.sh")) if 'CONS")/lands.parquet" ]' in l)
    assert 'conservation.py" build "$NAT/index.parquet" "$(dirname "$CONS")"' in open(os.path.join(HERE, "publish_full.sh")).read()
    cond = re.search(r"if (.*); then", line).group(1)
    d = tempfile.mkdtemp(); T = os.path.join(d, "parcel_conservation.parquet"); idx = os.path.join(d, "index.parquet")
    def touch(path, t): open(path, "a").write("x"); os.utime(path, (t, t))
    def rebuilds(): return subprocess.run(["bash", "-c", f"if {cond}; then echo yes; fi"], env=dict(os.environ, NAT=d, CONS=T),
                                          capture_output=True, text=True).stdout.strip() == "yes"
    touch(idx, 100); touch(os.path.join(d, "lands.parquet"), 100); touch(os.path.join(d, "lands.json"), 100); touch(T, 200)
    assert not rebuilds()
    touch(os.path.join(d, "lands.json"), 300); assert rebuilds()
    touch(os.path.join(d, "lands.json"), 100); touch(idx, 300); assert rebuilds()
    pub = open(os.path.join(HERE, "publish_full.sh")).read()
    assert pub.count('[ -s "$CONS" ] && export LQ_CONSERVATION="$CONS"') == 2   # the build and the live check
    gate = open(os.path.join(HERE, "publish_if_changed.sh")).read()
    assert 'test_conservation.py >/dev/null' in gate and 'conservation $(mtime "$CONS")' in gate
    assert 'test_area_stats.py >/dev/null' in gate and 'area_stats $(mtime "$STATS/area_stats.json")' in gate   # T-139


def test_publish_places_tracks_parcels_again_after_a_refetch_or_a_new_index():
    """As conservation land's (T-139): tracks.py fetch (monthly) writes tracks.json; the next publish places parcels again."""
    import re, subprocess
    line = next(l for l in open(os.path.join(HERE, "publish_full.sh")) if 'TRACKS")/tracks.parquet" ]' in l)
    assert 'tracks.py" build "$NAT/index.parquet" "$(dirname "$TRACKS")"' in open(os.path.join(HERE, "publish_full.sh")).read()
    cond = re.search(r"if (.*); then", line).group(1)
    d = tempfile.mkdtemp(); T = os.path.join(d, "parcel_tracks.parquet"); idx = os.path.join(d, "index.parquet")
    def touch(path, t): open(path, "a").write("x"); os.utime(path, (t, t))
    def rebuilds(): return subprocess.run(["bash", "-c", f"if {cond}; then echo yes; fi"], env=dict(os.environ, NAT=d, TRACKS=T),
                                          capture_output=True, text=True).stdout.strip() == "yes"
    touch(idx, 100); touch(os.path.join(d, "tracks.parquet"), 100); touch(os.path.join(d, "tracks.json"), 100); touch(T, 200)
    assert not rebuilds()
    touch(os.path.join(d, "tracks.json"), 300); assert rebuilds()
    touch(os.path.join(d, "tracks.json"), 100); touch(idx, 300); assert rebuilds()
    os.remove(os.path.join(d, "tracks.parquet")); assert not rebuilds()   # never fetched: nothing to place
    pub = open(os.path.join(HERE, "publish_full.sh")).read()
    assert pub.count('[ -s "$TRACKS" ] && export LQ_TRACKS="$TRACKS"') == 2   # the build and the live check
    gate = open(os.path.join(HERE, "publish_if_changed.sh")).read()
    assert 'test_tracks.py >/dev/null' in gate and 'tracks $(mtime "$TRACKS")' in gate

def test_the_map_links_the_terms_of_use_and_the_build_and_publish_carry_them():
    """T-138: the map's footer links terms.html; the page says information only, never advice, no warranty, liability
    nil, and points to the credits; the build copies it beside index.html and the publish sends it to Pages, never
    with the contact placeholder in it."""
    import re
    page = open(os.path.join(HERE, "map.html"), encoding="utf-8").read()
    footer = page[page.index("<footer"):page.index("</footer>")]
    assert '<a href="terms.html">Terms of use</a>' in footer
    t = open(os.path.join(HERE, "terms.html"), encoding="utf-8").read()
    text = re.sub(r"<[^>]+>", " ", t)
    for words in ("information only", "never advice", "without warranty of any kind", "which is nil", "Nothing on the map or through the services is sold"):
        assert words in text, words
    assert 'href="./#sources"' in t and 'id="sources"' in page and "SOURCES.md" in t   # the credits it points to exist
    assert "!" not in text                                                            # STYLE.md: no exclamation marks
    assert "shutil.copy(os.path.join(here, \"terms.html\"), os.path.join(OUT, \"terms.html\"))" in open(os.path.join(HERE, "build_map.py")).read()
    pub = open(os.path.join(HERE, "publish_full.sh")).read()
    assert '"$OUT/site/terms.html" "$OUT/site/BUILD.txt" .' in pub and 'cp "$LQ/site/terms.html" "$OUT/site/terms.html"' in pub
    assert pub.index("grep -q CONTACT_ADDRESS") < pub.index("PREV=$OUT.prev")       # checked before any build or deploy
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), "service"))
    import landquery
    assert landquery.TERMS_URL.endswith("/terms.html") and "landquery.sidnetski.com" in pub   # the page's address on the site


def run_publish_if_changed(missing=(), runs=1):
    """site/publish_if_changed.sh run as it is, in a stand-in checkout on main matching its origin, with stand-ins for
    the tests it runs, publish_full.sh and the free service's publish (each notes that it ran). The index's RUN_ID and
    the areas, walking, tsunami and liquefaction files exist except those named in `missing`. Returns (exit codes, output, notes)."""
    import subprocess
    t = tempfile.mkdtemp(); lq, origin, home, data = (os.path.join(t, n) for n in ("lq", "origin.git", "home", "data"))
    for sub in ("site", "pipeline", "service/free", ".venv/bin"): os.makedirs(os.path.join(lq, sub))
    os.makedirs(os.path.join(home, ".local/state/claude")); os.makedirs(data)
    def script(rel, body):
        f = os.path.join(lq, rel); open(f, "w").write("#!/bin/sh\n" + body + "\n"); os.chmod(f, 0o755)
    script(".venv/bin/python", f'exec {sys.executable} "$@"')
    for f in ("test_areas.py", "test_tsunami.py", "test_liquefaction.py", "test_conservation.py", "test_tracks.py", "test_area_stats.py"): open(os.path.join(lq, "pipeline", f), "w").write("")
    script("site/publish_full.sh", 'echo map >> "$HOME/ran"')
    script("service/free/publish_free_if_changed.sh", 'echo free >> "$HOME/ran"')
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "init.defaultBranch=main"]
    q = dict(check=True, capture_output=True)
    subprocess.run(git + ["init", "-q", "--bare", origin], **q)
    subprocess.run(git + ["-C", lq, "init", "-q"], **q); subprocess.run(git + ["-C", lq, "add", "-A"], **q)
    subprocess.run(git + ["-C", lq, "commit", "-qm", "t"], **q); subprocess.run(git + ["-C", lq, "branch", "-M", "main"], **q)
    subprocess.run(git + ["-C", lq, "remote", "add", "origin", origin], **q)
    subprocess.run(git + ["-C", lq, "push", "-q", "origin", "main"], **q)
    files = dict(index=os.path.join(data, "RUN_ID"), areas=os.path.join(data, "parcel_areas.parquet"),
                 walk=os.path.join(data, "parcel_walk.parquet"), tsunami=os.path.join(data, "parcel_tsunami.parquet"),
                 liquefaction=os.path.join(data, "parcel_liquefaction.parquet"), conservation=os.path.join(data, "parcel_conservation.parquet"),
                 tracks=os.path.join(data, "parcel_tracks.parquet"), area_stats=os.path.join(data, "area_stats.json"))   # T-139: beside the area ladder's file
    for k, f in files.items():
        if k not in missing: open(f, "w").write("123\n")
    # never the caller's LQ_* (publish_full.sh runs these tests with its own LQ_AREA_STATS exported: 5 Dec, the stray
    # value pointed at the real area_stats.json and the "missing area_stats" case failed, stopping the publish)
    env = dict({k: v for k, v in os.environ.items() if not k.startswith("LQ_")}, HOME=home, LQ=lq, LQ_NATIONAL=data, LQ_AREAS=files["areas"], LQ_WALK=files["walk"],
               LQ_TSUNAMI=files["tsunami"], LQ_LIQUEFACTION=files["liquefaction"], LQ_CONSERVATION=files["conservation"],
               LQ_TRACKS=files["tracks"])
    codes, out = [], ""
    for _ in range(runs):
        r = subprocess.run(["bash", os.path.join(HERE, "publish_if_changed.sh")], env=env, capture_output=True, text=True)
        codes.append(r.returncode); out += r.stdout + r.stderr
    ran = open(os.path.join(home, "ran")).read().split() if os.path.exists(os.path.join(home, "ran")) else []
    return codes, out, ran


def test_the_map_publish_goes_on_when_an_input_file_is_missing():
    """The fingerprint line's stat of a missing file (parcel_tsunami.parquet, say) ended site/publish_if_changed.sh
    under set -e, with no message and nothing published: the same bug as publish_free_if_changed.sh's (5 Dec). A
    missing file is now an empty part of the fingerprint, and a second run with nothing changed publishes nothing."""
    import shutil
    if not (shutil.which("git") and shutil.which("flock")): print("SKIPPED without git and flock"); return
    codes, out, ran = run_publish_if_changed()
    assert codes == [0] and ran == ["map", "free"] and "published: code " in out, out
    for gone in (("tsunami",), ("liquefaction",), ("conservation",), ("tracks",), ("walk",), ("areas",), ("index",), ("area_stats",),
                 ("areas", "walk", "tsunami", "liquefaction", "conservation", "tracks", "area_stats")):
        codes, out, ran = run_publish_if_changed(gone, runs=2)
        assert codes == [0, 0] and ran == ["map", "free"], (gone, codes, out)
        assert "published: code " in out and "nothing changed since the last publish" in out, (gone, out)
        line = out[out.index("published: ") + len("published: "):].splitlines()[0]
        parts = dict((p.strip() + " ").split(" ", 1) for p in line.split(";"))
        assert all(parts[k].strip() == "" for k in gone) and all(parts[k].strip() for k in parts if k not in gone), (gone, line)

def test_a_failed_build_says_so_and_shows_the_end_of_its_log():
    """Regression (5 Dec): a failing site test made publish_full.sh exit 1 with nothing in the journal (the output went
    only to build.log). The build line must report the failure and show the log's end."""
    src = open(os.path.join(HERE, "publish_full.sh")).read()
    i = src.index('> "$OUT/build.log" 2>&1'); after = src[i:i + 400]
    assert "failed: not publishing" in after and 'tail -n 25 "$OUT/build.log"' in after and "exit 1" in after, after


def test_the_site_tests_run_with_no_lq_variable_from_the_caller():
    """Regression (5 Dec, second publish failure): with LQ_TRACKS exported by publish_full.sh, build_map.TRACKS was set
    at import and the conservation group-notes test also saw a tracks note. The suite clears LQ_* before importing
    build_map: imported under a caller's LQ_* (as publish_full.sh runs it), the map module must see none of them."""
    import subprocess
    env = dict(os.environ, LQ_TRACKS="/nonexistent/parcel_tracks.parquet", LQ_CONSERVATION="/nonexistent/c.parquet",
               LQ_AREA_STATS="/nonexistent", LQ_NATIONAL="/nonexistent", LQ_FULL="1")
    code = ("import sys, os; sys.path.insert(0, sys.argv[1]); import test_site as t; "
            "assert not [k for k in os.environ if k.startswith('LQ_')]; "
            "assert t.B.TRACKS is None and t.B.CONSERVATION is None and not t.B.NATIONAL and not t.B.FULL, 'leaked'; print('clean')")
    r = subprocess.run([sys.executable, "-c", code, HERE], env=env, capture_output=True, text=True, cwd=HERE)
    assert r.returncode == 0 and "clean" in r.stdout, r.stdout[-800:] + r.stderr[-1500:]


def test_the_publish_fingerprint_tests_ignore_the_callers_lq_variables():
    """Regression (5 Dec): publish_full.sh exports LQ_AREA_STATS (and the other LQ_*) before running these tests; the
    fingerprint test then read the real area_stats.json and failed, so the nightly publish stopped with no message."""
    import shutil
    if not (shutil.which("git") and shutil.which("flock")): print("SKIPPED without git and flock"); return
    d = tempfile.mkdtemp(); open(os.path.join(d, "area_stats.json"), "w").write("{}")
    saved = {k: os.environ.get(k) for k in ("LQ_AREA_STATS", "LQ_FULL")}
    os.environ["LQ_AREA_STATS"] = d; os.environ["LQ_FULL"] = "1"
    try:
        codes, out, ran = run_publish_if_changed(("area_stats",), runs=1)
        line = out[out.index("published: ") + len("published: "):].splitlines()[0]
        assert codes == [0] and line.rstrip().endswith("area_stats"), (codes, line)
    finally:
        for k, v in saved.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v


def test_the_live_check_compares_the_sa2_lines_file_with_the_build_and_with_area_stats():
    """T-139: check_live.py fetches meta.area_stats's file (it must equal the build's copy), and each sample parcel's
    SA2 lines in it must be those pipeline/area_stats.py's files give (LQ_AREA_STATS)."""
    import contextlib, io, json, shutil
    import check_live as C
    d = tempfile.mkdtemp(); st = area_stats_dir(d)
    site, live = os.path.join(d, "site"), os.path.join(d, "live"); build, data_url = "b9", "https://data.example"
    ids = C.FIXED + [11, 12, 13, 14, 15]
    def write(edit=None, edit_live=None):
        for x in (site, live): shutil.rmtree(x, ignore_errors=True); os.makedirs(os.path.join(x, "data", "detail"))
        undo = with_build_env(NATIONAL="x", AREAS="x", AREA_STATS=st, OUT=site)
        try: name = B.area_stats_file()
        finally: undo()
        f = os.path.join(site, "data", name); j = json.load(open(f))
        if edit: edit(j); json.dump(j, open(f, "w"))
        open(os.path.join(site, "BUILD.txt"), "w").write(build)
        json.dump(dict(detail_fields=["c", "sa2_name"], area_stats=name), open(os.path.join(site, "data", "meta.json"), "w"))
        json.dump({}, open(os.path.join(site, "data", "search.json"), "w"))
        json.dump({str(p): ["n", "Alpha" if p == C.FIXED[0] else ("Inlet Epsilon" if p == 11 else None)] for p in ids},
                  open(os.path.join(site, "data", "detail", "0.json"), "w"))
        shutil.rmtree(live); shutil.copytree(site, live)
        if edit_live: j = json.load(open(os.path.join(live, "data", name))); edit_live(j); json.dump(j, open(os.path.join(live, "data", name), "w"))
    def get(url):
        if "/builds/" not in url: return f"<html>{build} {data_url}/builds/{build}/</html>".encode()
        return open(os.path.join(live, "data", url.split(f"/builds/{build}/")[1].split("?")[0]), "rb").read()
    old = (C.get, C.N_RANDOM, {k: os.environ.get(k) for k in ("LQ_AREA_STATS", "LQ_DATA_URL", "LQ_AREAS", "LQ_TSUNAMI", "LQ_LIQUEFACTION", "LQ_CONSERVATION", "LQ_TRACKS", "LQ_WALK")})
    C.get, C.N_RANDOM = get, len(ids) - len(C.FIXED)
    for k in old[2]: os.environ.pop(k, None)
    os.environ.update(LQ_AREA_STATS=st, LQ_DATA_URL=data_url)
    try:
        def run():
            out = io.StringIO()
            with contextlib.redirect_stdout(out): code = C.main(site, "https://site.example")
            return code, out.getvalue()
        write(); code, out = run(); assert code == 0, out
        write(edit_live=lambda j: j["sa2"]["Alpha"].reverse()); code, out = run()
        assert code == 1 and "area_sa2.json: live copy differs from the build's" in out, out
        write(edit=lambda j: j["sa2"]["Alpha"].__setitem__(0, "1 employee.")); code, out = run()
        assert code == 1 and "SA2 'Alpha' lines" in out and "area_stats.parquet gives" in out, out
    finally:
        C.get, C.N_RANDOM = old[0], old[1]
        for k, v in old[2].items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v


def test_the_live_check_compares_tsunami_and_liquefaction_values_with_their_files():
    """T-134 (5 Dec): after a publish, check_live.py checks each sample parcel's tsunami zone and liquefaction class,
    shares and notes against LQ_TSUNAMI's and LQ_LIQUEFACTION's files (as it does the area and walking values); a
    parcel missing from a file must be empty on the map. Run against a stand-in site (curl replaced by local reads)."""
    import importlib, json, pandas as pd
    import check_live as C
    site, live = tempfile.mkdtemp(), tempfile.mkdtemp()
    build, data_url = "b123", "https://data.example"
    cols = ["c", "tsunami_zone", "tsunami_zone_pct", "tsunami_zone_note", "liq_class", "liq_pct", "liq_note",
            "cons_type", "cons_dist_m", "cons_pct", "cons_strip_m", "cons_note_map"]
    ids = C.FIXED + [11, 12, 13, 14, 15]
    good = {p: ["n", None, None, None, None, None, None, None, None, None, None, None] for p in ids}
    good[C.FIXED[0]] = ["n", "Red", 40.0, "zones note", None, None, None, "Marginal strip", 0.0, 0.0, 0.0, "cons note"]
    good[11] = ["n", "Outside", 2.5, "zones note", "Possible", 62.0, "liq note", "None within 5 km", None, 0.0, None, "far note"]
    good[12][1:] = [None] * 6 + ["Reserve", 352.0, 0.0, 1210.0, "res note"]
    tf, lf, cf = os.path.join(site, "t.parquet"), os.path.join(site, "l.parquet"), os.path.join(site, "c.parquet")
    pd.DataFrame(dict(parcel_id=[C.FIXED[0], 11, 12], cons_type=["Marginal strip", "None within 5 km", "Reserve"],
                      cons_dist_m=[0.0, None, 352.0], cons_pct=[0.0, 0.0, 0.0], cons_strip_m=[0.0, None, 1210.0],
                      cons_note=["full cons note", "full far note", "full res note"],
                      cons_note_map=["cons note", "far note", "res note"])).to_parquet(cf)
    import sys; sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import conservation
    rec = dict(conservation.SOURCE, fetched="2026-12-05T02:00:00Z", edited="2026-12-04")
    json.dump(dict(lands=rec), open(os.path.join(site, "build.json"), "w"))
    group = {"Conservation land (DOC)": conservation.page_note(rec)}
    pd.DataFrame(dict(parcel_id=[C.FIXED[0], 11], tsunami_zone=["Red", "Outside"], tsunami_zone_pct=[40.0, 2.54],
                      tsunami_zone_note=["zones note", "zones note"])).to_parquet(tf)
    pd.DataFrame(dict(parcel_id=[11], liq_class=["Possible"], liq_pct=[62.0], liq_note=["liq note"])).to_parquet(lf)
    def write(rows, groups=group):
        for d in (site, live):
            os.makedirs(os.path.join(d, "data", "detail"), exist_ok=True)
            open(os.path.join(d, "BUILD.txt"), "w").write(build)
            json.dump(dict(detail_fields=cols, group_notes=groups), open(os.path.join(d, "data", "meta.json"), "w"))
            json.dump({}, open(os.path.join(d, "data", "search.json"), "w"))
            json.dump({str(p): r for p, r in rows.items()}, open(os.path.join(d, "data", "detail", "0.json"), "w"))
    def get(url):
        if "/builds/" not in url: return f"<html>{build} {data_url}/builds/{build}/</html>".encode()
        return open(os.path.join(live, "data", url.split(f"/builds/{build}/")[1].split("?")[0]), "rb").read()
    old = (C.get, os.environ.get("LQ_TSUNAMI"), os.environ.get("LQ_LIQUEFACTION"), os.environ.get("LQ_DATA_URL"), os.environ.get("LQ_CONSERVATION"))
    n_random, C.N_RANDOM = C.N_RANDOM, len(ids)   # every parcel in the sample
    C.get = get; os.environ.update(LQ_TSUNAMI=tf, LQ_LIQUEFACTION=lf, LQ_DATA_URL=data_url, LQ_CONSERVATION=cf)
    import contextlib, io
    try:
        write(good)
        out = io.StringIO()
        with contextlib.redirect_stdout(out): assert C.main(site, "https://site.example") == 0, out.getvalue()
        for p, i, v, what in [(11, 4, "Unlikely", "liquefaction"), (C.FIXED[0], 2, 41.0, "tsunami"), (12, 1, "Red", "tsunami"),
                              (11, 6, "other note", "liquefaction"),
                              # T-139: conservation land's class, distances (a metre out), share and map note (the
                              # services' full note in its place fails too)
                              (12, 7, "Conservation area", "conservation land"), (12, 8, 354.0, "conservation land"),
                              (11, 8, 12.0, "conservation land"), (C.FIXED[0], 10, None, "conservation land"),
                              (C.FIXED[0], 9, 3.0, "conservation land"), (12, 11, "other", "conservation land"), (12, 11, "full res note", "conservation land"),
                              (13, 7, "Reserve", "conservation land")]:
            bad = {k: list(r) for k, r in good.items()}; bad[p][i] = v; write(bad)
            out = io.StringIO()
            with contextlib.redirect_stdout(out): assert C.main(site, "https://site.example") == 1
            assert f"FAIL parcel {p}: {what} values" in out.getvalue(), out.getvalue()
        for groups in ({}, {"Conservation land (DOC)": "DOC, fetched 2026-11-05"}):   # the page's group note: missing, or stale
            write(good, groups); out = io.StringIO()
            with contextlib.redirect_stdout(out): assert C.main(site, "https://site.example") == 1
            assert "FAIL conservation group note on the page" in out.getvalue(), out.getvalue()
    finally:
        C.get, C.N_RANDOM = old[0], n_random
        for k, v in zip(("LQ_TSUNAMI", "LQ_LIQUEFACTION", "LQ_DATA_URL", "LQ_CONSERVATION"), old[1:]):
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v



def test_the_live_check_compares_doc_tracks_with_their_file_and_the_group_note():
    """T-139: check_live.py checks each sample parcel's track class, distance (to the metre) and short note against
    LQ_TRACKS's file (a parcel missing from it must be empty on the map), and the page's DOC tracks group note against
    the build.json beside it."""
    import json, pandas as pd, sys, contextlib, io
    import check_live as C
    sys.path.insert(0, os.path.join(HERE, "..", "pipeline")); import tracks
    site, live, td = tempfile.mkdtemp(), tempfile.mkdtemp(), tempfile.mkdtemp()
    build, data_url = "b124", "https://data.example"
    cols = ["c", "track_type", "track_dist_m", "track_note_map"]
    ids = C.FIXED + [11, 12, 13]
    good = {p: ["n", None, None, None] for p in ids}
    good[C.FIXED[0]] = ["n", "Great Walk", 0.0, "G (Great Walk), at the parcel"]
    good[11] = ["n", "None within 5 km", None, None]
    good[12] = ["n", "Route", 352.0, "R (Route), 352 m"]
    tf = os.path.join(td, "parcel_tracks.parquet")
    pd.DataFrame(dict(parcel_id=[C.FIXED[0], 11, 12], track_type=["Great Walk", "None within 5 km", "Route"],
                      track_dist_m=[0.0, None, 352.0], track_name=["G", None, "R"], track_note=["full", "full", "full"],
                      track_note_map=["G (Great Walk), at the parcel", None, "R (Route), 352 m"])).to_parquet(tf)
    rec = dict(tracks.SOURCE, fetched="2026-12-05T02:00:00Z", edited="2026-12-04")
    json.dump(dict(tracks=rec), open(os.path.join(td, "build.json"), "w"))
    group = {"DOC tracks": tracks.page_note(rec)}
    def write(rows, groups=group):
        for d in (site, live):
            os.makedirs(os.path.join(d, "data", "detail"), exist_ok=True)
            open(os.path.join(d, "BUILD.txt"), "w").write(build)
            json.dump(dict(detail_fields=cols, group_notes=groups), open(os.path.join(d, "data", "meta.json"), "w"))
            json.dump({}, open(os.path.join(d, "data", "search.json"), "w"))
            json.dump({str(p): r for p, r in rows.items()}, open(os.path.join(d, "data", "detail", "0.json"), "w"))
    def get(url):
        if "/builds/" not in url: return f"<html>{build} {data_url}/builds/{build}/</html>".encode()
        return open(os.path.join(live, "data", url.split(f"/builds/{build}/")[1].split("?")[0]), "rb").read()
    keys = ("LQ_AREA_STATS", "LQ_DATA_URL", "LQ_AREAS", "LQ_TSUNAMI", "LQ_LIQUEFACTION", "LQ_CONSERVATION", "LQ_TRACKS", "LQ_WALK")
    old = (C.get, C.N_RANDOM, {k: os.environ.get(k) for k in keys})
    for k in keys: os.environ.pop(k, None)
    C.get, C.N_RANDOM = get, len(ids)
    os.environ.update(LQ_TRACKS=tf, LQ_DATA_URL=data_url)
    try:
        write(good); out = io.StringIO()
        with contextlib.redirect_stdout(out): assert C.main(site, "https://site.example") == 0, out.getvalue()
        for p, i, v in [(12, 1, "Tramping track"), (12, 2, 354.0), (C.FIXED[0], 2, 4.0), (11, 2, 10.0), (12, 3, "full"),
                        (13, 1, "Route")]:
            bad = {k: list(r) for k, r in good.items()}; bad[p][i] = v; write(bad)
            out = io.StringIO()
            with contextlib.redirect_stdout(out): assert C.main(site, "https://site.example") == 1
            assert f"FAIL parcel {p}: DOC tracks values" in out.getvalue(), out.getvalue()
        for groups in ({}, {"DOC tracks": "DOC Tracks, acquired 2026-11-05"}):
            write(good, groups); out = io.StringIO()
            with contextlib.redirect_stdout(out): assert C.main(site, "https://site.example") == 1
            assert "FAIL DOC tracks group note on the page" in out.getvalue(), out.getvalue()
    finally:
        C.get, C.N_RANDOM = old[0], old[1]
        for k, v in old[2].items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v

if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
