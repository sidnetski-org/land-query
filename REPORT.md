# REPORT: Waimakariri District zoning from the council's own 2025 layer (T-133 step 4) (worker session, 5 Dec 2026)

Branch `worker/20261205-0624`, on top of `5ac0124a`. Code, tests, register and board only. I had no network, so the
real layer was not read; everything below rests on the chief of staff's reading of it (5 Dec). The brief also repeated
the `hazards-prev` goal (national.yml). That is already on main (`hazards-prev` upload and download are in
`.github/workflows/national.yml`), so I did nothing more on it. `build_map.py` is not touched.

## What changed
1. **New source** in `pipeline/zoning.py` `SOURCES`: district `Waimakariri District` (the name the index's
   `territorial_authority` uses; the same spelling is used in `test_liquefaction.py`), layer
   `.../District_Plan_2025/District_Plan_Decisions_Zones_2025/MapServer/11`, field `NAME`, no filter, plan
   "Waimakariri District Plan, decisions version (2025)", licence quoting the service's licence field.
2. **Codes to names.** The row sets `codes=True`, which `fetch_all` already supported (it calls `expand`), so each
   National Planning Standards code is published under its Standards name. All 24 codes:
   | Code | Published as | `zone_class` | `zone_standard` |
   |---|---|---|---|
   | GRZ, MRZ, LLRZ | General Residential / Medium Density Residential / Large Lot Residential Zone | residential | same |
   | SETZ | Settlement Zone | residential | same |
   | GRUZ, RLZ | General Rural / Rural Lifestyle Zone | rural | same |
   | LCZ, NCZ, TCZ, LFRZ, MUZ | Local Centre / Neighbourhood Centre / Town Centre / Large Format Retail / Mixed Use Zone | business | same |
   | GIZ, LIZ, HIZ | General / Light / Heavy Industrial Zone | industrial | same |
   | OSZ, NOSZ, SARZ | Open Space / Natural Open Space / Sport and Active Recreation Zone | open space | same |
   | SPZ(HOS) | Special Purpose Zone (Hospital) | special purpose | Hospital Zone |
   | SPZ(KN), SPZ(KR), SPZ(MCC), SPZ(PBKR), SPZ(PR), SPZ(RA) | Special Purpose Zone (KN) etc., code kept | special purpose | none |
   - Only HOS is expanded, through a new `SPZ_CODES = {"HOS": "Hospital"}` in `expand`. **The other six keep their
     codes** because the layer does not name them and I did not guess. From memory, and unverified, they may be Kāinga
     Nohoanga (KN), Kaiapoi Regeneration (KR), Pines Beach and Kairaki Regeneration (PBKR), Pegasus Resort (PR),
     Rangiora Airfield (RA) and a museum and conference centre (MCC). If someone confirms them from the plan's zone
     chapter, adding them to `SPZ_CODES` is a one-line change. RA would then likely become an Airport Zone in
     `zone_standard`.
   - Apart from that, `expand` behaves as before ("SPZ(KN)" gives "Special Purpose Zone (KN)", and names that are
     not codes are unchanged).
3. **No double source.** Environment Canterbury's compiled layer (`ECAN`) is used only for Hurunui, Ashburton and
   Waitaki, as before. Its comment now says that Christchurch and Waimakariri come from the councils' own layers, and
   that a council's own layer wins. A new test fails if any district appears twice in `SOURCES`, or if ECAN is used for
   Waimakariri. I also updated the old "Not used" note (the 2021 appeals layer covered 23.5% of parcels).
4. **Register and board.** The SOURCES.md `zoning` row gains Waimakariri: the layer, the plan, the licence wording
   and its caveat, the credit "Contains data from Waimakariri District Council, licensed under CC BY 4.0", how codes
   are named, and the fact that ECan is not used for it. The TASKS.md T-133 entry now has Waimakariri done; Selwyn and
   Waikato are left. `pipeline/fixtures/README.md` describes the fixture.

## How I checked it
- `pipeline/test_zoning.py` (5 new tests) runs on a hand-made fixture, `pipeline/fixtures/zoning/waimakariri_zones.geojson`.
  It has the layer's fields (OBJECTID, NAME), one 100 m square per code plus one with an empty NAME, made up and placed
  off the coast in Pegasus Bay. With `arcgis.query_all` stood in, the tests cover:
  - the row's URL, field, plan and licence;
  - one source per district, and ECAN not used for Waimakariri;
  - each code's published name, class and Standards zone (the table above);
  - `fetch_all`: it asks for `NAME` only, writes 24 zones (the empty NAME is skipped), and records the plan, licence
    and count in zoning.json;
  - `zone_columns`: a Waimakariri parcel gets General Residential Zone at 100% with its plan, an SPZ(KN) parcel gets
    special purpose with no Standards zone, and a Selwyn parcel under the same polygon gets nothing.
- Suites, using the project venv: `pipeline/` (pytest), `service/test_service.py` and `site/test_site.py`: 220 passed (pipeline, 5 new), 59 passed (service) and 34 passed (site), none failed.

## When this reaches the map
- Zoning is fetched only in the **national build**: the GitHub Actions workflow `.github/workflows/national.yml`
  ("bulk" job: `bulk.py` calls `zoning.fetch_all`), then `national_index.py` joins the zones to parcels in
  `index.parquet`. That workflow is scheduled for 15:23 UTC on the 3rd of each month, so the next run is **3 Jan 2027**,
  if the workflow is enabled. I could not check that here.
- **A laptop publish does not pick it up before then.** `site/publish_full.sh` builds the map from the existing
  `$LQ_NATIONAL/index.parquet`. It refetches tsunami and liquefaction on the laptop, but never zoning.
- When the January index is published, the map page's zoning credit (`site/map.html`, "District plan zones: ...",
  and "13 councils") needs updating for every council added in T-133: Tasman, Rotorua, Rangitīkei, Hurunui, Ashburton,
  Waitaki and now Waimakariri. I left it alone so the page does not credit data it does not show yet.

## Risks and open points
- **Licence wording conflicts.** The service's licence field says CC BY 4.0 (the chief of staff's reading). The
  earlier research note found that the layer page says "No formal licence is stated", and that the data is
  "illustrative and indicative only". Both are recorded in SOURCES.md. The licence field is the stated licence, but if
  the lead wants certainty, this belongs in the T-35 letter to councils.
- **Coverage not measured.** The 2021 layer covered only 23.5% of parcels. The 2025 layer has GRUZ and RLZ, so it
  should cover the rural district, but the share is only known after the January build (`zoning.json` count;
  parcels per district in the index).
- **Plan status.** I call it the "decisions version (2025)". The partially operative date is unverified.

## Needs lead
- Nothing outside the project was needed. Before 3 Jan, confirm that `national.yml` is enabled. After it, update the
  map-page zoning credit (above) and check Waimakariri's zoned share.
