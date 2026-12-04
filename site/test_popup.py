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
        "process.stdout.write(JSON.stringify({out: calls.map(([f, ...a]) => eval(f)(...a)), credit: AREA_CREDIT}));\n"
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


def test_decile_meanings_say_what_a_decile_is():
    """Review finding 9 (NZDep2023 FAQ, 17 Nov 2026): a decile ranks the small area (SA1) against all others, 1 least
    to 10 most deprived, with about a tenth of people in areas of each decile; relative, not absolute; it describes
    the area, not anyone in it. Before, "among the 20% most deprived areas" read as a share of areas."""
    m = area_text.nzdep_meaning
    assert m(1).startswith("Decile 1 of 10 (1 least, 10 most deprived): this small area (SA1) ranked against all others")
    assert m(9).startswith("Decile 9 of 10 ")
    for d in range(1, 11):
        t = m(d)
        assert "about a tenth of people live in areas of each decile" in t and "Relative, not absolute" in t, t
        assert "not this parcel or anyone in it" in t and "% least" not in t and "% most" not in t, t
    assert all(m(d) is None for d in (None, 0, 11, float("nan"), True))


def test_the_credit_uses_stats_nzs_words_for_adapted_data_and_says_what_land_query_changed():
    """Review finding 8 (Stats NZ copyright page, checked 5 Dec 2026): the "based on" form for adapted data, the
    licence's link, NZDep2023's authors at Otago with its page, and that the decile was placed on parcels by
    land-query, whose plain-language meaning it is."""
    c = area_text.NZDEP_CREDIT
    assert c.startswith("This work is based on Stats NZ's data which are licensed by Stats NZ for reuse under the "
                        "Creative Commons Attribution 4.0 International licence (https://creativecommons.org/licenses/by/4.0/)")
    assert "NZDep2023, by Atkinson, Salmond and Crampton, University of Otago, CC BY 4.0" in c
    assert "(https://www.otago.ac.nz/wellington/research/groups/research-groups-in-the-department-of-public-health/hirp/socioeconomic-deprivation-indexes)" in c
    assert "land-query placed the areas and the decile on parcels" in c and "the plain-language meaning is land-query's" in c


def test_the_panel_shows_sa2_town_district_and_decile_with_its_meaning_and_credit():
    if not node(): return
    r = dict(sa2_name="Kelburn", urban_rural_name="Wellington", territorial_authority="Wellington City", nzdep_decile=2)
    html = run_area_js([["areaItems", r]])["out"][0]
    for part in ("Neighbourhood (Stats NZ SA2)</dt><dd>Kelburn", "Town (Stats NZ urban or rural area)</dt><dd>Wellington",
                 "District</dt><dd>Wellington City", "Deprivation of the immediate area (NZDep2023, by SA1)</dt><dd>2 of 10",
                 "Decile 2 of 10 (1 least, 10 most deprived): this small area (SA1)", "This work is based on Stats NZ's data",
                 "Atkinson, Salmond and Crampton, University of Otago, CC BY 4.0", "the plain-language meaning is land-query's"):
        assert part in html.replace("&#39;", "'"), (part, html)
    # the credit's addresses are links in the panel (the long Otago one shows its site)
    assert '<a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener">creativecommons.org/licenses/by/4.0</a>' in html
    assert '<a href="https://www.otago.ac.nz/wellington/research/groups/research-groups-in-the-department-of-public-health/hirp/socioeconomic-deprivation-indexes" target="_blank" rel="noopener">otago.ac.nz</a>' in html
    assert html.startswith('<dt class="grp">Area</dt>')


def test_the_panel_area_block_is_left_out_or_cut_down_when_the_parcel_lacks_values():
    if not node(): return
    none, names_only, bad = run_area_js([["areaItems", dict(territorial_authority="Kāpiti Coast District")],
                                         ["areaItems", dict(sa2_name="Ōtaki", nzdep_decile=None)],
                                         ["areaItems", dict(sa2_name="A", nzdep_decile=0)]])["out"]
    assert none == ""                                   # no area placement: no Area group (the district is in the heading)
    assert "Ōtaki" in names_only and "NZDep2023)" not in names_only and "Stats NZ" in names_only
    assert "of 10" not in bad                           # a decile out of 1 to 10 is not shown


ST = dict(sa2={"Kelburn": ["120 employees in 30 business units (February 2026).", "None consented P."],
               "Aro Valley": [None, "4 consented P."], "<b>": ["<script>x</script>", None]},
          credits=["Jobs and business units: Source: Stats NZ, business demography (https://creativecommons.org/licenses/by/4.0/).",
                   "New dwellings consented: Source: Stats NZ, Building consents issued."])


def test_the_panel_shows_the_sa2_jobs_and_new_dwellings_lines_with_each_credit_once():
    """T-139: the lines and credits are pipeline/area_stats.py's (the map has no wording of its own for them); a source's
    credit shows only when its line does, once, after the NZDep credit."""
    if not node(): return
    full, one, none, nost, esc_ = run_area_js([["areaItems", dict(sa2_name="Kelburn", nzdep_decile=2), ST],
                                               ["areaItems", dict(sa2_name="Aro Valley"), ST],
                                               ["areaItems", dict(sa2_name="Thorndon"), ST],
                                               ["areaItems", dict(sa2_name="Kelburn")],
                                               ["areaItems", dict(sa2_name="<b>"), ST]])["out"]
    assert "Jobs in this neighbourhood (Stats NZ, by SA2)</dt><dd>120 employees in 30 business units (February 2026).</dd>" in full
    assert "New dwellings consented in this neighbourhood (Stats NZ, by SA2)</dt><dd>None consented P.</dd>" in full
    assert full.count("Source: Stats NZ, business demography") == 1 and full.count("Building consents issued") == 1
    assert full.index("This work is based on Stats NZ") < full.index("Jobs and business units: Source")
    assert '<a href="https://creativecommons.org/licenses/by/4.0/"' in full.split("Jobs and business units")[1]
    assert "Jobs in this" not in one and "4 consented P." in one and "business demography" not in one and "Building consents" in one
    assert "Jobs in" not in none and "Stats NZ, business" not in none and "Building consents" not in none   # no line, no credit
    assert "Jobs in" not in nost                                         # the file not loaded (or failed): the rest as before
    assert "<script>" not in esc_ and "&lt;script&gt;" in esc_ and "<dd>&lt;b&gt;</dd>" in esc_


def test_an_sa2_named_like_an_object_property_shows_no_lines():
    if not node(): return
    out = run_area_js([["areaItems", dict(sa2_name="constructor"), ST], ["areaItems", dict(sa2_name="__proto__"), ST]])["out"]
    assert all("Jobs in" not in h and "New dwellings" not in h for h in out)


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
    assert "areaItems(r, st)" in body and "nzdep_decile" not in body

if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
