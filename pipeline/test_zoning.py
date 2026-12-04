"""Tests for council zoning sources (T-133 step 4: Waimakariri District from the council's own 2025 decisions layer).
A hand-made fixture in the layer's shape (fixtures/zoning); no network access. Run: python3 test_zoning.py"""
import json, os, sys, tempfile
import shapely
from shapely.geometry import box
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zoning as ZN
from national_index import overlap

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "zoning", "waimakariri_zones.geojson")
WAIMAK = next(s for s in ZN.SOURCES if s["district"] == "Waimakariri District")

# each code the layer holds (5 Dec 2026): its published name, zone_class, zone_standard
EXPECTED = {
    "GIZ": ("General Industrial Zone", "industrial", "General Industrial Zone"),
    "GRUZ": ("General Rural Zone", "rural", "General Rural Zone"),
    "GRZ": ("General Residential Zone", "residential", "General Residential Zone"),
    "HIZ": ("Heavy Industrial Zone", "industrial", "Heavy Industrial Zone"),
    "LCZ": ("Local Centre Zone", "business", "Local Centre Zone"),
    "LFRZ": ("Large Format Retail Zone", "business", "Large Format Retail Zone"),
    "LIZ": ("Light Industrial Zone", "industrial", "Light Industrial Zone"),
    "LLRZ": ("Large Lot Residential Zone", "residential", "Large Lot Residential Zone"),
    "MRZ": ("Medium Density Residential Zone", "residential", "Medium Density Residential Zone"),
    "MUZ": ("Mixed Use Zone", "business", "Mixed Use Zone"),
    "NCZ": ("Neighbourhood Centre Zone", "business", "Neighbourhood Centre Zone"),
    "NOSZ": ("Natural Open Space Zone", "open space", "Natural Open Space Zone"),
    "OSZ": ("Open Space Zone", "open space", "Open Space Zone"),
    "RLZ": ("Rural Lifestyle Zone", "rural", "Rural Lifestyle Zone"),
    "SARZ": ("Sport and Active Recreation Zone", "open space", "Sport and Active Recreation Zone"),
    "SETZ": ("Settlement Zone", "residential", "Settlement Zone"),
    "SPZ(HOS)": ("Special Purpose Zone (Hospital)", "special purpose", "Hospital Zone"),
    # sub-zones whose names the layer does not give: kept as codes, no Standards zone guessed
    "SPZ(KN)": ("Special Purpose Zone (KN)", "special purpose", None),
    "SPZ(KR)": ("Special Purpose Zone (KR)", "special purpose", None),
    "SPZ(MCC)": ("Special Purpose Zone (MCC)", "special purpose", None),
    "SPZ(PBKR)": ("Special Purpose Zone (PBKR)", "special purpose", None),
    "SPZ(PR)": ("Special Purpose Zone (PR)", "special purpose", None),
    "SPZ(RA)": ("Special Purpose Zone (RA)", "special purpose", None),
    "TCZ": ("Town Centre Zone", "business", "Town Centre Zone"),
}


def fetched():
    """fetch_all on the Waimakariri source alone, with the layer's query answered from the fixture."""
    import arcgis
    feats = json.load(open(FIX))["features"]
    asked = []
    def fake(url, query, workers=1, page_size=None):
        asked.append((url, query)); return feats
    keep = arcgis.query_all
    arcgis.query_all = fake
    try:
        d = tempfile.mkdtemp(); meta = ZN.fetch_all(d, [WAIMAK])
    finally: arcgis.query_all = keep
    return d, meta, asked


def test_waimakariri_comes_from_the_councils_own_2025_decisions_layer():
    assert WAIMAK["url"].startswith("https://gisservices.waimakariri.govt.nz/") and WAIMAK["url"].endswith("/District_Plan_Decisions_Zones_2025/MapServer/11")
    assert WAIMAK["field"] == "NAME" and WAIMAK.get("codes") is True and "where" not in WAIMAK
    assert WAIMAK["plan"] == "Waimakariri District Plan, decisions version (2025)"
    assert WAIMAK["licence"].startswith("CC BY 4.0") and "by Waimakariri District Council" in WAIMAK["licence"]


def test_one_source_per_district_and_the_compiled_canterbury_layer_not_used_for_waimakariri():
    """A district has one source; where a council publishes its own layer, Environment Canterbury's compiled layer is
    not also used for it (Christchurch, Waimakariri)."""
    districts = [s["district"] for s in ZN.SOURCES]
    assert len(districts) == len(set(districts)), districts
    ecan = [s for s in ZN.SOURCES if s["url"] == ZN.ECAN]
    assert {s["district"] for s in ecan} == {"Hurunui District", "Ashburton District", "Waitaki District"}
    assert not any("Waimakariri" in (s.get("where") or "") for s in ecan)


def test_every_waimakariri_code_has_its_standards_name_class_and_zone():
    feats = json.load(open(FIX))["features"]
    assert {f["properties"]["NAME"] for f in feats} - {None} == set(EXPECTED)
    for code, (name, cls, std) in EXPECTED.items():
        got = ZN.tidy(ZN.expand(code))
        assert (got, ZN.zone_class(got), ZN.zone_standard(got)) == (name, cls, std), code
    assert ZN.expand("SPZ") == "Special Purpose Zone" and ZN.expand("Rural Zone") == "Rural Zone" and ZN.expand("") == ""


def test_fetch_reads_the_name_field_and_publishes_standards_names():
    import pyarrow.parquet as pq
    d, meta, asked = fetched()
    assert asked == [(WAIMAK["url"], dict(where="1=1", outFields="NAME", outSR=2193))]
    t = pq.read_table(os.path.join(d, "zoning.parquet")).to_pydict()
    assert set(t["district"]) == {"Waimakariri District"}
    assert sorted(t["zone"]) == sorted(n for n, _, _ in EXPECTED.values())   # the empty NAME is left out
    m = json.load(open(os.path.join(d, "zoning.json")))["Waimakariri District"]
    assert m["features"] == 24 and m["plan"] == WAIMAK["plan"] and m["licence"] == WAIMAK["licence"] and m["field"] == "NAME"


def test_a_waimakariri_parcel_takes_its_zone_class_and_standard():
    d, meta, _ = fetched()
    zones = ZN.load(os.path.join(d, "zoning.parquet"))
    g = {z: geom for geom, _, z in zones}
    grz, spz = g["General Residential Zone"], g["Special Purpose Zone (KN)"]
    x0, y0, _, _ = grz.bounds; sx, sy, _, _ = spz.bounds
    parcels = [(box(x0 + 10, y0 + 10, x0 + 90, y0 + 90), None, None),       # inside GRZ
               (box(sx + 10, sy + 10, sx + 90, sy + 90), None, None),       # inside SPZ(KN)
               (box(x0 + 10, y0 + 10, x0 + 90, y0 + 90), None, None)]       # GRZ, but the parcel is in Selwyn
    rows = ZN.zone_columns(parcels, zones, meta, overlap, ["Waimakariri District", "Waimakariri District", "Selwyn District"])
    assert rows[0] == dict(zone="General Residential Zone", zone_share_pct=100.0, zone_class="residential",
                           zone_standard="General Residential Zone", zone_plan="Waimakariri District Plan, decisions version (2025)")
    assert (rows[1]["zone"], rows[1]["zone_class"], rows[1]["zone_standard"]) == ("Special Purpose Zone (KN)", "special purpose", None)
    assert rows[2]["zone"] is None


if __name__ == "__main__":
    for name, f in list(globals().items()):
        if name.startswith("test_"): f(); print("ok", name)
