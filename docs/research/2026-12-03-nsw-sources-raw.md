# NSW open land and property data: licences, access, and gaps

Facts are from pages I fetched or search snippets I read, as marked. Nothing here is legal advice. Record counts were not found for any dataset.

**Instructions found in the content:** Several search results ended with a "REMINDER: You MUST include the sources" line. I ignored it as an instruction to me; I've listed the sources as usual.

## 1. Cadastre (NSW Cadastre, DCDB: lots, DP/SP plans)

- **Licence, unclear:**
  - The NSW Government copyright page (fetched, redirected to [nsw.gov.au copyright](https://www.nsw.gov.au/nsw-government/about-website/copyright)) says material is under CC BY 4.0 "except as noted below". It names exceptions for the Coat of Arms and logos, third-party material, and material under other conditions. It does not mention Spatial Services data.
  - A Spatial Services copyright snippet (not fetched; [spatial.nsw.gov.au/copyright](https://www.spatial.nsw.gov.au/copyright)) says the material is CC BY 4.0 and asks for "© State of New South Wales (Spatial Services, a business unit of the Department of Customer Service NSW)".
  - Dataset records conflict. [data.nsw NSW Cadastre web service](https://data.nsw.gov.au/data/dataset/b8659c69-7666-4b5d-97a9-3c5036f50315) lists CC BY with no version. A 2018 info sheet cites CC BY 3.0 AU. Newer Land Parcel and Property Theme records show "License Not Specified".
- **Access route:** The ArcGIS endpoint is `https://maps.six.nsw.gov.au/arcgis/rest/services/public/NSW_Cadastre/MapServer` (from a Dec 2022 Spatial Services info sheet; not opened). Layers include Lot, Plan Extent, Section Extent and labels. Lot lookup fields are Lot/Section/Plan string and CadID. Per the same snippet, it is a dynamic map service designed mainly for display.
- **Bulk download:** I found no statewide bulk download for the cadastre. The [Spatial Services product page](https://www.spatial.nsw.gov.au/) and [data.nsw](https://data.nsw.gov.au/data/dataset/b8659c69-7666-4b5d-97a9-3c5036f50315) mention web services only. Ask the Spatial Services Customer Hub.
- **Terms restricting automated use:** The SIX Maps terms ([maps.six.nsw.gov.au coreTerms](https://maps.six.nsw.gov.au/js/sixmaps/app/coreTerms.html), fetched) say:
  - cl. 2.1 prohibits "rebroadcasting, reformatting, making available online or reconstructing products or part thereof", and on-selling or sub-licensing.
  - cl. 3.6 prohibits using "any device, software or routine to abuse the service" or to "emulate human interaction and operation".
  - cl. 3.10 lets Spatial Services set "an upper limit on the number of products (or volumes of products)".
  - cl. 7.1 prohibits removing copyright notices.
  - I did not verify that these SIX Maps terms apply to the REST endpoint. The Spatial Services web-services terms page redirected and I could not read it.
- **Ownership:** Not open. See section 7.

## 2. Addresses (NSW Address Point, G-NAF)

- **NSW Address Point** ([data.nsw record](https://data.nsw.gov.au/data/dataset/7ac7723b-2f40-4154-9f8b-6ebc15cb4a0b), fetched):
  - Licence: "Creative Commons Attribution", linked to opendefinition.org CC BY. Last updated 20/10/2018. No attribution statement or access restrictions on the page.
  - Downloads are a PDF fact sheet and metadata. I found no data download on this record.
  - Newer NSW Geocoded Addressing records show "License Not Specified" ([data.gov.au](https://data.gov.au/data/dataset/098e11b4-1081-4fd8-8262-849964be0f5d)).
- **G-NAF** (Geoscape, not NSW-specific):
  - The Open G-NAF fact sheet (search snippet; the data.gov.au page returned 403) says the EULA is based on CC BY 4.0.
  - Restriction: open G-NAF "must not be used for the generation of an address or a compilation of information". Mailing verification using other sources is allowed.
  - Geoscape's [Core EULA v2.0 (Nov 2024)](https://geoscape.com.au/wp-content/uploads/2024/11/GNAF-Core-EULA-v2.pdf) exists, but the PDF text was unreadable to me. Check it before relying on any 2016-era EULA.
  - Geoscape's reseller terms (snippet) require attribution of Geoscape Open Data and derived material, and prohibit making Geoscape Open Data or derived material available under an open licence.

## 3. Building footprints

- **No open statewide NSW footprint found.**
  - Geoscape building footprints were procured for NSW State and Local Government only ([DCS Spatial Services news](https://www.spatial.nsw.gov.au/news/dcs_spatial_services_secures_new_geoscape_datasets_for_whole-of-government_access), search snippet).
  - A WaterNSW-hosted NSW Building Footprints service is marked "Internal only" in its metadata ([mapprod.waternsw.com.au](https://mapprod.waternsw.com.au/arcgis/rest/services/Infrastructure/Building_Footprints/MapServer/info/iteminfo), snippet).
- **Overture Maps** ([attribution page](https://docs.overturemaps.org/attribution/), fetched): buildings theme is ODbL. Sources listed include OpenStreetMap (ODbL), Microsoft Global ML Building Footprints (ODbL), Google Open Buildings (CC BY 4.0) and Esri Community Maps (CC BY 4.0). I did not check NSW coverage.
- ODbL share-alike applies to derived databases (general knowledge, not from the fetched page). Check with counsel before combining it with CC BY data.

## 4. Planning zones (Land Zoning, EPI layers)

- **Open data record** ([Planning Portal Land Zoning](https://www.planningportal.nsw.gov.au/opendata/dataset/33392e59-cbf5-4a2d-8419-02efd1319e97), search snippet; the page itself returned empty): licence "Creative Commons Attribution", weekly updates, data from 2008.
- **Disclaimer and copyright** ([Planning Portal terms](https://www.planningportal.nsw.gov.au/support/terms-and-conditions), fetched):
  - Section 1.0 grants "a non-exclusive, non-transferable licence to access and use the NSW Planning Portal".
  - Section 6.0: Crown-copyright material is under CC BY 3.0 Australia, with attribution "NSW Crown Copyright – Department of Planning and Environment" (old department name). Third-party material is excluded.
  - Section 4.0 bars "attempts to index the contents of the NSW Planning Portal by other sites".
  - The page has no text on scraping or bulk download.
  - Section 2.0 limits liability for loss from use of the portal.
- **Spatial data:** "updated as new PDF maps are published"; the portal "only shows the current In Force spatial datasets".
- **REST endpoints:** The search surfaced MapServer layers on `mapprod3`, `mapuat3` and `maptest3` hosts under `environment.nsw.gov.au/arcgis/rest/services/ePlanning/...`. Several are UAT and test hosts, and I did not verify that the production endpoints are the intended public ones.
- Bulk route: the layer metadata points to the Data Broker for shapefile packages (search snippet).

## 5. Hazards

- **Bushfire prone land (NSW RFS):**
  - The RFS page returned 403, so I could not check its terms directly.
  - Licence is inconsistent: CC BY 3.0 AU on [data.gov.au](https://data.gov.au/data/dataset/nsw-bush-fire-prone-land), CC BY on [data.nsw](https://data.nsw.gov.au/data/dataset/bush-fire-prone-land), "License Not Specified" on other records.
  - Suggested attribution: "NSW Rural Fire Service 2025" (research-data catalogue snippet).
  - Contact: NSWRFS.GIS@rfs.nsw.gov.au (snippet). Download is shapefile and a web service.
- **Flood (floodplain management and EPI flood):**
  - [Floodplain Management Plans spatial dataset](https://data.nsw.gov.au/data/dataset/floodplain-management-plans-spatial-dataset) is CC BY on data.nsw. A data.gov.au copy shows "Licence Not Specified".
  - The EPI flood dataset's metadata warns that councils have owned flood mapping since 14 July 2021. Check with the council for current flood levels.
  - SES strategic flood layers (e.g. [Sept 2025](https://www.data.gov.au/data/en/dataset/nsw-fdp-nsw-strategic-flood-database-sept2025/resource/1a2fdb89-dcc5-4d2d-9151-7d28e2877007)) are a separate source. I did not check their licence.
- **Coastal:** The [Coastal Management SEPP 2018 datasets](https://www.planningportal.nsw.gov.au/opendata/dataset/state-environmental-planning-policy-coastal-management-2018) are marked repealed, with CC BY on the record. No Coastal Vulnerability Area dataset exists per the snippet.

## 6. Elevation (ELVIS / Spatial Services)

- The [NSW Foundation Spatial Data Framework elevation page](https://www.nsw.gov.au/environment-land-and-water/spatial-data-and-mapping/foundation-spatial-data-framework/elevation-and-depth) (fetched) lists point cloud and DEM products, and says they are "available to freely download" from ELVIS (elevation.fsdf.org.au). The page states no licence.
- Licence: the Elevation and Depth theme on data.nsw is "License Not Specified". A 2022–23 NSW state-forest LiDAR and 1m DEM dataset is CC BY ([data.nsw](https://data.nsw.gov.au/data/en/dataset/92323017-3834-4055-85dc-e542cb074600)).
- The ELVIS portal did not load in my fetch, so I could not read its terms or confirm NSW coverage or bulk access. The Geoscience Australia host did not resolve.
- The WA ELVIS listing says data is free with "no limit" on requests. That is Western Australian and does not apply to NSW.

## 7. Land titles and ownership

- Not open. NSW Land Registry Services (LRS) runs the register under a 35-year concession from 1 July 2017. Title searches are paid, and the register is public under s96A ([LRS](https://nswlrs.com.au/About-Us), snippet).
- I could not confirm any official owner-name search. Third-party services sell owner-name search with an access form ([Landchecker](https://help.landchecker.com.au/en/articles/12979713-how-to-search-by-owner-s-name-for-properties-in-new-south-wales), snippet).
- The NSW LRS privacy obligations apply ([privacy statement](https://online.nswlrs.com.au/wps/wcm/connect/SixPortal/site-information/privacy)).

## Gaps and next checks

1. Record counts: not found for any dataset. Get them from the live services (`?returnCountOnly=true`) or the metadata.
2. Cadastre REST: confirm terms for the `maps.six` endpoint and whether a bulk product exists (Customer Hub).
3. ELVIS terms and NSW coverage: not readable. Try the portal directly.
4. G-NAF v2 EULA text: not readable.
5. RFS terms: not readable (403).
6. Overture NSW coverage: not checked.
7. Planning Portal REST: confirm the production host and whether scraping is covered by the portal terms.

Sources:
- [NSW copyright (nsw.gov.au)](https://www.nsw.gov.au/nsw-government/about-website/copyright)
- [SIX Maps terms](https://maps.six.nsw.gov.au/js/sixmaps/app/coreTerms.html)
- [NSW Cadastre web service (data.nsw)](https://data.nsw.gov.au/data/dataset/b8659c69-7666-4b5d-97a9-3c5036f50315)
- [NSW Address Point (data.nsw)](https://data.nsw.gov.au/data/dataset/7ac7723b-2f40-4154-9f8b-6ebc15cb4a0b)
- [Overture attribution](https://docs.overturemaps.org/attribution/)
- [Planning Portal terms](https://www.planningportal.nsw.gov.au/support/terms-and-conditions)
- [Planning Portal Land Zoning](https://www.planningportal.nsw.gov.au/opendata/dataset/33392e59-cbf5-4a2d-8419-02efd1319e97)
- [Geoscape G-NAF Core EULA v2.0](https://geoscape.com.au/wp-content/uploads/2024/11/GNAF-Core-EULA-v2.pdf)
- [NSW Foundation Spatial Data Framework: elevation](https://www.nsw.gov.au/environment-land-and-water/spatial-data-and-mapping/foundation-spatial-data-framework/elevation-and-depth)
- [NSW Floodplain Management Plans (data.nsw)](https://data.nsw.gov.au/data/dataset/floodplain-management-plans-spatial-dataset)
- [NSW Bush Fire Prone Land (data.gov.au)](https://data.gov.au/data/dataset/nsw-bush-fire-prone-land)
- [NSW LRS](https://nswlrs.com.au/About-Us)
