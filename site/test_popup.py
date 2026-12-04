"""Tests for the map panel's area block (T-132 step 2b) that need only node: run map.js's area part as it is and check
it against service/area_text.py, the wording the query services give. Run: python3 site/test_popup.py
(site/test_site.py runs these too)."""
import json, os, re, shutil, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "service"))
import area_text


def run_area_js(calls):
    """Evaluate map.js's esc and its area part (between '// ---- area' and '// ---- end area') in node; calls is a
    list of [function name, argument]; returns their results."""
    src = open(os.path.join(HERE, "map.js"), encoding="utf-8").read()
    esc = re.search(r"^const esc = .*$", src, re.M).group(0)
    part = re.search(r"^// ---- area \(T-132.*?^// ---- end area$", src, re.M | re.S).group(0)
    prog = esc + "\n" + part + "\nconst calls = " + json.dumps(calls) + ";\n" + \
        "process.stdout.write(JSON.stringify({out: calls.map(([f, a]) => eval(f)(a)), credit: AREA_CREDIT}));\n"
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def node():
    if shutil.which("node"): return True
    print("SKIPPED without node"); return False


def test_the_map_and_the_query_services_give_the_same_decile_meaning_and_credit():
    if not node(): return
    ds = list(range(0, 12)) + [None, 3.0, "7", True, ""]
    got = run_area_js([["nzdepMeaning", d] for d in ds])
    py = [None if isinstance(d, str) and not d else area_text.nzdep_meaning(int(d) if isinstance(d, str) else d) for d in ds]
    assert got["out"] == py, list(zip(ds, got["out"], py))
    assert got["credit"] == area_text.NZDEP_CREDIT


def test_the_map_and_the_query_services_accept_the_same_deciles():
    """Review finding 15: one rule in all three copies (area_text, map.js, the Worker; test_area_worker checks the last)."""
    if not node(): return
    ds = [None, 0, 1, 10, 11, -3, 3.0, 5.7, "7", "", " ", "x", True, False, [], {}]
    got = run_area_js([["nzdepDecile", d] for d in ds])["out"]
    assert got == [area_text.nzdep_decile(d) for d in ds], list(zip(ds, got))


def test_an_odd_decile_never_stops_the_area_summary():
    """Review finding 15: int(NaN) used to raise in area_summary; now NaN, infinity and 12 are no decile."""
    for d in (float("nan"), float("inf"), 12, "12", ""):
        a = area_text.area_summary(dict(sa2_name="Kelburn", nzdep_decile=d))
        assert a["nzdep_decile"] is None and a["nzdep_meaning"] is None and a["sources"] == ["meshblocks"], (d, a)
    assert area_text.area_summary(dict(nzdep_decile=float("nan"))) is None
    assert area_text.area_summary(dict(nzdep_decile=7.0))["nzdep_decile"] == 7


def test_decile_meanings_read_from_both_ends():
    m = area_text.nzdep_meaning
    assert m(1).startswith("Decile 1 of 10: among the 10% least deprived areas in New Zealand.")
    assert "50% least" in m(5) and "50% most" in m(6) and "10% most" in m(10) and "20% most" in m(9)
    assert all(m(d) is None for d in (None, 0, 11, float("nan"), True))
    assert all("never this parcel" in m(d) for d in range(1, 11))   # an area's people, not a parcel's (SOURCES.md)


def test_the_panel_shows_sa2_town_district_and_decile_with_its_meaning_and_credit():
    if not node(): return
    r = dict(sa2_name="Kelburn", urban_rural_name="Wellington", territorial_authority="Wellington City", nzdep_decile=2)
    html = run_area_js([["areaItems", r]])["out"][0]
    for part in ("Neighbourhood (Stats NZ SA2)</dt><dd>Kelburn", "Town (Stats NZ urban or rural area)</dt><dd>Wellington",
                 "District</dt><dd>Wellington City", "Deprivation of the immediate area (NZDep2023, by SA1)</dt><dd>2 of 10",
                 "among the 20% least deprived areas", "Stats NZ", "University of Otago (Atkinson, Salmond, Crampton, Viggers and Lacey), CC BY 4.0", "Changed by land-query"):
        assert part in html.replace("&#39;", "'"), (part, html)
    assert html.startswith('<dt class="grp">Area</dt>')


def test_the_panel_area_block_is_left_out_or_cut_down_when_the_parcel_lacks_values():
    if not node(): return
    none, names_only, bad = run_area_js([["areaItems", dict(territorial_authority="Kāpiti Coast District")],
                                         ["areaItems", dict(sa2_name="Ōtaki", nzdep_decile=None)],
                                         ["areaItems", dict(sa2_name="A", nzdep_decile=0)]])["out"]
    assert none == ""                                   # no area placement: no Area group (the district is in the heading)
    assert "Ōtaki" in names_only and "NZDep2023)" not in names_only and "Stats NZ" in names_only
    assert "of 10" not in bad                           # a decile out of 1 to 10 is not shown


def test_area_names_are_escaped_in_the_panel():
    if not node(): return
    html = run_area_js([["areaItems", dict(sa2_name='<img src=x onerror=alert(1)>', nzdep_decile=5)]])["out"][0]
    assert "<img" not in html and "&lt;img" in html


def test_the_decile_is_shown_once_in_the_panel():
    """The decile is in the panel's Area group only. Since review finding 7 it is no longer a colour measure, so the
    measures loop has nothing to skip and must not name it."""
    src = open(os.path.join(HERE, "map.js"), encoding="utf-8").read()
    body = src[src.index("async function select(hit)"):]
    body = body[:body.index("\n// ---- pan and zoom")]
    assert "areaItems(r)" in body and "nzdep_decile" not in body

if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
