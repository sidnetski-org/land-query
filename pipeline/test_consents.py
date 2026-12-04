"""Tests for the consents layer (T-136) on a made-up council list, parcels and addresses (fixtures/consents); no
network access and no third-party packages needed (the shapely path is tested too when shapely is installed).
Run: python3 test_consents.py"""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import consents as C

HERE = os.path.dirname(os.path.abspath(__file__))
LIST = os.path.join(HERE, "fixtures", "consents", "testville_list.csv")
X0, Y0 = 1_000_000, 5_000_000


def box(x0, y0, x1, y1): return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def rows(): return C.read_csv(LIST)


# four 20 m x 40 m lots side by side in Testville; one lot in Otherton with lot 4's street address and appellation
PARCELS = [(1, "Lot 1 DP 900001", "Testville District", box(X0, Y0, X0 + 20, Y0 + 40)),
           (2, "Lot 2 DP 900001", "Testville District", box(X0 + 20, Y0, X0 + 40, Y0 + 40)),
           (3, "Lot 3 DP 900001", "Testville District", box(X0 + 40, Y0, X0 + 60, Y0 + 40)),
           (4, "Lot 4 DP 900001", "Testville District", box(X0 + 60, Y0, X0 + 80, Y0 + 40)),
           (9, "Lot 4 DP 900001", "Otherton District", box(X0 + 900, Y0, X0 + 920, Y0 + 40))]


def addr(full, x, ta="Testville District", town="Testville"):
    return dict(full_address=full, territorial_authority=ta, suburb_locality=town, town_city=town, x=X0 + x, y=Y0 + 5)


ADDRESSES = [addr("10 Example Street, Testville", 10), addr("1/12 Example Street, Testville", 25),
             addr("2/12 Example Street, Testville", 35), addr("14 Example Road, Testville", 70),
             addr("14 Example Road, Otherton", 910, "Otherton District", "Otherton")]
AREAS = [dict(parcel_id=p, sa2_2023=s, sa2_name=n, ta_name="Testville District", region_name="Testshire Region")
         for p, s, n in ((1, "100100", "Example North"), (2, "100100", "Example North"),
                         (3, "100200", "Example South"), (4, "100200", "Example South"))]


def finder(parcels=PARCELS, addresses=ADDRESSES): return C.ParcelFinder(parcels, addresses, use_shapely=False)


def matched(source_date="2026-11-30", rs=None):
    df, loc, _ = C.normalise(rs if rs is not None else rows(), "fixture", source_date)
    return C.match(df, loc, finder())


def by_number(rs): return {r["consent_number"]: r for r in rs}

# ---------------------------------------------------------------- reading a list


def test_a_list_reads_into_the_schema_without_people():
    out, loc, problems = C.normalise(rows(), "fixture", "30/11/2026")
    assert all(list(r) == C.COLUMNS for r in out)
    assert len(out) == 7 and problems["no_number"] == 1 and problems["rows"] == 8, problems
    flat = json.dumps(out) + json.dumps(loc)
    for word in ("Person", "000 000", "Description", "wood burner", "Alterations"):
        assert word not in flat, word   # names, phones and the council's free text are not kept
    C.assert_no_personal(out)


def test_fields_are_normalised():
    d = by_number(C.normalise(rows(), "fixture", "2026-11-30")[0])
    r = d["BC 2026/0001"]
    assert (r["consent_id"], r["consent_type"], r["status"], r["value_nzd"]) == ("fixture:BC 2026/0001", "building", "issued", 450000)
    assert (r["lodged_date"], r["decision_date"], r["ccc_date"]) == ("2026-11-02", "2026-11-20", None)
    assert (r["work_class"], r["building_use"]) == ("new_building", "dwelling")
    assert d["BC 2026/0002"]["work_class"] == "addition_alteration"
    s = d["RC 2026/0100"]
    assert (s["consent_type"], s["work_class"], s["value_nzd"]) == ("resource_subdivision", "subdivision", None)
    assert (d["RC 2026/0101"]["consent_type"], d["RC 2026/0101"]["building_use"]) == ("resource_land_use", "multi_unit_dwelling")
    assert d["BC 2026/0003"]["work_class"] == "solid_fuel_heater" and d["BC 2026/0003"]["lodged_date"] == "2026-11-05"
    assert [d["BC 2026/0004"][k] for k in ("status", "work_class", "ccc_date")] == ["ccc_issued", "demolition", "2026-11-28"]


