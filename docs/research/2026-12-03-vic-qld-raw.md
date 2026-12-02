# Australian state cadastre open data: Victoria and Queensland

Items marked **[verified]** come from a page I opened. Items marked **[snippet]** come from search results only. Several sources contradict each other, and I flag each conflict. Two Victorian licensing pages returned 403 and were not read.

## 1. Victoria

**Vicmap Property (parcels/lots)**
- **Licence:** Creative Commons Attribution 4.0 International, per the Victorian catalogue **[verified]** (https://discover.data.vic.gov.au/en_AU/dataset/vicmap-property-property-polygon). Attribution wording is not stated on the page. The data.gov.au mirrors list CC BY 3.0 Australia instead (https://data.gov.au/data/dataset/vicmap-property-property-polygon) **[snippet]**.
- **Download route:** Resources link to DataShare (https://datashare.maps.vic.gov.au/search?md=295f83bc-e029-5379-afab-b32d1d42d196) in DWG, DXF, GDB, SHP, MIF, TAB and Extended TAB formats, plus WMS/WFS (https://opendata.maps.vic.gov.au/geoserver/wfs?request=GetCapabilities&service=WFS) **[verified]**. I did not confirm that a single whole-state file is offered.
- **Update frequency:** "Continual" **[verified]**.
- **Vicmap API:** A "DELWP Vicmap API Service and Data Access Licence V3.02 2015-16" PDF exists (https://www.land.vic.gov.au/__data/assets/pdf_file/0027/494703/XXX-DELWP-Vicmap-API-Service-and-Data-Access-Licence-V3.02-2015-16.pdf) **[snippet]**. It is old and I did not read it.

**Terms against bulk, automated download or republishing**
- **DataShare terms** (https://datashare.maps.vic.gov.au/terms-of-use) **[verified]**:
  - DEECA owns copyright in products downloaded from DataShare.
  - It prohibits "reproduction of any image or data derived from the Datashare website in any way without the consent" of the owner. The extracted text is truncated at that point, so the full clause is not confirmed.
  - Fees may vary and are in AUD including GST.
  - These terms prevail over the linked DEECA pages where they conflict.
  - The page contains no bulk-download, scraping, robot/automated-access, or redistribution-specific clauses.
- **DEECA spatial data licensing page** (https://www.delwp.vic.gov.au/maps/spatial-data/victorian-spatial-data/licensing): returned 403, so I could not verify it.
- **Snippets** (not verified) from a Land Victoria page say data may be used non-commercially and cannot be commercialised or on-sold (https://www.land.vic.gov.au/maps-and-spatial/spatial-data/how-to-access-spatial-data). An older DELWP licence agreement has a "Permitted Number of Computers" limit (https://www.land.vic.gov.au/__data/assets/word_doc/0030/539193/DELWP-Data-Access-License-Agreement.doc).
- **Automated access:** The MyVictoria terms bar robots and scrapers, but that site is a separate map viewer, not the Datamart (https://myvictoria.vic.gov.au/terms-of-use) **[snippet]**.
- **Conclusion:** I found no explicit anti-bulk or anti-automation clause in the DataShare terms. The licensing pages that would settle this were not readable.

**Vicmap Address**
- **Licence:** CC BY 4.0 on Data.Vic; CC BY 3.0 AU on data.gov.au (https://data.gov.au/data/dataset/vicmap-address1) **[snippet]**.
- **Access:** DataShare for downloads, plus Vicmap as a Service on ArcGIS Online (https://www.land.vic.gov.au/maps-and-spatial/spatial-data/vicmap-catalogue/vicmap-address) **[snippet]**.
- **Update frequency:** "weekly" per Land Victoria; "Continual" per Data.Vic **[snippet]**.

**Vicmap Planning (zones and overlays)**
- **Licence:** CC BY 4.0 on Data.Vic; CC BY 3.0 AU on data.gov.au (https://discover.data.vic.gov.au/dataset/f35949b1-086a-45f9-b491-872482517beb, https://data.gov.au/data/dataset/vicmap-planning) **[snippet]**.
- **Formats:** DWG, DXF, GDB, SHP, MIF, TAB, Extended TAB, plus WMS/WFS **[snippet]**.
- **Flood and bushfire:** Planning Scheme Overlay Polygon is the general overlay layer. I did not find separate flood or Bushfire Management Overlay datasets. The product specification or code list would confirm whether those overlays are included **[snippet]**.
- **Update frequency:** weekly **[snippet]** (https://www.land.vic.gov.au/maps-and-spatial/spatial-data/vicmap-catalogue/vicmap-planning).

**Building footprints**
- **Vicmap Buildings:** Available by request, not as an open download. Contact Coordinated.Imagery@delwp.vic.gov.au. Specification states CC BY 4.0 (https://www.land.vic.gov.au/maps-and-spatial/spatial-data/vicmap-catalogue/vicmap-buildings) **[snippet]**.
- **Vicmap Features – Building Polygon:** An open download under CC BY 3.0 AU, covering larger buildings (https://data.gov.au/data/dataset/vicmap-features-building-polygon) **[snippet]**.
- **City of Melbourne footprints:** A municipal dataset under CC BY **[snippet]** (https://discover.data.vic.gov.au/dataset/c0b7fb0b-5a4a-41cc-aa20-01e1c1918eed).

## 2. Queensland

**DCDB, now named QSCF**
- **Licence:** The business portal states "All spatial cadastral data is provided as open data … under a Creative Commons CC-BY licence", linking to CC BY 4.0 **[verified]** (https://business.qld.gov.au/running-business/support-services/mapping-data-imagery/data/digital-cadastral/access).
- **Conflict:** The data.qld.gov.au record lists the licence as "Not Specified" **[snippet]** (https://www.data.qld.gov.au/dataset/cadastral-data-queensland-series). That page returned no readable content when I fetched it.
- **Whole-state bulk download:** "Queensland Spatial Cadastral Fabric (QSCF) – whole-of-state Queensland", a zip containing a file geodatabase, in GDA2020 or GDA94 **[verified]**. The catalogue search pages are at https://qldspatial.information.qld.gov.au/catalogue/custom/search.page?q=Queensland+Spatial+Cadastral+Fabric+%28QSCF%29+-+whole-of-state+Queensland. Update frequency is not stated on the page **[verified]**. Snippets conflict on whether it is weekly or nightly.
- **Other options:** "Property boundaries Queensland" (a lite version) and "by area of interest" extracts by LGA, locality or freehand area **[verified]**.
- **Transition:** The QSCF is meant to replace the DCDB. Historical DCDB data is supplied on request to opendata@resources.qld.gov.au **[snippet]**.
- **Terms against bulk, automated or republished use:** None found beyond the CC BY licence **[verified]**. WMS services are offered without stated usage terms.

**Queensland addresses and G-NAF**
- **State dataset:** Property address Queensland, on QSpatial, with area-of-interest GDB/KML/SHP/TAB downloads. A research catalogue lists the area-of-interest file as CC BY 4.0 **[snippet]** (https://researchdata.edu.au/property-address-queensland-area-interest/1328171).
- **G-NAF:** Geoscape's EULA is based on CC BY 4.0, with an added restriction on sending mail. Some listings show "Not Specified", so the EULA governs **[snippet]** (https://data.gov.au/data/dataset/geocoded-national-address-file-g-naf). The February 2024 release notes record the retirement of NT and Queensland addresses **[snippet]**. I did not confirm the current Queensland coverage.

**Planning zones**
- No statewide Queensland zoning download was confirmed. A data.qld.gov.au request asks for statewide planning zones and does not show a reply (https://www.data.qld.gov.au/datarequest/4b5122d1-840c-4d20-9926-392065902a26) **[snippet]**.
- Council datasets exist, for example MBRC Planning Scheme Zones (https://data.gov.au/data/dataset/mbrc-planning-scheme-zones) and Townsville's zoning dataset under CC BY 4.0 **[snippet]**.

**Flood (Queensland Floodplain Assessment Overlay, QFAO)**
- Published on data.qld.gov.au (https://www.data.qld.gov.au/dataset/queensland-floodplain-assessment-overlay) with formats SHP, TAB, FGDB, KMZ and GPKG **[snippet]**.
- Licence: "Not Specified" on data.gov.au (https://data.gov.au/data/dataset/67dc96e5-4dd6-46b0-a1ce-75baa7789a6c). One resource is listed as CC BY 4.0 but says it has no active link **[snippet]**.
- The overlay is interim and is superseded by detailed flood modelling. It does not show that a given parcel is inundated **[snippet]** (https://www.qld.gov.au/emergency/dealing-disasters/disaster-types/flood/for-councils-and-flood-practitioners/flood-data-and-resources/queensland-floodplain-assessment-overlay).

**Bushfire prone areas**
- CSIRO mapping for QFES, published as regional packs: South East, Central, Darling Downs, Far North, South West and others (https://www.data.qld.gov.au/dataset/bushfire-prone-area-queensland-series) **[snippet]**.
- Several packs are marked "no active link to open data". Others are listed as CC BY 4.0 **[snippet]**.
- An inputs package and CSIRO methodology are at https://www.data.qld.gov.au/dataset/bushfire-hazard-area-bushfire-prone-area-inputs-queensland **[snippet]**.

**Building footprints**
- Not researched in detail. I did not find a statewide Queensland footprint dataset in the results.

## 3. LiDAR and DEM

**Queensland:** Queensland guidance points to ELVIS for free LiDAR older than three years. Free items are LAS files referenced to AHD and DEMs in TIFF format. Newer LiDAR must be purchased through the Purchase Imagery and LiDAR form (https://www.business.qld.gov.au/running-business/support-assistance/mapping-data-imagery/imagery/airborne-lidar-data) **[snippet]**. Queensland's Globe shows LiDAR extents but does not supply the data (https://qldglobe.information.qld.gov.au/help-info/data.html) **[snippet]**.

**ELVIS (Geoscience Australia):** Most content is CC BY. Users select an area and download the prepared data (https://www.ga.gov.au/scientific-topics/national-location-information/digital-elevation-data) **[snippet]**. Some older pages point to elevation.fsdf.org.au, which is out of date.

**Victoria:** I did not research Victorian LiDAR access.

## Open issues

- **Victorian bulk and automation terms:** The DEECA licensing page returned 403. A direct request to DEECA is the only way to confirm whether automated bulk download is permitted. The DataShare terms I could read do not prohibit it.
- **Licence conflicts:** CC BY 4.0 versus CC BY 3.0 AU, and "Not Specified", appear for the same datasets on different portals. Check the licence on each dataset's own page before reuse.
- **Queensland links:** Several QFAO and bushfire pack links are marked as having no active link. I did not test any download URL.

Sources:
- https://datashare.maps.vic.gov.au/terms-of-use
- https://discover.data.vic.gov.au/en_AU/dataset/vicmap-property-property-polygon
- https://data.gov.au/data/dataset/vicmap-property-property-polygon
- https://www.land.vic.gov.au/maps-and-spatial/spatial-data/vicmap-catalogue/vicmap-address
- https://discover.data.vic.gov.au/dataset/f35949b1-086a-45f9-b491-872482517beb
- https://www.land.vic.gov.au/maps-and-spatial/spatial-data/vicmap-catalogue/vicmap-planning
- https://www.land.vic.gov.au/maps-and-spatial/spatial-data/vicmap-catalogue/vicmap-buildings
- https://data.gov.au/data/dataset/vicmap-features-building-polygon
- https://www.land.vic.gov.au/__data/assets/word_doc/0030/539193/DELWP-Data-Access-License-Agreement.doc
- https://myvictoria.vic.gov.au/terms-of-use
- https://business.qld.gov.au/running-business/support-services/mapping-data-imagery/data/digital-cadastral/access
- https://qldspatial.information.qld.gov.au/catalogue/custom/search.page?q=Queensland+Spatial+Cadastral+Fabric+%28QSCF%29+-+whole-of-state+Queensland
- https://www.data.qld.gov.au/dataset/cadastral-data-queensland-series
- https://researchdata.edu.au/property-address-queensland-area-interest/1328171
- https://data.gov.au/data/dataset/geocoded-national-address-file-g-naf
- https://www.data.qld.gov.au/datarequest/4b5122d1-840c-4d20-9926-392065902a26
- https://data.gov.au/data/dataset/mbrc-planning-scheme-zones
- https://www.data.qld.gov.au/dataset/queensland-floodplain-assessment-overlay
- https://www.qld.gov.au/emergency/dealing-disasters/disaster-types/flood/for-councils-and-flood-practitioners/flood-data-and-resources/queensland-floodplain-assessment-overlay
- https://www.data.qld.gov.au/dataset/bushfire-prone-area-queensland-series
- https://www.data.qld.gov.au/dataset/bushfire-hazard-area-bushfire-prone-area-inputs-queensland
- https://www.business.qld.gov.au/running-business/support-assistance/mapping-data-imagery/imagery/airborne-lidar-data
- https://qldglobe.information.qld.gov.au/help-info/data.html
- https://www.ga.gov.au/scientific-topics/national-location-information/digital-elevation-data
