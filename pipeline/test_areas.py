"""Tests for the area ladder (T-132) on made-up areas; no network. Run: python3 test_areas.py"""
import os, sys, tempfile
import numpy as np, pandas as pd, shapely
from shapely.geometry import box
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import areas as A


def mbs():
    """Four meshblocks in two SA1s, two SA2s, one district and region; the fourth far away."""
    rows = []
    for i, (g, sa1, sa2) in enumerate([(box(0, 0, 10, 10), "100", "9001"), (box(10, 0, 20, 10), "100", "9001"),
                                       (box(0, 10, 20, 20), "200", "9002"), (box(5000, 0, 5010, 10), "200", "9002")]):
        rows.append(dict(mb2023=f"000{i}", sa1_2023=sa1, sa2_2023=sa2, sa2_name=f"Suburb {sa2}", sa3_2023="50",
                         sa3_name="Area 50", ta2023="001", ta_name="X District", regc2023="01", region_name="X Region",
                         ur2023="1", urban_rural_name="X Town", iur2023_name="Small urban area", ward_name="W",
                         landwater="Mainland", wkb=shapely.to_wkb(g)))
    return pd.DataFrame(rows)


def index():
    return pd.DataFrame(dict(parcel_id=[1, 2, 3, 4, 5], rep_x=[5, 10, 15, 300, 99999], rep_y=[5, 5, 15, 5, 99999],
                             area_m2=[100.0, 200, 300, 400, 500], building_count=[1.0, 0, 2, np.nan, 0],
                             building_m2=[50.0, 0, 80, np.nan, 0], address_count=[1, 0, 2, 0, 0],
                             suburb_locality=["Aville", "Aville", "Bville", None, None],
                             town_city=["T", "T", "T", None, None]))


def test_points_are_placed_inside_on_an_edge_stably_and_nearest_within_a_kilometre():
    geoms = shapely.from_wkb(mbs().wkb.values)
    k, how = A.place(np.array([5, 10, 15, 300, 99999.0]), np.array([5, 5, 15, 5, 99999.0]), geoms)
    assert list(k) == [0, 0, 2, 1, -1]          # (10, 5) is on the edge of 0 and 1: takes 0; (300, 5) is 280 m from 1
    assert list(how) == ["inside", "inside", "inside", "nearest", None]


def test_an_edge_point_takes_the_lower_meshblock_code_whatever_the_file_order():
    """Review finding 13: ties went to the lowest file index, so a re-fetch in another order could move a parcel."""
    ix = index().iloc[[1]]                                     # (10, 5): on the edge of meshblocks 0000 and 0001
    for m in (mbs(), mbs().iloc[::-1].reset_index(drop=True)):
        assert A.parcel_areas(ix, m)["mb2023"].tolist() == ["0000"]


def test_area_files_from_a_build_cut_short_are_caught():
    """Review finding 16: areas.json names each parquet file's sha256; a parquet file it does not describe is refused."""
    import json
    with tempfile.TemporaryDirectory() as d:
        ix = os.path.join(d, "ix"); mbd = os.path.join(d, "mb"); out = os.path.join(d, "out")
        os.makedirs(ix); os.makedirs(mbd)
        index().to_parquet(os.path.join(ix, "index.parquet"))
        mbs().to_parquet(os.path.join(mbd, "meshblocks.parquet")); json.dump(dict(count=4), open(os.path.join(mbd, "meshblocks.json"), "w"))
        A.build(os.path.join(ix, "index.parquet"), mbd, "-", out)
        meta = json.load(open(os.path.join(out, "areas.json")))
        assert A.check_files(out, meta) is None
        pd.read_parquet(os.path.join(out, "parcel_areas.parquet")).head(2).to_parquet(os.path.join(out, "parcel_areas.parquet"))
        assert "parcel_areas.parquet is not the file areas.json describes" in A.check_files(out, meta)
        assert A.check_files(out, {k: v for k, v in meta.items() if k != "files"}) is None   # older areas.json: passes


def test_nzdep_columns_are_found_by_name_and_leading_zeros_do_not_matter():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "n.csv")
        pd.DataFrame({"SA12023_code": ["0100", "200", "300"], "NZDep2023": ["2", "9", "0"],
                      "NZDep2023_Score": ["950", "1100", ""]}).to_csv(p, index=False)
        level, t = A.read_nzdep(p)
    assert level == "sa1" and list(t.code) == ["100", "200"] and list(t.nzdep_decile) == [2, 9]
    with tempfile.TemporaryDirectory() as d:                 # Otago's meshblock text file: tabs, and the SA1 beside
        p = os.path.join(d, "NZDep2023_MB2023-text.txt")
        open(p, "w").write("MB2023_code\tNZDep2023\tNZDep2023_Score\tSA12023_code\n100\t10\t1357\t7000000\n"
                           "200\t10\t1357\t7000000\n")
        level, t = A.read_nzdep(p)
    assert level == "meshblock" and list(t.code) == ["100", "200"]


