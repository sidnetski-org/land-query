# Test fixtures

- `otaki_valley_10m.npz`: 1 km × 1 km of the Ōtaki River valley floor (centre 1786885 E, 5476765 N, NZTM2000) at
  10 m, the mean of LINZ's New Zealand LiDAR 1 m DEM (CC BY 4.0, Toitū Te Whenua Land Information New Zealand).
  pysheds 0.5 left one valley-floor cell here with no flow direction, stopping the river (T-42).
- `consents/testville_list.csv`: a made-up council consent list for `test_consents.py` (T-136). Every consent, name,
  phone number, street ("Example Street", "Example Road") and district ("Testville") in it is invented; the
  coordinates are a made-up NZTM spot. The applicant and phone columns are there to prove they are never read.
- `liquefaction/christchurch_sample.geojson`, `liquefaction/christchurch_layer.json`: hand-made in the shape of
  Christchurch City Council's LiquefactionVulnerability layer (FeatureServer/36: field names Liq_Cat, Detail,
  Study_Date, Author, Rept_Ref, Uncert, Notes; its labels and LEVEL_A/B/C values, as the chief of staff read them on
  5 Dec 2026), written without network access. The six 100 m squares are made up and lie in Pegasus Bay, off the coast,
  so they fall on no real parcel; Rept_Ref, Uncert and Notes are left empty rather than invented. Field lengths in the
  layer file are guesses.
- `liquefaction/auckland_sample.geojson`, `liquefaction/auckland_layer.json`: hand-made in the shape of Auckland
  Council's Liquefaction Vulnerability Calibrated Assessment layer (FeatureServer/0: fields OBJECTID,
  LiquefactionAssessmentLevel, Vulnerability, VulnerabilityDescription, DataSource, RecordStatus, MaintenanceComment,
  VALIDATIONSTATE, Shape__Area, Shape__Length; maxRecordCount 2000; one feature for each Vulnerability value, "Low",
  "Very Low", "Possible", "Unlikely", "Undetermined", all Level "B" and RecordStatus "Current", as the chief of staff
  read them on 5 Dec 2026), written without network access. The five 100 m squares are made up and are meant to lie in
  the Hauraki Gulf, off the coast, so they fall on no real parcel; VulnerabilityDescription, DataSource,
  MaintenanceComment and VALIDATIONSTATE are left empty rather than invented. Field types and lengths in the layer
  file are guesses. Tests that need a polygon not "Current" change a copy in the test.
- `zoning/waimakariri_zones.geojson`: hand-made in the shape of Waimakariri District Council's 2025 decisions zones
  layer (District_Plan_Decisions_Zones_2025/MapServer/11 "Zones": fields OBJECTID, NAME; the 24 NAME codes the chief
  of staff read on 5 Dec 2026, one feature each, plus one with an empty NAME), written without network access. The
  100 m squares are made up and lie in Pegasus Bay, off the coast, so they fall on no real parcel.
- `conservation/pcl_westhaven_sample.geojson`: real data, DOC Public Conservation Land (Department of Conservation,
  CC BY 4.0; "Contains DOC Public Conservation Land data from the Department of Conservation, licensed CC BY 4.0"),
  from the chief of staff's full copy of 5 Dec 2026 (FeatureServer/0 via arcgis.query_all, outSR 2193,
  maxAllowableOffset 1). Every record meeting the 10 km window 1559800-1569800 E, 5502200-5512200 N (NZTM2000) around
  Whanganui Inlet, Golden Bay: 8 records, all five Types (Kahurangi National Park, North-west Nelson Forest Park,
  four reserves, the Whanganui Inlet marginal strip and the Westhaven wildlife area), properties as read. Outlines
  reaching past the window are cut to it, and coordinates are rounded to 1 cm; the window is in the file
  (`window_epsg2193`). Distances are true only for shapes well inside the window.
- `tracks/tracks_punakaiki_sample.geojson` (with DOC's USER_STATUS/SYSTEM_STATUS pairs restored 5 Dec): real data, DOC Tracks (Department of Conservation, CC BY 4.0; "Contains DOC
  Tracks data from the Department of Conservation, licensed CC BY 4.0"; acquired 5 Dec 2026 and may now be out of
  date), from the chief of staff's full copy of 5 Dec 2026 (DOC_Tracks_Open_Data FeatureServer/0, outSR 2193,
  maxAllowableOffset 1). Every track meeting the 10 km window 1460000-1470000 E, 5330000-5340000 N (NZTM2000) at
  Punakaiki, Paparoa National Park: 13 tracks of six types (the Paparoa Track Great Walk, the Truman Track, the
  wheelchair-accessible Dolomite Point Walk, a route, tramping and walking tracks). Only the fields `pipeline/tracks.py`
  reads and GISStatusStr are kept; lines reaching past the window are cut to it, coordinates rounded to 1 cm; the
  window is in the file (`window_epsg2193`).
