# Liquefaction layers in NZ: sources and licences (5 Dec 2026; light-model web summary via read-outside.sh, verify each before use)

## Verified: liquefaction layers with a service or download URL

I checked these against the council service or catalogue pages. Licences are quoted where stated. "None stated" means the page gives no licence, so the reuse terms are unclear.

| Council | Layer | Service / download URL | Licence (as stated) | Commercial-use restriction | Date |
|---|---|---|---|---|---|
| **Auckland Council** | Liquefaction Vulnerability Calibrated Assessment | Hub: https://data-aucklandcouncil.opendata.arcgis.com/datasets/65e62809d6154faa8d5301d82cc8caf3_0 · REST: https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services/Liquefaction_Vulnerability_Calibrated_Assessment/FeatureServer · Shapefile/GPKG/GDB etc. via `data-aucklandcouncil.opendata.arcgis.com/api/download/v1/items/65e62809d6154faa8d5301d82cc8caf3/…` | "Creative Commons Attribution 4.0 International" (catalogue record) | None in licence. Terms of use say maps are city-wide, not property-specific, and do not replace RMA/Building Act site investigations. | Source created 2022-08-07; modified 2022-08-17; record metadata "last updated: 28 November 2026" as displayed |
| **Auckland Council** | Liquefaction Vulnerability – Basic Assessment (FeatureServer layer 0) | https://services1.arcgis.com/n4yPwebTjJCmXB6W/ArcGIS/rest/services/Liquefaction_Vulnerability_Basic_Assessment/FeatureServer | None on the service. Copyright text: "Liquefaction Vulnerability Maps for the Auckland Region" Report by Omer Altaf, Liam Wotherspoon, Rolando Orense. University of Auckland | Not stated | No date on the service |
| **Christchurch City Council** | Liquefaction Vulnerability (layer 36 "LiquefactionVulnerability") | https://gis.ccc.govt.nz/server/rest/services/OpenData/LandCharacteristic/FeatureServer/36 | None on the layer (copyright and description blank) | Not stated | Fields include Study_Date, LastEditDate; no date value shown. Council page cites a 2020 study (Tonkin & Taylor) |
| **Wellington City Council** | Liquefaction Hazard Overlay – Draft District Plan (layer 10) | Hub: https://data-wcc.opendata.arcgis.com/datasets/WCC::liquefaction-hazard-overlay-draft-district-plan-ddp · REST: https://gis.wcc.govt.nz/arcgis/rest/services/DraftDistrictPlan/DraftDistrictPlan/MapServer/10 · CSV/Shapefile/GeoJSON/KML via the `data-wcc.opendata.arcgis.com/api/download/v1/items/4fe19779cbc243c29d9b330c99154291/` path | "No License Provided." The site footer says content is generally "licensed for re-use under a Creative Commons 4.0 International Licence" | Not restricted on the page. GNS disclaimer: "gives no warranties of any kind" and accepts no liability | Source created 2021-10-12; modified 2021-11-03; metadata updated 2025-05-03 |
| **Hawke's Bay Regional Council** | Heretaunga Plains Liquefaction Hazard Vulnerability | Hub: https://hbrcopendata-hbrc.opendata.arcgis.com/datasets/8c0b6f4f66fd492fb5b231e57410435a_0 · REST: https://gis.hbrc.govt.nz/server/rest/services/HazardPortal/Earthquake_Liquefaction/MapServer/0 · CSV/Shapefile/GeoJSON/KML via the `hbrcopendata-hbrc.opendata.arcgis.com/api/download/v1/items/8c0b6f4f66fd492fb5b231e57410435a/` path | "No License Provided." | None stated | Source created 2017-11-30; modified 2021-12-13 |
| **Tasman District Council** | TDC Environment: Hazards: Liquefaction Vulnerability Assessment (Level A), layer 8 | Hub: https://geohub.tasman.govt.nz/datasets/242fb2e6f1d8481c8e70c1ce764ee969_8 · REST: https://gispublic.tasman.govt.nz/server/rest/services/OpenData/OpenData_Environment_Hazards/MapServer/8 · CSV/Shapefile/GeoJSON/KML via `geohub.tasman.govt.nz/api/download/v1/items/242fb2e6f1d8481c8e70c1ce764ee969/` | "Creative Commons Attribution 4.0 International" | Not in the record. It says "See Terms of Use" but the terms are not included | Source created 2025-02-10; modified 2025-02-27. The page warns the "Updated" date does not reflect data currency |
| **Waikato Regional Council** | HAZ LIQUEFACTION LEVEL A (layer 0) | https://services.arcgis.com/2bzQ0Ix3iO7MItUa/ArcGIS/rest/services/HAZ_LIQUEFACTION_LEVEL_A/FeatureServer | None on the service. Copyright text: "© Waikato Regional Council 2021. Regional Hazards Portal Data. © Waikato Local Authority Shared Services (LASS) 2021" | Not stated | Copyright 2021; groundwater data to June 2021; no publication date |
| **Environment Canterbury** (regional, covers Canterbury districts) | Canterbury Liquefaction Susceptibility (MapServer, 20 layers, e.g. layers 3, 9, 26, 29, 30, 32) | https://gis.ecan.govt.nz/arcgis/rest/services/Public/Canterbury_Liquefaction_Susceptibility/MapServer | None on the service. Copyright text: "GNS Science, Beca, Lincoln University, University of Canterbury, Landcare Research, Golder Associates, Greg Curline, Coffey Geotechnics Ltd, Tonkin & Taylor Ltd, Environment Canterbury." | Not stated | Layer names carry years 2002–2026 |

