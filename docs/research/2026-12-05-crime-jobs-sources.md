# Crime and jobs by area (T-139): sources (5 Dec 2026, Sid on Opus, via read-outside)

T-139 items 2 and 3. Neither has a verified plain bulk download yet; parked behind DOC conservation land (T-139).

- NZ Police victimisations (Victimisation Time and Place, policedata.nz): CC BY 4.0 ("Crown copyright, but reuseable
  under a Creative Commons Attribution 4.0 International"); "you should not attempt to re-identify individuals";
  dwelling victimisations other than burglary and all homicides excluded; updated monthly. Only route found: the
  Tableau report (choose area, boundary "Meshblock", Download > Data > Full data), per old FYI answers; not tested.
  Driving a dashboard per area is not bulk-friendly: ask data@police.govt.nz for a bulk file (needs the owner's yes:
  contacting people) or test the dashboard download once by hand.
- Stats NZ Business Demography (geographic units, employee counts by industry): CC BY 4.0 per search snippets
  ("Source: Stats NZ"), not read on the page. Stats NZ's CSV page did not render for the light reader; Figure.NZ
  mirrors show region/TA tables only, latest Feb 2025. SA2 tables not found; Stats NZ warns the register "is not
  designed to provide quality fine level regional or industry statistics". Next: open
  stats.govt.nz/large-datasets/csv-files-for-download/ in the real browser and look for "Business demography".

## Update 07:35 (T-139): Stats NZ files found (CC BY 4.0: "Unless noted otherwise, all content on stats.govt.nz is licensed under the Creative Commons 4.0 International Licence")
- Business demography at February 2026, geographic units (geo_count) and employee counts (ec_count) by ANZSIC06 industry
  and area, 2000-2026: https://www.stats.govt.nz/assets/Uploads/New-Zealand-business-demography-statistics/New-Zealand-business-demography-statistics-At-February-2026/Download-data/geographic-units-by-industry-and-statistical-area-2000-2026-descending-order.zip
  (29.9 MB zip, 159 MB CSV: anzsic06, Area, year, geo_count, ec_count; Area codes prefixed A (SA2, 6.6M rows), T, R, C;
  metadata xlsx in the zip). Counts are confidentialised by Stats NZ (check the metadata for rounding/suppression).
- New dwellings consented by SA2, monthly from 1990 to October 2026 (2023 and 2026 SA2 boundaries, two CSVs:
  month, SA2_code, SA2_name, territorial_authority, total_dwelling_units, houses, apartments, retirement_village_units,
  townhouses_flats_units_other): https://www.stats.govt.nz/assets/Uploads/Building-consents-issued/Building-consents-issued-October-2026/Download-data/new-dwellings-consented-by-statistical-area-2-october-2026.zip
  (7.8 MB). Area-level start for the consents direction (T-136 "Shovels for NZ") with no council list needed.
Local copies: ~/work/projects/land-query-areas/statsnz-raw (fetched 5 Dec 07:33).
