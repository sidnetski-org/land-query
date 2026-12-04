"""Tests for jobs, industry and new dwellings consented by area (T-139, on the T-132 ladder), on small made-up stand-ins
for Stats NZ's two tables; no network. Run: python3 test_area_stats.py"""
import json, os, sys, tempfile, zipfile
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import area_stats as S

# the ladder: five SA2s in two SA3s, two districts, one region. 100500 is in neither table's business rows.
LADDER = [("100100", "Alpha", "5001", "One"), ("100200", "Beta", "5001", "One"), ("100300", "Gamma", "5002", "Two"),
          ("100400", "Delta", "5002", "Two"), ("100500", "Inlet Epsilon", "5002", "Two")]


def mbs():
    rows = []
    for i, (sa2, name, sa3, sa3n) in enumerate(LADDER):
        for k in range(2):   # two meshblocks per SA2
            rows.append(dict(mb2023=f"{i}{k}", sa2_2023=sa2, sa2_name=name, sa3_2023=sa3, sa3_name=sa3n,
                             ta2023="001" if sa3 == "5001" else "002", ta_name="X District" if sa3 == "5001" else "Y District",
                             regc2023="01", region_name="Z Region"))
    return pd.DataFrame(rows)


def business_rows():
    r = []
    def add(area, year, ind, geo, ec): r.append(dict(anzsic06=ind, Area=area, year=year, geo_count=geo, ec_count=ec))
    for y, f in ((2026, 1.0), (2021, 0.5)):
        add("A100100", y, "Total", 30, 120 if y == 2026 else 100); add("A100100", y, "G", 9, int(60 * f)); add("A100100", y, "Q", 6, int(30 * f))
        add("A100100", y, "E", 6, int(15 * f)); add("A100100", y, "C", 3, int(9 * f)); add("A100100", y, "C11", 3, 9)
        add("A100200", y, "Total", 12, 40); add("A100200", y, "G", 6, 20); add("A100200", y, "Q", 3, "..")   # suppressed
        add("A100200", y, "M", 3, 0)
        add("A100300", y, "Total", "C", 50); add("A100300", y, "S", 3, 50)                                 # suppressed total
        add("A100400", y, "Total", 3, 6); add("A100400", y, "A", 3, 6)
        add("T001", y, "Total", 45, 170); add("T001", y, "G", 15, 80)
        add("T002", y, "Total", 57, 60); add("R01", y, "Total", 99, 230); add("RTotal", y, "Total", 99, 230)
        add("C07601", y, "Total", 3, 3)                                                                    # local board: not used
    return r


def months(a, b): return pd.date_range(a, b, freq="MS")


def dwelling_rows(codes=("100100", "100200", "100300", "100400"), start="2024-08-01", end="2026-10-01"):
    r = []
    for m in months(start, end):
        for c in codes:
            last = m >= pd.Timestamp("2025-11-01")
            h, a, t, ret = (2, 1, 0, 0) if last else (1, 0, 1, 0)
            if c == "100300": h, a, t, ret = (0, 0, 0, 1 if last else 0)
            r.append(dict(month=m.strftime("%Y-%m-%d"), SA2_code=c, SA2_name="n", territorial_authority="X District",
                          total_dwelling_units=h + a + t + ret, houses=h, apartments=a, retirement_village_units=ret,
                          townhouses_flats_units_other=t))
    return r


def write(d, name, rows):
    p = os.path.join(d, name); pd.DataFrame(rows).to_csv(p, index=False); return p


def stats(d, brows=None, drows=None):
    b = S.read_business(write(d, "geographic-units-by-industry-test.csv", brows or business_rows()))
    w = S.read_dwellings(write(d, "New dwellings consented by 2023 statistical area 2 (Monthly).csv", drows or dwelling_rows()))
    return S.area_stats(b, w, S.ladder(mbs()))


def row(df, level, code): return df[(df.level == level) & (df.code == code)].iloc[0].to_dict()


