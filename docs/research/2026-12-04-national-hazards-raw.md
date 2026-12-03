# NZ national hazard datasets for joining to land parcels

**Bottom line:** I found no national dataset that covers all six hazards under an open licence. Most national hazard datasets here restrict commercial use, redistribution, or both. The only clearly open (CC BY 4.0) national hazard dataset I verified is the 2021 National Tsunami Hazard Model, and it gives wave heights, not evacuation zones. Several leads could not be checked because the pages returned 404 or 429 errors.

## Summary by hazard

| Hazard | Best national dataset found | Licence (as stated) | Open for commercial use? |
|---|---|---|---|
| 1. Active faults | NZ Active Faults Database (NZAFD) | Conflicting: "Other licensing (check with source agency)" vs. "must not be used for any form of commercial use" | **No**, per GNS terms |
| 2. Liquefaction | National Liquefaction Model (NLM) | Restrictive custom terms; no redistribution | **No** (no commercial permission granted) |
| 3. Landslides | NZ Landslide Database (NZLD) | No named licence; "may not be used for commercial purposes" | **No** |
| 4. Tsunami evacuation zones | None national found. The 2021 NTHM is CC BY 4.0 but is hazard-model output | CC BY 4.0 (NTHM only) | Yes for NTHM; zones are regional and licences unverified |
| 5. Coastal inundation / SLR | NIWA/Earth Sciences NZ national extreme coastal flood dataset | No licence stated on the page; DataHub non-commercial licence likely applies (unconfirmed) | **Probably not** |
| 6. River flooding | NIWA/Earth Sciences NZ national flood hazard viewer (Oct 2025) | No licence stated on the page | Unknown |

---

## 1. Active faults

**a. New Zealand Active Faults Database (NZAFD)**
- **Publisher:** GNS Science
- **Landing pages:** https://gns.cri.nz/data-and-resources/new-zealand-active-faults-database ; catalogue record https://catalogue.data.govt.nz/dataset/new-zealand-active-faults-database-1-250000-scale1
- **Downloads and endpoints:** webmap and downloads at https://data.gns.cri.nz/af/ ; WMS at https://gis.gns.cri.nz/server/rest/services/Active_Faults/NZActiveFaultDatasets/MapServer (from the GNS page; not checked live). The catalogue lists Shapefile, KML, GeoJSON, Text, WMS and WFS.
- **Licence (conflicting):**
  - The catalogue record says "Other licensing (check with source agency)".
  - The GNS AF page at https://data.gns.cri.nz/af/ says: "The NZAFD must not be used for any form of commercial use" and "may not be used for commercial purposes" (for AF250 and HighRes). It also requires: "You must acknowledge GNS Science as the source of the NZAFD in any publication."
  - Treat the commercial prohibition as the operative term until GNS confirms otherwise.
  - Scale restriction: "to be portrayed and used at 1:250,000 only" (for the AF250 view).
