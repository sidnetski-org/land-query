# REPORT: Auckland liquefaction enabled (T-134) (worker session, 5 Dec 2026)

Branch `worker/20261205-0628`, on top of `148539a8`. Code, tests, fixture, register, map page and board. I had no
network, so the real layer was not read; everything below rests on the chief of staff's reading of it and of the
licence (5 Dec). The brief also repeated the `hazards-prev` goal (national.yml). That is already on main (upload and
download of `hazards-prev` are in `.github/workflows/national.yml`), so I did nothing more on it.

## What changed
1. **Auckland enabled** in `pipeline/liquefaction.py` `SOURCES`: `enabled=True`, `field="Vulnerability"`, no date
   field, level per polygon from `LiquefactionAssessmentLevel` (`"A"`, `"B"`, `"C"` named as for Christchurch; any
   other value fails the source, as an unknown label does). District `Auckland`: the index's `territorial_authority`
   for Auckland (the national review of 9 Nov counted 12,671 Pukekohe-tile parcels as "Auckland"); a test builds an
   index with "Auckland", "Auckland Council" and "Auckland City" and only "Auckland" is placed.
2. **RecordStatus "Current" only, done both ways.** A new optional `keep={field: [values]}` on a source is sent as
   the query's where clause (`where_clause()` gives `RecordStatus IN ('Current')`; sources without `keep` still send
   `1=1`). `features_to_areas` also checks it on every feature, so a server that ignores the clause changes nothing,
   and a layer without the field fails the source. Dropped polygons are not counted in `areas.json`.
3. **Labels.** In `national_class`, the one-word labels "Possible" and "Unlikely" map to the same classes as "damage
   is possible/unlikely". "Very Low" and "Low" already mapped. Only exact one-word matches count ("Possibly" is still
   unknown).
4. **"Undetermined" is a new class**, last in `ORDER` (least severe in a tie), so it is never Unlikely, Outside or
   Water. A parcel mostly in Undetermined is "Undetermined"; a 50/50 tie with Unlikely goes to Unlikely. It is
   searchable like the other classes, because `liq_class` is a plain string condition. Where it is known:
   - the map: `CATS["liq_class"]` (it comes before Outside, and the test checks it still equals `ORDER + [NONE]`), a
     neutral warm grey `#c8c2b4` in `CAT_PAL`, and the measure's label. That makes 8 classes, which is the most the
     page's shader holds (`pal[8]`);
   - the free Worker's meta and both services: these take the column meanings from SOURCES.md, which now names
     Undetermined in the `liquefaction` register row and the `liq_class` column row.
5. **Register (SOURCES.md).** Auckland is now part of the `liquefaction` row: the layer, fields, RecordStatus
   filter, "date not stated", the licence wording and the chief of staff's check (the on-supply restriction covers
   only third-party, sensitive or draft data), and the credit. The `liq_auckland` row (registered but off) is
   removed. The column meanings of `liq_class` and `liq_note` gain Auckland and Undetermined. The comment above the
   source in `liquefaction.py` now records the licence check and says that the T-35 zoning question stays open.
6. **Map page** (`site/map.html`): the Sources row and the footer carry "Contains data from Auckland Council, licensed
   under CC BY 4.0". `site/build_map.py` changed only in CATS, CAT_PAL and the liq_class label (point 4). The goal
   needed that, but the earlier block in the brief said not to touch build_map.py: see Needs lead.
7. **Fixture** `pipeline/fixtures/liquefaction/auckland_sample.geojson` and `auckland_layer.json` are hand-made with
   the exact field names and the five Vulnerability values, all Level "B" and "Current". The squares are made up and
   meant to sit in the Hauraki Gulf. The fields whose values were not read are left null. Described in
   `pipeline/fixtures/README.md`.
8. **Board**: T-134 in TASKS.md now says Auckland is enabled.

## How I checked it
- `pipeline/`: 227 passed. `test_liquefaction.py` gained 8 Auckland tests: config and fields against the fixture;
  district name; short labels; Undetermined (own class, tie order, note); the RecordStatus filter (where clause sent by
  `read_source` via a stand-in `arcgis`, the second filter on reading, missing field); unknown label or level; and
  fetch+build with all three councils. The Tasman and Christchurch class counts and notes are unchanged. Existing tests
  that used "Undetermined" as an example of an unknown label now use "Not assessed".
- `service/test_service.py`: 60 passed, including a new end-to-end test: an Undetermined parcel goes through fetch,
  build and prepare, is served, `= "Undetermined"` finds it, `in ["Unlikely", "Very low"]` does not, and the meaning
  names it.
- `site/test_site.py`: 34 passed (it checks the Undetermined key's position and neutral colour, and the Auckland
  credit in the Sources section and footer). `service/free`: 16 passed.

## When this reaches the map
At the next liquefaction fetch on the laptop (`liquefaction.py fetch`) Auckland is read for the first time; the map
picks it up at the next publish. If the field or a value differs from the reading of 5 Dec, Auckland alone fails
(nothing to keep yet) and Tasman and Christchurch go on.

## Risks and open points
- The layer has not been read by code. With page size 100 it takes 12 pages for 1,172 polygons.
- Undetermined coverage across Auckland is unknown. If it is large, many Auckland parcels will show "Undetermined",
  which is correct but may look like a gap.

## Needs lead
- **build_map.py**: the earlier (hazards-prev) block of the brief said not to touch it; this goal requires the map's
  category list, so I changed only CATS, CAT_PAL and one label there. Please confirm that is fine.
- Running the first fetch for Auckland and publishing the map (outside this session: network, deploy).