def test_ladder_rows_and_rollups():
    nz = ("sa1", pd.DataFrame(dict(code=["100", "200"], nzdep_decile=pd.array([2, 9], dtype="Int64"),
                                   nzdep_score=[950.0, 1100.0])))
    pa = A.parcel_areas(index(), mbs(), nz)
    assert list(pa.mb2023[:4]) == ["0000", "0000", "0002", "0001"] and pd.isna(pa.mb2023[4])
    assert list(pa.nzdep_decile[:4]) == [2, 2, 9, 2] and pd.isna(pa.nzdep_decile[4])
    af = A.area_figures(index(), pa)
    nzrow = af[af.level == "nz"].iloc[0]
    assert nzrow.parcels == 4 and nzrow.parcel_m2 == 1000 and nzrow["name"] == "New Zealand"   # unplaced left out
    assert nzrow.nzdep_1_3_pct == 75.0 and nzrow.nzdep_8_10_pct == 25.0
    s = af[(af.level == "sa2") & (af.code == "9001")].iloc[0]
    assert s.parcels == 3 and s["name"] == "Suburb 9001" and s.suburb == "Aville" and s.addresses == 1
    assert s.buildings == 1                                    # NaN building counts are not zeros, and are skipped
    sa1 = af[af.level == "sa1"].set_index("code")
    assert sa1.loc["200", "nzdep_decile"] == 9
    assert set(af.level) == {"meshblock", "sa1", "sa2", "sa3", "district", "region", "nz"}



def test_a_parcel_without_a_point_is_unplaced_and_does_not_stop_the_build():
    """Review 4 Dec: a NaN rep_x/rep_y reached GEOS's nearest search and raised GEOSException for the whole country."""
    geoms = shapely.from_wkb(mbs().wkb.values)
    k, how = A.place(np.array([5, np.nan, 300.0, np.inf]), np.array([5, 5.0, 5, 5]), geoms)
    assert list(k) == [0, -1, 1, -1] and list(how) == ["inside", None, "nearest", None]
    ix = index(); ix.loc[1, "rep_x"] = np.nan
    pa = A.parcel_areas(ix, mbs())
    assert pd.isna(pa.mb2023[1]) and pd.isna(pa.placed_by[1]) and pa.mb2023[0] == "0000"
    assert A.area_figures(ix, pa).query("level == 'nz'").parcels.iloc[0] == 3


def test_a_parcel_id_twice_in_the_index_is_refused():
    """Review 4 Dec: the roll-up joins by id, so one id twice counted that parcel four times in every area above it."""
    ix = pd.concat([index(), index().iloc[[0]]], ignore_index=True)
    try: A.parcel_areas(ix, mbs()); assert False, "a duplicate parcel id must stop the build"
    except RuntimeError as e: assert "more than once" in str(e) and "[1]" in str(e)


def test_build_records_which_index_it_describes_and_writes_whole_files():
    """Review 4 Dec: areas.json names the index build (provenance.json's built and commit) so the query service can
    refuse area files made from another build."""
    import json
    with tempfile.TemporaryDirectory() as d:
        ix = os.path.join(d, "ix"); mbd = os.path.join(d, "mb"); out = os.path.join(d, "out")
        os.makedirs(ix); os.makedirs(mbd)
        index().to_parquet(os.path.join(ix, "index.parquet"))
        json.dump(dict(built="2026-12-03", commit="abc"), open(os.path.join(ix, "provenance.json"), "w"))
        mbs().to_parquet(os.path.join(mbd, "meshblocks.parquet")); json.dump(dict(count=4), open(os.path.join(mbd, "meshblocks.json"), "w"))
        A.build(os.path.join(ix, "index.parquet"), mbd, "-", out)
        meta = json.load(open(os.path.join(out, "areas.json")))
        assert (meta["index_built"], meta["index_commit"], meta["parcels"], meta["unplaced"]) == ("2026-12-03", "abc", 5, 1)
        assert sorted(os.listdir(out)) == ["area_figures.parquet", "areas.json", "parcel_areas.parquet"]   # no .tmp left


def test_area_stats_rows_join_the_area_figures_on_level_and_code():
    """T-139: pipeline/area_stats.py writes area_stats.parquet beside area_figures.parquet, keyed the same way, from the
    same meshblocks: every SA2, SA3, district, region and NZ row of the one has its row in the other."""
    import area_stats as S
    import test_area_stats as TS
    pa = A.parcel_areas(index(), mbs())
    af = A.area_figures(index(), pa)
    with tempfile.TemporaryDirectory() as d:
        codes = {"9001": "100100", "9002": "100200"}   # the stand-in tables' SA2 codes
        m = mbs().assign(sa2_2023=lambda x: x.sa2_2023.map(codes))
        st, _, _ = S.area_stats(S.read_business(TS.write(d, "geographic-units-t.csv", [r for r in TS.business_rows() if r["Area"] not in ("A100300", "A100400")])),
                                S.read_dwellings(TS.write(d, "New dwellings consented by 2023 statistical area 2 (Monthly).csv",
                                                          TS.dwelling_rows(codes=("100100", "100200")))), S.ladder(m))
    af = af.assign(code=lambda x: x.code.where(x.level != "sa2", x.code.map(codes)))
    keys = lambda f: set(map(tuple, f.loc[f.level.isin(S.LEVELS), ["level", "code"]].values.tolist()))
    assert keys(af) == keys(st), (keys(af), keys(st))
    assert st.loc[st.level == "district", "code"].tolist() == ["001"] and st.loc[st.level == "region", "code"].tolist() == ["01"]
    assert st.loc[st.level == "district", "employees"].tolist() == [170.0]   # T001's row: the padded code looked up


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"): f(); print("ok", n)