def test_sa2_jobs_are_stats_nz_figures_with_the_top_three_industries_and_the_five_year_change():
    with tempfile.TemporaryDirectory() as d: df, jm, wm = stats(d)
    r = row(df, "sa2", "100100")
    assert (r["employees"], r["business_units"], r["employees_prev"], r["jobs_basis"]) == (120, 30, 100, "Stats NZ")
    assert [r["top1_industry"], r["top2_industry"], r["top3_industry"]] == ["Retail trade", "Health care and social assistance", "Construction"]
    assert r["top1_share_pct"] == 50.0 and r["top1_employees"] == 60   # finer codes (C11) are not divisions
    t = S.jobs_text(r)
    assert t.startswith("120 employees in 30 business units (February 2026); February 2021: 100 employees in 30 units (employees up 20%).")
    assert "Most employees in: Retail trade (50%), health care and social assistance (25%), construction (12%)." in t
    assert (jm["year"], jm["prev_year"]) == (2026, 2021)


def test_a_change_in_percent_needs_enough_employees_to_mean_something():
    with tempfile.TemporaryDirectory() as d: df, _, _ = stats(d)
    t = S.jobs_text(row(df, "sa2", "100200"))   # 40 employees then: random rounding swamps a percentage
    assert "February 2021: 40 employees in 12 units." in t and "%)." in t and "up" not in t and "down" not in t


def test_a_suppressed_division_is_left_out_of_the_ranking_and_a_suppressed_total_gives_no_figure():
    with tempfile.TemporaryDirectory() as d: df, jm, _ = stats(d)
    r = row(df, "sa2", "100200")
    assert r["top1_industry"] == "Retail trade" and not isinstance(r["top2_industry"], str)   # Q is "..", M is 0: neither ranked
    assert r["industries_suppressed"] == 1
    g = row(df, "sa2", "100300")   # its business-unit total is "C"
    assert np.isnan(g["business_units"]) and S.jobs_text(g) is None and g["employees"] == 50
    assert jm["suppressed_cells"] == 4   # (Q and Total geo, both years)


def test_sa3_is_a_sum_of_rounded_sa2_figures_said_so_and_none_when_a_member_total_is_suppressed():
    with tempfile.TemporaryDirectory() as d: df, _, _ = stats(d)
    one = row(df, "sa3", "5001")
    assert (one["employees"], one["business_units"], one["jobs_basis"], one["jobs_sa2s"]) == (160, 42, "sum of SA2s", 2)
    assert one["top1_industry"] == "Retail trade" and one["top1_employees"] == 80 and one["top1_share_pct"] == 50.0
    assert "Health care" not in str(one["top2_industry"])   # suppressed in one of its SA2s: not ranked
    assert "Summed by land-query from 2 SA2 figures, each rounded by Stats NZ." in S.jobs_text(one)
    assert "from 1 SA2 figure, each" in S.jobs_text(dict(one, jobs_sa2s=1.0))
    two = row(df, "sa3", "5002")   # Gamma's total is suppressed: no sum, never a sum that silently skips it
    assert np.isnan(two["employees"]) and two["jobs_sa2s_suppressed"] == 1 and S.jobs_text(two) is None


def test_districts_regions_and_nz_take_stats_nz_own_figures_not_sums():
    with tempfile.TemporaryDirectory() as d: df, jm, _ = stats(d)
    x = row(df, "district", "001")
    assert (x["employees"], x["jobs_basis"], x["name"]) == (170, "Stats NZ", "X District")   # not 120 + 40
    assert row(df, "region", "01")["employees"] == 230 and row(df, "nz", "NZ")["employees"] == 230
    assert jm["sum_of_sa2_employees"] == 216 and jm["nz_employees"] == 230   # recorded beside each other


def test_an_sa2_missing_from_a_table_has_no_figure_and_is_counted_where_it_is_left_out():
    with tempfile.TemporaryDirectory() as d: df, jm, wm = stats(d)
    e = row(df, "sa2", "100500")   # in the ladder, in neither table
    assert np.isnan(e["employees"]) and S.jobs_text(e) is None and np.isnan(e["dw_total"]) and S.dwellings_text(e) is None
    assert jm["sa2_not_listed"] == ["100500"] and wm["sa2_not_listed"] == ["100500"]
    assert row(df, "sa3", "5002")["jobs_sa2s_missing"] == 1
    y = row(df, "district", "002")
    assert y["dw_total"] == 12 + 36 and y["dw_sa2s_missing"] == 1
    assert "1 SA2 not in Stats NZ's table left out." in S.dwellings_text(y)


