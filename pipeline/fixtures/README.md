# Test fixtures

- `otaki_valley_10m.npz`: 1 km × 1 km of the Ōtaki River valley floor (centre 1786885 E, 5476765 N, NZTM2000) at
  10 m, the mean of LINZ's New Zealand LiDAR 1 m DEM (CC BY 4.0, Toitū Te Whenua Land Information New Zealand).
  pysheds 0.5 left one valley-floor cell here with no flow direction, stopping the river (T-42).
- `consents/testville_list.csv`: a made-up council consent list for `test_consents.py` (T-136). Every consent, name,
  phone number, street ("Example Street", "Example Road") and district ("Testville") in it is invented; the
  coordinates are a made-up NZTM spot. The applicant and phone columns are there to prove they are never read.
