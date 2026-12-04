"""The area figures of a parcel (T-132 step 2b), as the query services give them beside its columns.

One place for the wording: service/landquery.py adds `area_summary` to each parcel row; free/build_cells.py writes
the same texts into meta.json for the free Worker; site/map.js has its own copy, checked against this one by
site/test_popup.py and service/free/test_area_worker.py (run by site/test_site.py and service/test_service.py).
"""

import math

# the parcel columns the area ladder (pipeline/areas.py) adds to the query service's results (prepare_national.py)
AREA_COLS = ["mb2023", "sa2_2023", "sa2_name", "urban_rural_name", "nzdep_decile"]
# ... and the district and region of the ladder (T-136): joined beside them, a search and export scope only, never a
# served column (landquery.SCOPES)
SCOPES = {"district": ("ta2023", "ta_name"), "region": ("regc2023", "region_name")}
SCOPE_COLS = [c for pair in SCOPES.values() for c in pair]

# CC BY 4.0 s3(a)(1): the creators, the licence with its link, and that the data was changed (T-132 review finding 8).
# Stats NZ's words for adapted data (stats.govt.nz/copyright, checked 5 Dec 2026); NZDep2023 credited to its authors
# at the University of Otago, with the index's page.
LICENCE_URL = "https://creativecommons.org/licenses/by/4.0/"
NZDEP_URL = ("https://www.otago.ac.nz/wellington/research/groups/research-groups-in-the-department-of-public-health/"
             "hirp/socioeconomic-deprivation-indexes")
NZDEP_CREDIT = ("This work is based on Stats NZ's data which are licensed by Stats NZ for reuse under the Creative Commons "
                f"Attribution 4.0 International licence ({LICENCE_URL}): Meshblock Higher Geographies 2023. "
                "Deprivation: NZDep2023, by Atkinson, Salmond and Crampton, University of Otago, "
                f"CC BY 4.0 ({NZDEP_URL}). "
                "Changed by land-query: land-query placed the areas and the decile on parcels (each parcel takes the "
                "values of the meshblock that holds a point inside it), and the plain-language meaning is land-query's.")
# what a decile is (NZDep2023 FAQ, updated 17 Nov 2026: areas "ranked ... between 1 and 10", "an index of relative,
# not absolute, socioeconomic deprivation", "about 10 percent of people are living in each ... decile"): finding 9
NZDEP_CAVEAT = "Relative, not absolute. It describes the area, not this parcel or anyone in it."


def nzdep_decile(d):
    """The decile as a whole number 1 to 10, or None for anything else (empty, NaN, out of range, a bool). The map
    (map.js nzdepDecile) and the free Worker validate the same way (T-132 review finding 15)."""
    if d is None or isinstance(d, bool) or (isinstance(d, str) and not d.strip()): return None
    try: d = float(d)
    except (TypeError, ValueError): return None
    if not math.isfinite(d): return None
    d = int(d)
    return d if 1 <= d <= 10 else None


def nzdep_meaning(d):
    """One plain line for an NZDep2023 decile (1 least deprived, 10 most), or None for no decile."""
    d = nzdep_decile(d)
    if d is None: return None
    return (f"Decile {d} of 10 (1 least, 10 most deprived): this small area (SA1) ranked against all others in New "
            f"Zealand; about a tenth of people live in areas of each decile. {NZDEP_CAVEAT}")


STATS_SOURCES = ("business", "dwellings")   # T-139: Stats NZ business demography; new dwellings consented


def area_summary(values, stats=None):
    """The parcel's area in plain words from its row values (None if it has no area columns): SA2 (roughly a
    suburb), town (Stats NZ's urban/rural area), district, the NZDep2023 decile with its meaning, and the credit.
    stats (T-139; prepare_national.py's area_stats.json: {credits, sa2: {SA2 code: {name, jobs, new_dwellings}}}):
    adds the SA2's `jobs` and `new_dwellings` (None where Stats NZ gives no figure, or without the sa2_2023 column), as
    pipeline/area_stats.py worked them out, and each shown source's credit once, in `stats_credits`."""
    d = nzdep_decile(values.get("nzdep_decile"))
    if values.get("sa2_name") is None and values.get("urban_rural_name") is None and d is None: return None
    out = dict(sa2=values.get("sa2_name"), town=values.get("urban_rural_name"),
               district=values.get("territorial_authority"),
               nzdep_decile=d, nzdep_meaning=nzdep_meaning(d),
               sources=["meshblocks"] + (["nzdep"] if d is not None else []),
               licence="CC BY 4.0", credit=NZDEP_CREDIT)
    if stats:
        code = values.get("sa2_2023")
        rec = (stats.get("sa2") or {}).get(str(code)) if code is not None else None
        out["jobs"] = (rec or {}).get("jobs"); out["new_dwellings"] = (rec or {}).get("new_dwellings")
        shown = [k for k, f in zip(STATS_SOURCES, ("jobs", "new_dwellings")) if out[f]]
        out["sources"] = out["sources"] + shown
        out["stats_credits"] = {k: stats["credits"][k] for k in shown}
    return out


def meta():
    """What the free Worker needs to give the same summary without its own copy of the wording."""
    return dict(meanings={str(d): nzdep_meaning(d) for d in range(1, 11)}, credit=NZDEP_CREDIT, licence="CC BY 4.0")