Notes on the verified rows:
- The Auckland calibrated record and the Tasman record both state a CC BY 4.0 licence. CC BY 4.0 permits commercial use with attribution, but the Auckland and Tasman pages do not spell that out.
- Wellington and Hawke's Bay have no licence on the dataset page, so their reuse terms should be treated as unclear.

## Leads found in search only (not verified)

- **Nelson City Council:** Liquefaction_Hazard_Nelson FeatureServer at https://services1.arcgis.com/Y4k7lyf2XTGeQC6V/ArcGIS/rest/services/Liquefaction_Hazard_Nelson/FeatureServer. The directory returned a "Token Required" page, so layers and terms could not be read. The council's Nelson Plan liquefaction page returned HTTP 403.
- **Wellington (regional):** Greater Wellington has mapping.gw.govt.nz/…/GW/Emergencies_P/MapServer, which may hold liquefaction layers. Not checked.
- **Wellington City:** A WCC iteminfo page for layer 64 of the OperativeDistrictPlan service reportedly limits use to District Plan purposes. That is a different layer from the DDP layer above, and I did not open it.
- **Bay of Plenty Regional Council:** Natural_Hazards MapServer on gis.boprc.govt.nz, layers 10 and 11 (https://gis.boprc.govt.nz/server2/rest/services/BayOfPlentyMaps/Natural_Hazards/MapServer). Metadata was not opened. Source is the Tonkin & Taylor BOP Regional Liquefaction Vulnerability Assessment (April 2021). Tauranga is excluded.
- **Otago Regional Council:** Liquefaction_Hazard_and_Set_Rural_Exposure_Union FeatureServer, layer 0, at https://services6.arcgis.com/ALxeDxaeNjQo1Mf0/ArcGIS/rest/services/Liquefaction_Hazard_and_Set_Rural_Exposure_Union/FeatureServer. Covers Dunedin, built on GNS 2014/068 with a 2019 update. Also Glenorchy_Liquefaction_Vulnerability_Mapping on the same server.
- **Clutha District:** GNSLiquefaction MapServer, layer 0, at https://gis.cluthadc.govt.nz/arcgis/rest/services/GNSLiquefaction/MapServer/0.
- **Queenstown Lakes:** https://gis.qldc.govt.nz/server/rest/services/Hazards/Liquefaction/FeatureServer/4.
- **Tararua District:** "Tararua Liquefaction Vulnerability" on data.govt.nz (https://catalogue.data.govt.nz/dataset/tararua-liquefaction-vulnerability). Not opened.
- **Manawatū-Whanganui (Horizons):** No open liquefaction layer found. Only a 2016 GNS lifelines report was located.
- **Gisborne:** "Land Areas Susceptible To Liquefaction" on data.govt.nz. Not opened.

## Could not verify

- **Christchurch catalogue record** ("Liquefaction Vulnerability (OpenData)"): HTTP 404. Its licence is unknown.
- **Waikato catalogue record** (waikato-liquefaction-level-a5): HTTP 404. Its licence is unknown.
- **Auckland licence page** (user-licence-auckland-council-open-data): HTTP 406, so the Auckland Council licence wording is unverified. Search snippets say it warns that third-party-sourced data may not allow on-supply.
- **Dunedin City Council:** no DCC-owned liquefaction layer was found. The Otago Regional Council PDF on Dunedin could not be read (binary PDF).
- **Christchurch ccc.govt.nz Terms of use and Copyright** pages were linked but not opened.

## Summary

- No council page I read states an explicit clause restricting commercial use. The clauses I found are use caveats (not property-specific, not a replacement for site investigation), not licence restrictions.
- Two verified datasets have an explicit CC BY 4.0 licence: Auckland (Calibrated Assessment) and Tasman. Wellington and Hawke's Bay state "No License Provided". Waikato and Environment Canterbury carry copyright text only.
- Date fields on several catalogue pages show "last updated" values in late 2026, which I have reported as displayed. They may be unreliable.

Sources:
- [Auckland Calibrated Assessment catalogue](https://catalogue.data.govt.nz/dataset/liquefaction-vulnerability-calibrated-assessment2)
- [Auckland Basic Assessment FeatureServer](https://services1.arcgis.com/n4yPwebTjJCmXB6W/ArcGIS/rest/services/Liquefaction_Vulnerability_Basic_Assessment/FeatureServer)
- [CCC OpenData layer 36](https://gis.ccc.govt.nz/server/rest/services/OpenData/LandCharacteristic/FeatureServer/36)
- [CCC liquefaction page](https://ccc.govt.nz/environment/land/liquefaction)
- [WCC DDP catalogue](https://catalogue.data.govt.nz/dataset/liquefaction-hazard-overlay-draft-district-plan-ddp3)
- [HBRC Heretaunga catalogue](https://catalogue.data.govt.nz/dataset/heretaunga-plains-liquefaction-hazard-vulnerability2)
- [Tasman catalogue](https://catalogue.data.govt.nz/dataset/tdc-environment-hazards-liquefaction-vulnerabilty-assessment-level-a)
- [Waikato Level A FeatureServer](https://services.arcgis.com/2bzQ0Ix3iO7MItUa/ArcGIS/rest/services/HAZ_LIQUEFACTION_LEVEL_A/FeatureServer)
- [ECan Canterbury Liquefaction Susceptibility MapServer](https://gis.ecan.govt.nz/arcgis/rest/services/Public/Canterbury_Liquefaction_Susceptibility/MapServer)
- [Nelson Liquefaction FeatureServer (token required)](https://services1.arcgis.com/Y4k7lyf2XTGeQC6V/ArcGIS/rest/services/Liquefaction_Hazard_Nelson/FeatureServer)
- [BOPRC Natural Hazards MapServer](https://gis.boprc.govt.nz/server2/rest/services/BayOfPlentyMaps/Natural_Hazards/MapServer/layers)
- [ORC Liquefaction_Hazard_and_Set_Rural_Exposure_Union](https://services6.arcgis.com/ALxeDxaeNjQo1Mf0/ArcGIS/rest/services/Liquefaction_Hazard_and_Set_Rural_Exposure_Union/FeatureServer)
- [Clutha GNSLiquefaction MapServer](https://gis.cluthadc.govt.nz/arcgis/rest/services/GNSLiquefaction/MapServer/0)

# Council open-data licences (5 Dec 2026, read-outside summary; verify before enabling)

## Summary

I could only retrieve primary licence text for three of the seven sources: Christchurch, Canterbury Maps, and BOPRC's website terms. Waikato and Auckland have only search-snippet evidence, and the other sources have nothing verified.

The quotes below were extracted by a summarising fetch tool, not copied directly from the page source. Check them against the live pages before relying on them.

| # | Source | Status | Licence found |
|---|---|---|---|
| 1 | Christchurch City Council | Verified (partial) | CC BY 4.0 default; District Plan data under CC BY 3.0/4.0 NZ |
| 2 | Environment Canterbury / Canterbury Maps | Verified, with a conflict | CC BY 4.0 on open data page; general terms restrict republishing |
| 3 | Waikato Regional Council | Unverified (snippets only) | CC BY 4.0 default; environmental-data consent clause; hazards portal CC BY-ND 4.0 |
| 4 | Otago Regional Council | Not found | No ORC licence found |
| 5 | Bay of Plenty Regional Council | Website terms verified; no open-data licence found | Non-commercial website licence |
| 6 | Queenstown Lakes District Council | Not found | Only general website copyright statement (unverified) |
| 7 | Auckland Council | Unverified (snippets only) | CC BY 4.0 default; third-party data may prohibit on-supply |

## 1. Christchurch City Council

- **Geospatial page** (https://www.ccc.govt.nz/the-council/geospatial-services): "All data, unless specifically stated, is licensed under a Creative Commons Attribution 4.0 International Licence." The reader described this text as coming from a "Geospatial datasets and maps" page, so confirm which page carries it.
- **Maps terms** (https://ccc.govt.nz/contact-us/about-this-site/terms/maps-terms): "Data is supplied under Creative Commons 4.0 BY license and is under copyright of Christchurch City Council." The page links the licence to creativecommons.org/licenses/by/4.0/legalcode, which I did not fetch.
- **District Plan data sources** (https://ccc.govt.nz/the-council/plans-strategies-policies-and-bylaws/plans/christchurch-district-plan/additional-information/data-sources): "These data sources have been licensed for re-use under the Creative Commons 3.0 and 4.0 New Zealand licence." So some layers may carry the NZ licence instead of the international one.
- **Not found:** the URL given in the request (ccc.govt.nz open data terms) returned 404. The gis.ccc.govt.nz root had no licence text.
- **Commercial-use or on-supply clause:** none found on the pages above.

## 2. Environment Canterbury / Canterbury Maps

- **Open data page** (https://canterburymaps.govt.nz/help/open-data/): "All data unless specifically stated is licensed under a Creative Commons Attribution 4.0 International License." Suggested credit: "Sourced from the CanterburyMaps and partners and licensed for reuse under the CC BY 4.0 licence." The page says a small percentage of data is "not available for re-use," typically because it was acquired under a prohibited licence or is not owned by a partner.
- **Terms and conditions** (https://canterburymaps.govt.nz/about/terms-and-conditions/):
  - Clause 1: the site "may be used for personal and business purposes." It also says "you are not permitted to copy or republish any substantial amount of the information from this website" without "the prior written consent of the aforementioned Councils."
  - Clause 2: boundary information is "derived under licence from LINZ Digital Cadastral Database (Crown Copyright Reserved)."
  - Clause 10: "Information from this web site may not be used for the purposes of any legal disputes."
- **Conflict to resolve:** the general terms' republishing restriction sits awkwardly with the CC BY 4.0 open-data statement. I could not tell from the sources whether the open-data licence overrides it for downloaded datasets.
- **Not verified:** opendata.canterburymaps.govt.nz returned only the title "Canterbury Maps Open Data," so its own terms page is unconfirmed.
- **Commercial-use or on-supply clause:** no explicit ban on commercial use. The republishing restriction above is the closest equivalent.

## 3. Waikato Regional Council (unverified)

- data.waikatoregion.govt.nz refused the connection. The terms page at www.waikatoregion.govt.nz/services/maps/terms-of-use returned empty content, and the other host variants failed.
- From search snippets only:
  - The Data Catalogue is said to be licensed under CC BY 4.0 unless otherwise specified.
  - For environmental data, "copying, adapting or republishing requires the prior written consent of the Council." This is the most likely on-supply restriction, but the wording is unverified.
  - The Regional Hazards Portal terms say content is "Licensed under CC BY-ND 4.0." That is a no-derivatives licence and conflicts with the CC BY default.
  - Some data comes from GeoNet under CC BY 3.0 NZ.
- **Commercial-use clause:** none found.

## 4. Otago Regional Council (not found)

- maps.orc.govt.nz returned a default "IIS Windows Server" page, not the hub.
- orc.govt.nz environmental data page: no licence in the first 100,000 characters. The rest was not read.
- From search snippets only, and unverified:
  - One data.govt.nz listing shows "No License Provided."
  - An ArcGIS layer lists ORC as copyright holder and says LINZ inputs are CC BY 4.0.
- **Conclusion:** no ORC-wide open data licence was found. Licensing appears to vary by dataset.
- **Commercial-use clause:** none found.

## 5. Bay of Plenty Regional Council

- **Website terms** (https://www.boprc.govt.nz/website-terms-of-use/), verified:
  - "BOPRC owns all copyright and other proprietary rights in the website."
  - BOPRC grants "a licence to reproduce, store, and use the website and the content" with the limit "for personal, informational and non-commercial purposes only."
  - Reuse must "acknowledge the source and copyright status of the material."
  - "Permission to reproduce third party copyrighted material must be obtained from the copyright holder(s) concerned."
  - Reproducing or framing site material on another site requires "express written permission."
- **Commercial-use clause:** yes. The non-commercial limit above is an explicit prohibition on commercial use. It is written for the website and its content. Whether it covers downloadable datasets is unconfirmed.
- **Open data hub:** the URL I tried returned 404. The hub's own licence was not found. The terms page says it does not name an open data licence, and it lists envdata.boprc.govt.nz as a subsidiary site whose terms I did not check.
- One catalogue listing shows "No License Provided" (snippet, unverified).

## 6. Queenstown Lakes District Council (not found)

- qldc.govt.nz home page: no licence text, but it links to the GIS hub at https://gis-qldc.hub.arcgis.com/.
- The GIS hub page returned only the title "Spatial Data Hub," with no licence.
- The website terms URL redirected to a bot-check page and was not retrieved.
- From search snippets only, unverified: copyright in site material belongs to QLDC, and visitors may not reproduce it without permission except as the terms allow.
- **Commercial-use clause:** none verified.

## 7. Auckland Council (unverified)

- https://www.aucklandcouncil.govt.nz/en/geospatial/council-open-data/user-licence-auckland-council-open-data.html, the aucklandcouncil.govt.nz .aspx variant, and new.aucklandcouncil.govt.nz all returned HTTP 406. The data-aucklandcouncil portal returned only its title.
- From search snippets only, unverified:
  - Council-owned data is licensed CC BY 4.0 unless stated otherwise.
  - There is a category, "Data that is licensed for one specified use only."
  - Third-party data is governed by the copyright owner's terms, and the council is not responsible for its accuracy.
  - The user licence page says that where data was acquired from a third party under a licence, that licence "may prohibit on-supply." This is the clause you asked about. I could not read its exact wording.
- The Cotality agreement that excludes on-supply is a private contract with a commercial data reseller. It is not a council licence, so I have not treated it as Auckland's terms.

## Gaps and next steps

- None of the seven sources had verified service-level terms (the ArcGIS item licence or terms of use). Those need checking in each service's item page or metadata.
- To confirm the Auckland third-party clause, Waikato's environmental-data clause and the Canterbury conflict, open the live pages in a browser.
- The dates matter. These pages may have changed since the search indexes were built, so check them against the current versions.

Sources:
- [CCC geospatial services](https://www.ccc.govt.nz/the-council/geospatial-services)
- [CCC maps terms](https://ccc.govt.nz/contact-us/about-this-site/terms/maps-terms)
- [CCC District Plan data sources](https://ccc.govt.nz/the-council/plans-strategies-policies-and-bylaws/plans/christchurch-district-plan/additional-information/data-sources)
- [Canterbury Maps open data](https://canterburymaps.govt.nz/help/open-data/)
- [Canterbury Maps terms and conditions](https://canterburymaps.govt.nz/about/terms-and-conditions/)
- [Waikato terms of use (not retrieved, snippet only)](https://www.waikatoregion.govt.nz/services/maps/terms-of-use)
- [ORC environmental data](https://www.orc.govt.nz/environment/maps-and-data/environmental-data/)
- [BOPRC website terms](https://www.boprc.govt.nz/website-terms-of-use/)
- [QLDC GIS hub](https://gis-qldc.hub.arcgis.com/)
- [Auckland Council user licence (not retrieved, snippet only)](https://www.aucklandcouncil.govt.nz/en/geospatial/council-open-data/user-licence-auckland-council-open-data.html)

# Auckland Council open-data licence (web-read of the user licence page, 5 Dec 2026)

**(1) Licence**

"All data, unless specifically stated, is licensed under a Creative Commons Attribution 4.0 International Licence."

**(2) Clauses on third-party data, on-supply, copying, and reuse restrictions**

- Permitted reuse: "You can re-use this data in: maps, websites, printed material, published applications."
- Heading: "Data that is licensed for one specified use only"
- "There is a small portion of our data that is not available for re-use."
- "This is for two main reasons:"
- "The licence for the data, where the data was acquired from a third party under a licence, may prohibit on-supply."
- "The data is of a sensitive nature containing personal or private information, or it is a draft and not yet released for consultation."
- "For example, the following datasets are licensed for a specified use:" followed by "soils layer provided by LandCare", "property information from LINZ", and "DOC conservation areas".
- "We may release some of these datasets to contractors working for us, under the terms and conditions tied to their contract."

The page says nothing explicit about commercial use or copying.

**(3) Attribution wording**

The page gives no exact attribution text. It says: "You must attribute the data back to its original creator and have this licence associated with the data at all times. This is available from the metadata information in the Details tab of the dataset."

**Which datasets the restrictions apply to**

The restrictions cover "a small portion" of council data, which the page says is not available for re-use. The page names three datasets as examples of specified-use-only data: the soils layer provided by LandCare, property information from LINZ, and DOC conservation areas. Because the page introduces them with "For example," this is not a complete list. The page does not say which other datasets fall under the sensitive or draft category.