def test_dwellings_twelve_month_periods_their_labels_kinds_and_exact_sums():
    with tempfile.TemporaryDirectory() as d: df, _, wm = stats(d)
    a = row(df, "sa2", "100100")
    assert (a["dw_total"], a["dw_houses"], a["dw_apartments"], a["dw_townhouses"], a["dw_retirement"]) == (36, 24, 12, 0, 0)
    assert (a["dw_total_prev"], a["dw_houses_prev"], a["dw_townhouses_prev"]) == (24, 12, 12)
    assert (a["dw_period"], a["dw_prev_period"]) == ("November 2025 to October 2026", "November 2024 to October 2025")
    assert (wm["last_month"], wm["dw_period"]) == ("October 2026", "November 2025 to October 2026")
    assert S.dwellings_text(a) == ("36 consented November 2025 to October 2026 (houses 24, apartments 12); 24 in the 12 "
                                   "months before (November 2024 to October 2025).")
    assert row(df, "nz", "NZ")["dw_total"] == 36 * 3 + 12 and row(df, "sa3", "5001")["dw_total"] == 72
    assert S.dwellings_text(dict(level="sa2", dw_total=0.0, dw_period="P", dw_total_prev=0.0, dw_prev_period="Q")) == \
        "None consented P; 0 in the 12 months before (Q)."


def test_an_sa2_without_all_twelve_months_or_with_a_suppressed_cell_has_no_figure_nor_have_the_areas_above_it():
    rows = [r for r in dwelling_rows() if not (r["SA2_code"] == "100200" and r["month"] == "2026-03-01")]
    with tempfile.TemporaryDirectory() as d: df, _, _ = stats(d, drows=rows)
    assert np.isnan(row(df, "sa2", "100200")["dw_total"]) and row(df, "sa2", "100200")["dw_total_prev"] == 24
    assert np.isnan(row(df, "sa3", "5001")["dw_total"]) and row(df, "sa3", "5001")["dw_sa2s_unknown"] == 1
    assert np.isnan(row(df, "nz", "NZ")["dw_total"]) and row(df, "nz", "NZ")["dw_total_prev"] > 0
    rows = dwelling_rows(); rows[-1]["houses"] = "S"
    with tempfile.TemporaryDirectory() as d: df, _, wm = stats(d, drows=rows)
    assert np.isnan(row(df, "sa2", rows[-1]["SA2_code"])["dw_total"]) and wm["suppressed_cells"] == 1


def test_a_code_not_in_the_ladder_stops_the_build_loudly():
    """The vintage check: our call is to stop, never to count or drop a code on other boundaries."""
    with tempfile.TemporaryDirectory() as d:
        for brows, drows, what in ((business_rows() + [dict(anzsic06="Total", Area="A363701", year=2026, geo_count=0, ec_count=0)], None, "business table"),
                                   (business_rows() + [dict(anzsic06="G", Area="A363701", year=2012, geo_count=3, ec_count=6)], None, "business table"),
                                   (None, dwelling_rows(codes=("100100", "363701")), "dwellings table")):
            try: stats(d, brows, drows); assert False, "an SA2 code not in the ladder must stop the build"
            except RuntimeError as e: assert what in str(e) and "363701" in str(e) and "SA2 2023" in str(e)


def test_a_zip_gives_the_2023_boundary_csv_and_never_writes_outside_its_folder():
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, "new-dwellings-consented-by-statistical-area-2-october-2026.zip")
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("New dwellings consented by 2026 statistical area 2 (Monthly).csv", "x")
            zf.writestr("../New dwellings consented by 2023 statistical area 2 (Monthly).csv",
                        pd.DataFrame(dwelling_rows()).to_csv(index=False))
        w = S.read_dwellings(z)
        assert len(w) == 27 * 4 and not os.path.exists(os.path.join(os.path.dirname(d), "New dwellings consented by 2023 statistical area 2 (Monthly).csv"))