def test_unknown_types_and_statuses_are_counted_not_guessed():
    out, _, problems = C.normalise(rows(), "fixture", "2026-11-30")
    r = by_number(out)["BC 2026/0005"]
    assert (r["consent_type"], r["status"], r["work_class"]) == ("other", "unknown", "pool")
    assert problems["unknown_type"] == 1 and problems["unknown_status"] == 1


def test_type_words_match_whole_words_only():
    t = C.COUNCILS["fixture"]["types"]
    assert C._lookup("rc sub", t) == "resource_subdivision" and C._lookup("BC amendment", t) == "building"
    assert C._lookup("BCA", t) is None and C._lookup("", t) is None


def test_a_mapping_that_reads_a_personal_column_fails():
    for header in ("Applicant", "Owner Postal Address", "Agent Email", "Officer comments"):
        bad = {"x": dict(C.COUNCILS["fixture"], fields=dict(C.COUNCILS["fixture"]["fields"], description=header))}
        try: C.normalise(rows(), "x", "2026-11-30", councils=bad)
        except ValueError as e: assert header in str(e)
        else: raise AssertionError(f"a mapping reading {header!r} was accepted")


def test_a_list_without_a_date_fails():
    try: C.normalise(rows(), "fixture", "last week")
    except ValueError: pass
    else: raise AssertionError("accepted")


def test_a_repeated_consent_in_one_list_keeps_its_last_row():
    r = rows(); dup = dict(r[0], Status="CCC Issued")
    out, loc, p = C.normalise(r + [dup], "fixture", "2026-11-30")
    assert p["duplicate_rows"] == 1 and len(out) == len(loc) == 7
    assert by_number(out)["BC 2026/0001"]["status"] == "ccc_issued"


def test_dates_and_money():
    assert [C.iso_date(v) for v in ["2026-11-02", "2/11/2026", "02-11-2026", "2 Nov 2026", "2026-11-02T00:00:00",
                                    "2/11/26", "", None, "soon", "31/02/2026"]] == ["2026-11-02"] * 6 + [None] * 4
    assert [C.money(v) for v in ["$450,000", "85000.4", "NZD 1,000", 0, "", "n/a", -5, None]] == \
        [450000, 85000, 1000, None, None, None, None, None]


def test_the_word_none_is_a_value_not_an_empty_cell():
    # regression: "none" was read as empty, so match_method "none" vanished when the store was read back
    assert not C._blank("none") and C._blank(" ") and C._blank("NaN") and C._blank(None) and C._blank(float("nan"))


def test_contact_details_in_a_location_are_dropped():
    assert C.clean_location("10 Example St call 000 000 0101") is None and C.clean_location("a@b.nz") is None
    assert C.clean_location(" 10  Example St ") == "10 Example St" and C.clean_location(float("nan")) is None


def test_the_privacy_check_catches_extra_columns_contacts_and_odd_values():
    good = matched()
    assert C.assert_no_personal(good)
    for change in (dict(applicant="X"), dict(match_note="ring 000 000 0101"), dict(match_note="x@y.co.nz"),
                   dict(status="approved-ish"), dict(work_class="house")):
        bad = [dict(good[0], **change)] + good[1:]
        try: C.assert_no_personal(bad)
        except AssertionError: continue
        raise AssertionError(f"passed: {change}")


def test_parcel_ids_that_look_like_phone_numbers_pass_the_privacy_check():
    r = dict(matched()[0], parcel_ids="6412345 0212345")
    assert C.assert_no_personal([r])
    try: C.assert_no_personal([dict(r, parcel_ids="call 000 000 0101")])
    except AssertionError: pass
    else: raise AssertionError("text in parcel_ids passed")


def test_a_row_outside_the_schema_cannot_be_made():
    try: C.row(consent_id="a", owner="X")
    except KeyError: pass
    else: raise AssertionError("accepted")


