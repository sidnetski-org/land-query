# REPORT: Christchurch City Council liquefaction (T-134) (worker session, 5 Dec 2026)

Branch `worker/20261205-0543`, on top of `139f3b39`. Code, tests and docs only. I had no network, so nothing was
fetched, published or deployed. The brief also repeated the `hazards-prev` goal (national.yml). That is already on main
(`national.yml` uploads and downloads `hazards-prev`), so I did nothing more on it. `build_map.py` is not touched.

## What changed
1. **`pipeline/liquefaction.py`: the assessment level can now be set per polygon.**
   - A source can now give `level_field` and `levels` (a map from value to name) in place of one fixed `level`.
   - `features_to_areas` gives `(class, label, geometry, level)` for such a source, with the level already named.
   - A level value outside `levels`, or a layer without the field, fails the source. This is the same rule as for an
     unknown label: the source keeps last month's areas, or fails if there are none; the other sources go on.
   - `areas.parquet` gains a `level` column. It is empty for fixed-level sources. An older file without the column
     still reads (`levels_of`), so last month's Tasman file stays usable.
   - `areas.json` records `levels_found` (polygons per level) for a per-polygon source.
   - `parcel_classes` gives `detail[class] = (pct, labels, levels)` only where the polygons have a level. Tasman's detail
     stays `(pct, labels)`.
   - `note_text` uses the source's fixed `level` when it has one (Tasman, unchanged). Otherwise it names the levels of
     the polygons covering the parcel, for example "Level B (calibrated desktop) assessment and Level C (detailed
     area-wide) assessment". With no level at all it says "assessment level not stated".
2. **Christchurch source, enabled.**
   - Layer: `gis.ccc.govt.nz/.../OpenData/LandCharacteristic/FeatureServer/36`.
   - Fields: class `Liq_Cat`, date `Study_Date`, level `Detail` (LEVEL_A, LEVEL_B and LEVEL_C, mapped to the three names
     in the brief).
   - District `"Christchurch City"`. This is the same name `tsunami.py` and `zoning.py` use, and a test checks that.
   - Licence "CC BY 4.0 (Christchurch City Council Open Data)". Credit "Contains data from Christchurch City Council,
     licensed under CC BY 4.0".
   - The existing `national_class` already maps the labels: "High/Medium/Low Liquefaction Vulnerability" become
     High/Medium/Low, and "Liquefaction Damage is Possible/Unlikely" become Possible/Unlikely. No class change was needed.
   - `Author`, `Rept_Ref`, `Uncert` and `Notes` are not used.
3. **Fixture** (`pipeline/fixtures/liquefaction/christchurch_sample.geojson`, `christchurch_layer.json`).
   - Hand-made with the real field names, labels and LEVEL values, and Study_Date 2019-11-14 NZ in milliseconds.
   - Six 100 m squares at made-up coordinates in Pegasus Bay, off the coast, so they fall on no real parcel.
   - Rept_Ref, Uncert and Notes are left empty rather than invented.
   - Described in `fixtures/README.md`.
4. **Tests** (`pipeline/test_liquefaction.py`, 8 new):
   - the source's URL, licence, credit and fields, and the district name matching tsunami and zoning;
   - the labels mapped, with each polygon's level;
   - an unknown or missing level fails the source;
   - Level B and C grades are named High, Medium and Low, and the note names the parcel's level (Level C, not Level B,
     for a parcel in one Level C polygon);
   - a parcel across Level B and Level C polygons names both levels;
   - parcels in Selwyn and Waimakariri get nothing from Christchurch's areas;
   - a fetch and build with Tasman and Christchurch together (`levels_found`, previous() reads the levels back, each
     note has the right level and date);
   - an areas file without the level column still reads.

   Two existing tests had to change:
   - `test_auckland_is_registered_disabled…`: the list of sources fetched is now Tasman and then Christchurch. Auckland
     is still not read.
   - The register test also checks for Christchurch's credit.

   Every Tasman placement and note test is unchanged and passes.
5. **Map page and register.**
   - `site/map.html`: a Christchurch credit in the Sources row and in the footer.
   - `site/test_site.py`: the credit test now checks that every enabled liquefaction source's credit is on the page.
   - `SOURCES.md`: the `liquefaction` row (dataset, licence and credits, the per-polygon level) and the `liq_note`
     column row.
   - Board: T-134 line in `TASKS.md`.

## How I checked it
`/usr/local/lib/claude-worker/venv-landquery/bin/python -m pytest`:
- `pipeline/` (from inside the folder): 215 passed.
- `service/test_service.py`, `site/test_site.py`, `service/free/test_area_worker.py`, `service/free/test_density.py`:
  103 passed.

## Not checked (no network)
- The real layer has not been read. The field names, labels and LEVEL values come from the brief.
- If a real polygon has an empty or differently written `Detail`, or a label not in the list, the first fetch fails for
  Christchurch only. Its parcels then stay empty, never wrong, and the log names the value. The fix is one entry in
  `levels`.
- Whether the 600 polygons cover the whole district (Banks Peninsula included) is unknown. Parcels outside them are
  "not assessed" (empty), as designed.

## Needs lead
- A first `liquefaction.py fetch` on the laptop (network) to read the real Christchurch layer, then a map publish to
  place parcels. Both are outside this session.
