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