def test_coordinates_outside_new_zealand_or_missing_are_ignored():
    assert C.nztm(174.7, -41.3, "nztm") == dict(x=None, y=None) and C.nztm("", "", "nztm") == dict(x=None, y=None)
    assert C.nztm("1000050", "5000005", "nztm") == dict(x=1000050.0, y=5000005.0)

# ---------------------------------------------------------------- addresses and appellations


def test_addresses_parse():
    a = C.parse_address("2/14a Example St., Testville 5010")
    assert (a["unit"], a["number"], a["street"], a["rest"]) == ("2", "14A", "EXAMPLE STREET", {"TESTVILLE"})
    b = C.parse_address("Flat 3, 7 St Albans Ave")
    assert (b["unit"], b["street"]) == ("3", "SAINT ALBANS AVENUE")
    assert C.parse_address("12-14 Example Rd")["number"] == "12"
    assert C.parse_address("3/12-14 Example Rd")["number"] == "12"
    assert C.parse_address("5 The Terrace")["street"] == "THE TERRACE"
    assert C.parse_address("5 Mt Eden Rd")["street"] == "MOUNT EDEN ROAD"
    assert C.parse_address("Example Road") is None and C.parse_address(None) is None


def test_appellations_expand():
    assert C.appellations("Lot 1-3 DP 12345") == ["LOT 1 DP 12345", "LOT 2 DP 12345", "LOT 3 DP 12345"]
    assert C.appellations("Lots 1 & 2 DP 500, Pt Lot 4 DP 600") == ["LOT 1 DP 500", "LOT 2 DP 500", "PART LOT 4 DP 600"]
    assert C.appellations("Sec 12 SO 3456") == ["SECTION 12 SO 3456"]
    assert C.appellations("lot 7 d.p. 88") == ["LOT 7 DP 88"] and C.appellations("Lot 7 DP88") == ["LOT 7 DP 88"]
    assert C.appellations("Lot 1-900 DP 5") == ["LOT 1-900 DP 5"]   # an implausible range is not expanded
    assert C.appellations("Section 5 Block II Mangaroa SD") == ["SECTION 5 BLOCK II MANGAROA SD"]
    assert C.appellations("") == [] and C.norm_appellation("Lot 2 DP 900001") == "LOT 2 DP 900001"

# ---------------------------------------------------------------- matching


def test_each_consent_finds_its_parcel_by_the_first_method_that_works():
    d = by_number(matched())
    got = {n: (r["parcel_id"], r["match_method"]) for n, r in d.items()}
    assert got == {"BC 2026/0001": (1, "address"), "BC 2026/0002": (2, "address"), "BC 2026/0003": (3, "appellation"),
                   "RC 2026/0100": (4, "address"), "RC 2026/0101": (3, "coordinates"), "BC 2026/0004": (1, "address"),
                   "BC 2026/0005": (None, "none")}, got
    assert d["BC 2026/0001"]["match_note"] is None   # address and appellation agree
    note = d["BC 2026/0005"]["match_note"]
    assert "not in LINZ's addresses" in note and "legal description not in the index" in note
    C.assert_no_personal(list(d.values()))


def test_matching_stays_in_the_councils_district():
    # 14 Example Road and Lot 4 DP 900001 exist in Otherton too (parcel 9); the Testville consent gets parcel 4 only
    assert by_number(matched())["RC 2026/0100"]["parcel_ids"] == "4"


def test_a_unit_not_in_linz_falls_back_to_the_building_number():
    f = finder()
    assert f.at_address("3/12 Example St", "Testville District") == ([2], "address_base_number", None)
    assert f.at_address("12 Example St", "Testville District") == ([2], "address_base_number", None)
    assert f.at_address("2/12 Example St", "Testville District") == ([2], "address", None)
    assert f.at_address("Flat 1, 10 Example Street", "Testville District") == ([1], "address_base_number", None)


def test_a_disagreement_between_methods_is_noted_and_the_first_stands():
    out, loc, _ = C.normalise(rows()[:1], "fixture", "2026-11-30")
    loc[0]["appellation"] = "Lot 2 DP 900001"   # the address says lot 1
    r = C.match(out, loc, finder())[0]
    assert (r["parcel_id"], r["match_method"], r["match_note"]) == (1, "address", "appellation found another parcel")


