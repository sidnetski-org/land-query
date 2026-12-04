"""The area figures of a parcel (T-132 step 2b), as the query services give them beside its columns.

One place for the wording: service/landquery.py adds `area_summary` to each parcel row; free/build_cells.py writes
the same texts into meta.json for the free Worker; site/map.js has its own copy, checked against this one by
site/test_popup.py and service/free/test_area_worker.py (run by site/test_site.py and service/test_service.py).
"""

import math

# the parcel columns the area ladder (pipeline/areas.py) adds to the query service's results (prepare_national.py)
AREA_COLS = ["mb2023", "sa2_2023", "sa2_name", "urban_rural_name", "nzdep_decile"]

# CC BY 4.0 s3(a)(1)(B): say the data was changed, and link the licence (T-132 review finding 8, 4 Dec)
NZDEP_CREDIT = ("Areas: Stats NZ, Meshblock Higher Geographies 2023, licensed by Stats NZ for reuse under CC BY 4.0. "
                "Deprivation: NZDep2023, University of Otago (Atkinson, Salmond, Crampton, Viggers and Lacey), CC BY 4.0. "
                "Licence: creativecommons.org/licenses/by/4.0. "
                "Changed by land-query: each parcel takes the values of the meshblock that holds a point inside it.")
NZDEP_CAVEAT = "It describes the area's people as a whole, never this parcel or who owns or lives on it."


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
    share = f"{10 * d}% least" if d <= 5 else f"{10 * (11 - d)}% most"
    return f"Decile {d} of 10: among the {share} deprived areas in New Zealand. {NZDEP_CAVEAT}"


def area_summary(values):
    """The parcel's area in plain words from its row values (None if it has no area columns): SA2 (roughly a
    suburb), town (Stats NZ's urban/rural area), district, the NZDep2023 decile with its meaning, and the credit."""
    d = nzdep_decile(values.get("nzdep_decile"))
    if values.get("sa2_name") is None and values.get("urban_rural_name") is None and d is None: return None
    return dict(sa2=values.get("sa2_name"), town=values.get("urban_rural_name"),
                district=values.get("territorial_authority"),
                nzdep_decile=d, nzdep_meaning=nzdep_meaning(d),
                sources=["meshblocks"] + (["nzdep"] if d is not None else []),
                licence="CC BY 4.0", credit=NZDEP_CREDIT)


def meta():
    """What the free Worker needs to give the same summary without its own copy of the wording."""
    return dict(meanings={str(d): nzdep_meaning(d) for d in range(1, 11)}, credit=NZDEP_CREDIT, licence="CC BY 4.0")