def test_credits_name_stats_nz_the_licence_the_periods_once_and_what_is_not_given():
    with tempfile.TemporaryDirectory() as d:
        mb = os.path.join(d, "mb"); out = os.path.join(d, "out"); os.makedirs(mb)
        mbs().to_parquet(os.path.join(mb, "meshblocks.parquet"))
        b = write(d, "geographic-units-by-industry-test.csv", business_rows())
        w = write(d, "New dwellings consented by 2023 statistical area 2 (Monthly).csv", dwelling_rows())
        df, meta = S.build(mb, b, w, out)
        c = meta["credits"]
        for k, period in (("business", "At February 2026"), ("dwellings", "Building consents issued: October 2026")):
            assert "Source: Stats NZ" in c[k] and "https://creativecommons.org/licenses/by/4.0/" in c[k] and period in c[k]
            assert "Changed by land-query" in c[k]
        assert "randomly" in c["business"] and "not a dwelling built" in c["dwellings"]
        assert "Per 1,000 dwellings is not given" in c["dwellings"]
        assert sorted(os.listdir(out)) == ["area_stats.json", "area_stats.parquet"]
        df2, meta2 = S.load(out)
        t = S.sa2_table(df2, meta2)
        assert set(t["sa2"]) == {"100100", "100200", "100300", "100400"}   # 100500 has no figure at all
        a = t["sa2"]["100100"]
        assert a["jobs"]["period"] == "February 2026" and a["new_dwellings"]["period"] == "November 2025 to October 2026"
        assert a["new_dwellings"]["per_1000_dwellings"] is None and a["jobs"]["rounded"] is True
        assert "credit" not in json.dumps(a)   # the credit is once per answer, not per area
        json.dumps(t)   # plain JSON, no numpy values
        pd.read_parquet(os.path.join(out, "area_stats.parquet")).head(1).to_parquet(os.path.join(out, "area_stats.parquet"))
        try: S.load(out); assert False
        except RuntimeError as e: assert "not the file area_stats.json describes" in str(e)


def test_fetch_takes_a_local_zip_once_and_refuses_other_hosts_and_a_changed_release():
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, "geographic-units-test.zip")
        with zipfile.ZipFile(z, "w") as zf: zf.writestr("geographic-units-by-industry-test.csv", "a")
        out = os.path.join(d, "raw")
        p = S.fetch(z, out)
        rec = json.load(open(p + ".json"))
        assert rec["sha256"] == S.sha256(z) and rec["members"] == ["geographic-units-by-industry-test.csv"] and "Stats NZ" in rec["licence"]
        S.fetch(z, out)   # the same file again: fine
        with zipfile.ZipFile(z, "w") as zf: zf.writestr("geographic-units-by-industry-test.csv", "b")
        try: S.fetch(z, out); assert False, "a changed file under a fetched release's name must stop"
        except RuntimeError as e: assert "has changed" in str(e)
        for bad in ("https://example.com/x.zip", "http://www.stats.govt.nz/x.zip"):
            try: S.fetch(bad, out); assert False
            except RuntimeError as e: assert "only https addresses on stats.govt.nz" in str(e)


def test_the_command_line_builds_from_zips_end_to_end():
    import subprocess
    with tempfile.TemporaryDirectory() as d:
        mb = os.path.join(d, "mb"); os.makedirs(mb); mbs().to_parquet(os.path.join(mb, "meshblocks.parquet"))
        bz, dz = os.path.join(d, "b.zip"), os.path.join(d, "w.zip")
        with zipfile.ZipFile(bz, "w") as zf:
            zf.writestr("geographic-units-by-industry-and-statistical-area-2000-2026-descending-order-february-2026.csv",
                        pd.DataFrame(business_rows()).to_csv(index=False))
            zf.writestr("metadata.xlsx", "x")
        with zipfile.ZipFile(dz, "w") as zf:
            zf.writestr("New dwellings consented by 2023 statistical area 2 (Monthly).csv", pd.DataFrame(dwelling_rows()).to_csv(index=False))
        here = os.path.dirname(os.path.abspath(__file__))
        r = subprocess.run([sys.executable, os.path.join(here, "area_stats.py"), "build", mb, bz, dz, os.path.join(d, "out")],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        meta = json.load(open(os.path.join(d, "out", "area_stats.json")))
        assert meta["business"]["file"] == "b.zip" and meta["areas"] == dict(sa2=5, sa3=2, district=2, region=1, nz=1)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("ok", n)