def test_a_multi_lot_consent_lists_every_parcel():
    f = finder()
    assert f.at_appellation("Lots 1-2 DP 900001", "Testville District") == ([1, 2], None)
    out, loc, _ = C.normalise(rows()[2:3], "fixture", "2026-11-30")
    loc[0]["appellation"] = "Lot 3-4 DP 900001"
    r = C.match(out, loc, f)[0]
    assert (r["parcel_id"], r["parcel_ids"]) == (3, "3 4")


def test_an_ambiguous_address_is_left_unmatched_unless_the_town_decides():
    extra = ADDRESSES + [addr("10 Example Street, Upper Testville", 50, town="Upper Testville")]
    f = finder(addresses=extra)
    pids, m, note = f.at_address("10 Example St", "Testville District")
    assert pids == [] and m is None and "2 parcels" in note
    assert f.at_address("10 Example St, Upper Testville", "Testville District") == ([3], "address", None)


def test_coordinates_in_another_district_do_not_match():
    out, loc, _ = C.normalise(rows()[4:5], "fixture", "2026-11-30")
    loc[0].update(x=X0 + 910, y=Y0 + 5, address=None)   # Otherton's parcel
    r = C.match(out, loc, finder())[0]
    assert r["match_method"] == "none" and r["parcel_id"] is None and "coordinates in no parcel" in r["match_note"]


def test_points_in_holes_and_second_parts_are_handled():
    ring = box(0, 0, 100, 100); hole = box(40, 40, 60, 60); far = box(500, 500, 510, 510)
    p = C.PointIndex([[[ring, hole], [far]]], use_shapely=False)   # a multipolygon: rings of two polygons
    assert p.holding(10, 10) == [0] and p.holding(50, 50) == [] and p.holding(505, 505) == [0] and p.holding(200, 200) == []


def test_the_shapely_path_agrees_with_the_plain_one():
    try: from shapely.geometry import Polygon
    except ImportError: print("  (shapely not installed: skipped)"); return
    sp = [(i, a, d, Polygon(g)) for i, a, d, g in PARCELS]
    f = C.ParcelFinder(sp, ADDRESSES, use_shapely=True)
    out, loc, _ = C.normalise(rows(), "fixture", "2026-11-30")
    assert C.match(out, loc, f) == C.match(out, loc, finder())

# ---------------------------------------------------------------- the store, roll-ups and alerts


def test_merge_keeps_first_seen_and_takes_newer_fields():
    first = matched("2026-11-30")
    later = rows(); later[0] = dict(later[0], Status="CCC Issued", CCC="03/12/2026", Value="")
    later.append(dict(later[1], **{"Consent No": "BC 2026/0009"}))
    s = by_number(C.merge(first, matched("2026-12-07", later)))
    assert len(s) == 8
    r = s["BC 2026/0001"]
    assert (r["status"], r["ccc_date"], r["first_seen"], r["source_date"]) == ("ccc_issued", "2026-12-03", "2026-11-30", "2026-12-07")
    assert r["value_nzd"] == 450000   # an empty value in the newer list does not erase the known one
    assert s["BC 2026/0009"]["first_seen"] == "2026-12-07"


def test_an_older_list_changes_nothing():
    new = matched("2026-12-07")
    old = matched("2026-11-01"); old[0] = dict(old[0], status="lodged")
    s = by_number(C.merge(new, old))
    assert s["BC 2026/0001"]["status"] == "issued" and s["BC 2026/0001"]["first_seen"] == "2026-12-07"


def test_a_newer_list_that_cannot_be_placed_keeps_the_known_parcel():
    first = matched("2026-11-30")
    later = matched("2026-12-07"); i = next(i for i, r in enumerate(later) if r["consent_number"] == "BC 2026/0001")
    later[i] = dict(later[i], parcel_id=None, parcel_ids=None, match_method="none", match_note="no location")
    r = by_number(C.merge(first, later))["BC 2026/0001"]
    assert (r["parcel_id"], r["match_method"], r["match_note"]) == (1, "address", None)