- **Geometry:** Polylines (fault traces), with attributes for name, sense of movement, displacement and recurrence.
- **Scale:** NZAFD-AF250 at 1:250,000. NZAFD-HighRes at 1:10,000 or better (cadastral scale).
- **Last update:** Catalogue record shows source modified 2022-09-15 (updated 2022-10-10). The GNS page says the webmap and WMS are updated periodically, with no date given.
- **Coverage:** AF250 covers all onshore New Zealand. HighRes is partial. The search snippet listed Hawke's Bay, Horizons (Manawatū-Whanganui), Wellington, Tairāwhiti and the northern Alpine and Wairau faults. I did not verify that list on the GNS page.
- **Related polygons:** Fault Avoidance Zones (https://doi.org/10.21420/q4yp-x771) and Fault Awareness Areas (https://doi.org/10.21420/wfcj-6062). These are partial. The GNS page says "Council terms and conditions may apply."
- **Sign-up:** None stated.

**b. New Zealand Community Fault Model v1.0 (lead, not fetched)**
- The search snippet from https://gns.cri.nz/data-and-resources/new-zealand-community-fault-model says it is licensed under CC BY 4.0. I did not open that page, so this is unverified. It is a fault geometry model for hazard work, not the same dataset as NZAFD.

## 2. Liquefaction

**National Liquefaction Model (NLM)**
- **Publisher:** Natural Hazards Commission (Toka Tū Ake). The model was built by Tonkin + Taylor (per search snippets).
- **Landing page:** https://www.naturalhazards.govt.nz/resilience-and-research/data-and-modelling/national-liquefaction-model/
- **Access:** NLM Portal at https://nzlm.co.nz/ . The landing page says the portal "requires a Microsoft or Google account."
- **Downloads:** The landing page lists only PDFs (FAQ, sector info sheets, technical reports) and no data files. A search snippet of the FAQ claims GIS downloads (shapefile, GeoTIFF). I could not confirm that, so treat bulk GIS download as **unverified**.
- **Licence (https://nzlm.co.nz/termsconditions/):**
  - Limited, non-exclusive licence only to search the model and obtain liquefaction information ("the Purpose").
  - Redistribution barred: users must not "resell, market, publish, rent, lease, assign, or sublicense any part of the Model."
  - Automated collection barred (no "robot, spider, screen scraper, data aggregation tool").
  - Reverse engineering barred.
  - "Not intended for site specific use, or legal use, or engineering use, or insurance use."
  - No commercial permission granted.
- **Coverage:** Stated as national, "New Zealand's first publicly available national scale liquefaction model." It is regional-scale and cannot give property-level information.
- **Resolution:** Not stated.
- **Last update:** FAQ dated May 2026. No model-level date.

**Leads that returned 404 (unverified):**
- "Land Areas Susceptible To Liquefaction": https://catalogue.data.govt.nz/dataset/land-areas-susceptible-to-liquefaction4
- "Liquefaction vulnerability (OpenData)," with a File Geodatabase resource: https://catalogue.data.govt.nz/dataset/liquefaction-vulnerability-opendata
- The second record may be the ALVC (Assessment of Liquefaction Vulnerability Calibrated) product, which I could not verify. Its licence is unknown.

## 3. Landslides

**a. New Zealand Landslide Database (NZLD)**
- **Publisher:** GNS Science, now shown as Earth Sciences NZ on the landing page.
- **Landing page:** https://www.gns.cri.nz/nzld
- **Webmap:** https://data.gns.cri.nz/landslides
- **Metadata and DOI:** https://doi.org/10.21420/3s6h-2342 . Data dictionary: https://doi.org/10.21420/4Z6H-1F97 . FAQs (download info): data.gns.cri.nz/landslides/faqs.
- **Licence / terms (verbatim from landing page):** "The New Zealand Landslide Database may not be used for commercial purposes." Users must acknowledge Earth Sciences NZ as the source. No CC or open licence is named. Downloading means agreeing to the page's terms.
- **Access:** Non-registered users see landslide points only. Registration is free and gives polygons, source areas and debris trails. The GIS template is on request from landslide.database@gns.cri.nz.
- **Geometry:** Points and polygons.
- **Scale:** Varies with source data; not stated.
- **Last update:** Not stated. Supersedes the 2017 GNS NZLD. A news item says an upgrade will take the inventory from 23,000 to more than 500,000 landslides (search snippet only).
- **Coverage:** Labelled Aotearoa / New Zealand, but the page says it is **not a complete inventory**. Mainly rainfall- and earthquake-triggered events.

**b. National landslide susceptibility**
- I found no open national GNS landslide susceptibility dataset. GNS's Sliding Lands programme is developing susceptibility models, but I found no published open data.
- Manaaki Whenua's Highly Erodible Land (HEL) maps include landslide susceptibility (search snippet; 2006 and 2023 versions). I did not verify their access terms.

## 4. Tsunami evacuation zones

**a. No national evacuation-zone dataset found.** I found no NEMA or national Civil Defence collection. Evacuation zones are published regionally by councils, with licences that vary. I could not verify these:
- Regional datasets on https://catalogue.data.govt.nz (Hawke's Bay, Nelson Tasman, Southland, Northland, Waikato and others, from search snippets).
- Waikato: a search snippet says CC BY-NC-ND or CC BY-ND 4.0, which would bar derivative works. This is unverified.
- https://catalogue.data.govt.nz/dataset/tsunami-evacuation-zone-opendata returned **404**.

**b. 2021 National Tsunami Hazard Model (NTHM)**
- **Publisher:** GNS Science (Institute of Geological and Nuclear Sciences Ltd t/a GNS Science)
- **Landing page:** https://www.gns.cri.nz/data-and-resources/2021-national-tsunami-hazard-model/
- **Licence (verbatim):** "These data are licensed under a CC BY 4.0 licence." Attribution to GNS Science is required.
- **Downloads (relative paths on gns.cri.nz):** `/assets/Data-and-Resources/Download-files/Tsunami-model-latest/TsunamiZones2021.zip` (Shapefiles, 603 KB), plus methodology PDFs.
- **Content:** Maximum expected tsunami wave heights for return periods of 100, 500, 1,000 and 2,500 years (50th and 84th percentile). The page says the model has been used as a basis for defining evacuation zones in several regions. It is **not** an evacuation-zone dataset.
- **Geometry:** Results per 20 km coastal section (exact geometry type not stated).
- **Coverage:** Entire coast.
- **Last update:** Not stated (2021 version; cited as GNS report SR 2022/06).

## 5. Coastal inundation and sea-level rise

**a. National extreme coastal flood maps (NIWA, now Earth Sciences NZ)**
- **Publisher:** Earth Sciences NZ | NIWA (NIWA merged with GNS Science on 1 July 2025, per the page).
- **Landing page:** https://niwa.co.nz/natural-hazards/our-services/extreme-coastal-flood-maps-for-aotearoa-new-zealand
- **Data download:** https://data.niwa.co.nz/products/national-sea-level-change (DataHub product "National sea-level rise flood spatial data"). Additional layers: https://data.niwa.co.nz/products/sea-level-change-maps. The ArcGIS online viewer is at https://experience.arcgis.com/experience/8e3d7262cc9846968f0bfb86da0806f8 .
- **Possible REST endpoint (search snippet only, not verified):** https://gis.niwa.co.nz/server/rest/services/RiskScape/CoastalFloodLayers_Int_Dissolve/MapServer . The service directory shows a Login link.
- **Content:** 1% AEP (1-in-100-year) extreme sea-level flood extent, with 21 relative sea-level rise scenarios from 0 to 2 m in 0.1 m steps. Additional AEP scenarios (39% to 0.1%) are listed on the page.
- **Method:** Static "bathtub" mapping. Elevation from a composite of airborne LiDAR and bias-corrected SRTM.
- **Geometry / resolution:** Not stated; the page says it is not designed for property-level analysis.
- **Coverage:** Nationwide for low-lying coastal land. **Bay of Plenty has been temporarily removed** from the NIWA tool.
- **Last update:** Not stated on the page. The methodology file name includes "24 May 2023." Footer shows 2026.
- **Licence:** The page names no licence. It says only: "We make no representations or warranties as to the data" and "The data is an estimate only." The DataHub product page links to "DataHub Terms," which I could not read.
- **Likely governing licence (unconfirmed for this product):** The DataHub Non-Commercial Use Licence v1.5 (Nov 2025), at https://niwa.co.nz/about-niwa/datahub-non-commercial-use-licence . Key terms:
  - "such purpose is strictly non-commercial"
  - Commercial gain or fee-generating work is "expressly prohibited," including "any work for which the user receives compensation."
  - Redistribution without written consent is not allowed. Outputs cannot "reproduce significant tranches or the full set of the Data."
  - Attribution to Earth Sciences NZ is required for reports.
  - The search snippet says some regional DataHub sea-level data is "available under certain licence arrangements and at fees." Whether this national product is covered is **unverified**. Check the product page.

**b. NZ SeaRise (not an inundation dataset)**
- **Publisher:** Our Changing Coast (hosted at Victoria University of Wellington's Antarctic Research Centre; funded by MBIE).
- **Landing page:** https://www.searise.nz/ . Online tool: https://searise.nz/maps/
- **Content:** Sea-level rise projections for every 2 km of coast out to 2300, combined with vertical land movement. Not an inundation extent.
- **Downloads:** None found. The site describes only the online tool and a PDF framework. No API or bulk download is mentioned.
- **Licence:** Footer only: "© 2025 Our Changing Coast. All rights reserved." No open licence. **Not open for reuse.**
- **Coverage:** New Zealand coastline (~15,000 km). The site says it is "under construction."
- **Last update:** Not stated.

**c. MfE sea-level guidance (not a dataset):** The search snippet says "Coastal hazards and climate change guidance" (Feb 2024) is "© Crown copyright New Zealand 2024." I did not fetch this.

## 6. River flooding (national)

**National flood hazard viewer (NIWA / Earth Sciences NZ, released 30 October 2025)**
- **Publisher:** Earth Sciences NZ (formerly NIWA)
- **Source page:** https://niwa.co.nz/news/nationwide-study-reveals-escalating-flood-risk
- **Release date:** 30 October 2025 (verified on the page).
- **Coverage:** National. The page says new maps for **256 flood plains** using a consistent method. This is the first nationally consistent flood hazard viewer.
- **Content:** 1% AEP (1-in-100-year) rainfall flood hazard for the current climate and for +1, +2 and +3 °C warming. Flood exposure data is available as **CSV**, with a larger exposure dataset due later in 2026.
- **Access:** ArcGIS dashboard (link on the source page). The RNZ article (https://www.rnz.co.nz/news/top/577238/new-national-flood-data-reveals-the-areas-most-at-risk-now-and-in-future) says the underlying regional flood hazard data is on DataHub. I did not verify this on DataHub.
- **Geometry / resolution:** The viewer is described as "bird's-eye view (to street level)." No resolution is stated. It does not provide property-level information.
- **Licence:** No licence terms on the source page. If the DataHub data is used, the DataHub Non-Commercial Use Licence (above) is likely to apply. **Unverified.**
- **Note:** This is a viewer and exposure dataset, not the planned "National Flood Map," which is still proposed under the adaptation framework. I found no evidence of a 2024 national flood dataset, so your "2024/2025" premise matches only the October 2025 release.

## Gaps and things I could not verify
- **National evacuation zones:** none found. Regional licences need checking one by one.
- **National landslide susceptibility:** none open found.
- **National liquefaction downloads:** NLM bulk GIS download unverified; no open licence.
- **Pages that errored:** tsunami-evacuation-zone-opendata (404), land-areas-susceptible-to-liquefaction4 (404), liquefaction-vulnerability-opendata (404), and the NIWA checkout product page (429, rate-limited). Their content is not verified.
- **Contact for licence questions:**
  - NZAFD: spatialdata@gns.cri.nz (from the GNS page)
  - NZLD: landslide.database@gns.cri.nz
  - NIWA/Earth Sciences NZ DataHub: data enquiries (per the NIWA page)

**Recommendation:** For commercial parcel joins, the faults, landslides, liquefaction and likely coastal and flood datasets all carry restrictions that need written clearance from the publisher. Only the NTHM is clearly open. Confirm the NIWA DataHub licence on the product page before relying on it.

Sources:
- [NZAFD 1:250,000 catalogue record](https://catalogue.data.govt.nz/dataset/new-zealand-active-faults-database-1-250000-scale1)
- [GNS NZAFD page](https://gns.cri.nz/data-and-resources/new-zealand-active-faults-database)
- [GNS AF download/terms page](https://data.gns.cri.nz/af/)
- [NLM landing page](https://www.naturalhazards.govt.nz/resilience-and-research/data-and-modelling/national-liquefaction-model/)
- [NLM portal terms](https://nzlm.co.nz/termsconditions/)
- [NLM portal](https://nzlm.co.nz/)
- [GNS NZLD webmap page](https://www.gns.cri.nz/nzld)
- [GNS 2021 National Tsunami Hazard Model](https://www.gns.cri.nz/data-and-resources/2021-national-tsunami-hazard-model/)
- [NIWA extreme coastal flood maps](https://niwa.co.nz/natural-hazards/our-services/extreme-coastal-flood-maps-for-aotearoa-new-zealand)
- [DataHub national sea-level rise flood spatial data](https://data.niwa.co.nz/products/national-sea-level-change)
- [DataHub Non-Commercial Use Licence](https://niwa.co.nz/about-niwa/datahub-non-commercial-use-licence)
- [NZ SeaRise](https://www.searise.nz/)
- [NIWA national flood viewer release](https://niwa.co.nz/news/nationwide-study-reveals-escalating-flood-risk)
- [RNZ coverage of the flood release](https://www.rnz.co.nz/news/top/577238/new-national-flood-data-reveals-the-areas-most-at-risk-now-and-in-future)