def test_rollup_counts_issued_consents_by_area_and_week():
    store = [dict(c, status="issued") if c["consent_number"] == "BC 2026/0005" else c for c in matched()]
    r = C.rollup(store, AREAS)
    k = {(a["level"], a["code"], a["week"], a["consent_type"], a["work_class"]): a for a in r}
    a = k[("sa2", "100100", "2026-11-16", "building", "new_building")]   # 0001: issued Fri 20 Nov
    assert (a["consents"], a["value_nzd"], a["with_value"], a["area_name"]) == (1, 450000, 1, "Example North")
    d = k[("sa2", "100100", "2026-06-15", "building", "demolition")]
    assert (d["consents"], d["value_nzd"], d["with_value"]) == (1, None, 0)
    assert not any(a["consent_type"] == "resource_subdivision" for a in r)   # lodged: not counted
    tot = lambda lvl: sum(a["consents"] for a in r if a["level"] == lvl)
    assert (tot("sa2"), tot("district"), tot("region")) == (5, 6, 5)   # the unplaced pool counts by its council only
    assert {a["code"] for a in r if a["level"] == "district"} == {"Testville District"}
    assert sum(a["consents"] for a in C.rollup(matched(), AREAS) if a["level"] == "district") == 5   # unknown status: out


def test_week_starts_on_monday():
    assert [C.week_of(d) for d in ("2026-11-16", "2026-11-22", "2026-11-23")] == ["2026-11-16", "2026-11-16", "2026-11-23"]


def test_alert_takes_the_weeks_new_consents_in_the_subscribers_areas():
    store = C.merge(matched("2026-11-23"), matched("2026-11-30"))   # all first seen 23 Nov
    late = [dict(rows()[0], **{"Consent No": "BC 2026/0010", "Value": "30000"})]
    store = C.merge(store, matched("2026-12-02", late))
    a = C.alert(store, AREAS, dict(sa2=["100100"]), "2026-12-07")
    assert [r["consent_number"] for r in a] == ["BC 2026/0010"] and "parcel_id" not in a[0]
    assert C.alert(store, AREAS, dict(sa2=["100200"]), "2026-12-07") == []
    assert C.alert(store, AREAS, dict(sa2=["100100"], min_value_nzd=50000), "2026-12-07") == []
    wk = C.alert(store, AREAS, dict(districts=["Testville District"], parcel_level=True), "2026-11-30")
    assert len(wk) == 7 and "parcel_id" in wk[0]   # the unplaced consent comes by its council
    pools = C.alert(store, AREAS, dict(districts=["Testville District"], work_classes=["pool"]), "2026-11-30")
    assert [r["consent_number"] for r in pools] == ["BC 2026/0005"]
    assert C.alert(store, AREAS, dict(districts=["Testville District"]), "2026-11-23") == []   # the window ends before today


def test_the_command_line_runs_end_to_end_on_csv():
    with tempfile.TemporaryDirectory() as t:
        p = lambda n: os.path.join(t, n)
        assert C.main(["", "normalise", LIST, "fixture", "2026-11-30", p("list.csv")]) == 0
        # matching needs the national parquet files (pandas, shapely); here the matched list is made in Python
        lst, loc = C.read_csv(p("list.csv")), C.read_csv(p("list.locations.csv"))
        assert lst == C.normalise(rows(), "fixture", "2026-11-30")[0]
        C.write_csv(C.match(lst, loc, finder()), p("m.csv"), C.COLUMNS)
        C.write_csv(AREAS, p("areas.csv"), list(AREAS[0]))
        assert C.main(["", "merge", p("store.csv"), p("m.csv"), p("store.csv")]) == 0
        assert C.read_csv(p("store.csv")) == C.merge([], matched())
        assert C.main(["", "rollup", p("store.csv"), p("areas.csv"), p("roll.csv")]) == 0
        open(p("sub.json"), "w").write('{"districts": ["Testville District"], "today": "2026-12-01"}')
        assert C.main(["", "alert", p("store.csv"), p("areas.csv"), p("sub.json"), p("out.csv")]) == 0
        text = open(p("out.csv")).read()
        assert text.startswith("# Information only") and text.count("fixture:") == 7
        assert "Person" not in text and "000 000" not in text and "parcel_id" not in text


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
