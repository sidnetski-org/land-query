
# Zoning for the remaining councils (T-133 step 4; 5 Dec 2026, read-outside summary + licence fields read directly)

Waimakariri licence (service iteminfo licenseInfo, read 5 Dec): "Licensed under Creative Commons Attribution 4.0 International by Waimakariri District Council." The layer description is a disclaimer (illustrative, verify before relying), not a licence. ECan's compiled layer (zoning.py ECAN) also holds Selwyn, Kaikoura, Mackenzie, Timaru, Waimate, Waimakariri (operative plans as compiled).

Only Waimakariri, Timaru and Waimate have a zone layer that I could read directly from the server metadata. Selwyn and Mackenzie have zone layers hosted on Environment Canterbury's server, Waikato's only open dataset is a 2019 overlay, and Kaikoura has no open zone layer I could find. All council websites returned 403 to my fetches, so every plan status and date below is either from the service metadata or is marked unverified.

**1. Selwyn District Council**
- **Endpoint:** `https://gis.ecan.govt.nz/arcgis/rest/services/Selwyn_DC/SDC_DistrictPlan/MapServer`. Hosted by Environment Canterbury, not Selwyn. I did not open the layer list, so I have not verified the zone layer's ID or fields.
- **Plan and status:** The item description says the maps "accompany the Selwyn District Council (SDC) Operative District Plan". No date given.
- **Zone field:** Not verified.
- **Licence:** None. The `licenseInfo` field is empty. The access information reads "Selwyn District Council".
- **Related:** ECan also runs a `Public/PlanningZones` service. Its legend lists district planning zones, but I did not check its licence or whether it is current.

**2. Waimakariri District Council**
- **Endpoint:** `https://gisservices.waimakariri.govt.nz/arcgis/rest/services/District_Plan_2025/District_Plan_Decisions_Zones_2025/MapServer`, layer 11 "Zones".
- **Plan and status:** "Waimakariri District Plan Zones as defined in the Zones chapter of the district plan". The service is named "Decisions_2025". The 12 July 2025 date for the partially operative plan comes from a search snippet and is unverified.
- **Zone field:** `NAME` (string, 20 characters), holding codes such as GRZ, MRZ and GIZ.
- **Licence:** The item page says: "Licensed under Creative Commons Attribution 4.0 International by Waimakariri District Council." The layer page says instead: "No formal licence is stated", and describes the data as "illustrative and indicative only", with use "entirely at your own risk". The two conflict, so check with the council before reuse.
- **Older layer:** `District_Plan_2021/District_Plan_Zones_2021` is the proposed-plan version.

**3. Waikato District Council**
- **Endpoint:** `https://services9.arcgis.com/hFOIM3RwvlDTA5Jf/arcgis/rest/services/District_Plan_Overlay/FeatureServer`, from the "District Plan Overlay" dataset on the Waikato Data Portal.
- **Plan and status:** Describes the "Operative Waikato District Plan" (Waikato and Franklin sections). Source data is dated 2019. It is an overlay dataset, not a current zone layer.
- **Zone field:** Not verified.
- **Licence:** "Other licensing (check with source agency)". The footer of the page says content is CC 4.0 "unless indicated otherwise", but the dataset's own licence takes precedence.
- **Not found:** A current zone layer. A 2025 harvest listing mentions district plan layers, but I could not open them or confirm them as zones.

**4. Timaru District Council**
- **Endpoint:** `https://maps.timaru.govt.nz/server/rest/services/Vector/Timaru_Decisions_Version_District_Plan/MapServer/57` (layer " Zones", leading space in the name).
- **Plan and status:** Decisions Version District Plan. Date not verified.
- **Zone field:** `ZONE_NAME`, with `ABBREVIATION`, `ZONE_GROUP` and `LOCALITY` also present.
- **Licence:** None. The copyright text is empty, and there is no licence field. The layer is queryable (`allowOthersToQuery: true`). A search snippet claimed a copyright of "TDC GIS Team & Planning Department", but the fetched metadata shows none, so I have not relied on it.

**5. Mackenzie District Council**
- **Endpoint:** `https://gis3.ecan.govt.nz/arcgis/rest/services/Mackenzie_DC/MDC_Planning_ODP/MapServer`, layer 28 "District Plan Zones". Hosted by ECan. Also reachable on `gis.ecan.govt.nz` and `gis1.ecan.govt.nz`.
- **Plan and status:** The service name refers to the Operative District Plan. A snippet says it became operative on 24 May 2004 and is under review through plan changes (unverified). The council says its review maps are in the EPlan, not yet in Canterbury Maps.
- **Zone field:** `ZONE_CODE` (display field), with `ZONE_TYPE`, `ZONE_DESCR` and `Legend`.
- **Licence:** None stated on the service.
- **Open-data item:** A `dp-zone-opendata` catalogue dataset is listed as CC BY 4.0 in a search snippet. The dataset page returned 404 and the publisher is not confirmed, so I cannot say it is Mackenzie's.

**6. Kaikoura District Council**
- **Zone layer:** Not found. The council has a "Kaikōura Digital Plan Maps" interactive viewer. I found no confirmed download or service endpoint.
- **Plan and status:** District plan documents are dated December 2024 (from the PDF folder name and a snippet).
- **Excluded:** The "TDC Planning Layer – Zones" catalogue entry is Tararua District Council's, not Kaikoura's. The Kaikoura Fault Avoidance Zones dataset is a 2019 hazard layer, not zoning.
- **Licence:** Unknown.
- **Next step:** Ask planning@kaikoura.govt.nz for a zone export.

**7. Waimate District Council**
- **Endpoint:** `https://gis4.waimatedc.govt.nz/arcgis/rest/services/RegulatoryData/District_Plan/MapServer`, layer 14 "Zone Boundary". I read it without logging in, although the page shows Login and Get Token links.
- **Plan and status:** A search snippet says the plan became operative on 28 February 2014 (unverified). No review status checked.
- **Zone field:** `ZONE2` (string, 10 characters), with `DISCRIPTIO` and `Place`.
- **Licence:** None stated. No copyright or licence text in the metadata.
- **Not verified:** The other service `gis4.waimatedc.govt.nz/.../District_Plan/MapServer` was not opened. The `plan-zones9` catalogue entry returned 404.

**Cross-cutting caveats**
- Only three endpoints (Waimakariri, Timaru, Waimate) have their zone layer's metadata confirmed by fetch. Selwyn and Mackenzie were confirmed at the service level only.
- None of the layers I could read states a clear licence for commercial use or republishing, apart from Waimakariri's conflicting CC BY 4.0 note and Waikato's "check with source agency". Treat all as needing confirmation before commercial reuse.
- Council plan-status pages were unreachable (403), so all status dates should be checked against the councils' own sites.

Sources:
- [Selwyn SDC_DistrictPlan item info](https://gis.ecan.govt.nz/arcgis/rest/services/Selwyn_DC/SDC_DistrictPlan/MapServer/info/iteminfo)
- [Waimakariri District_Plan_Decisions_Zones_2025 item info](https://gisservices.waimakariri.govt.nz/arcgis/rest/services/District_Plan_2025/District_Plan_Decisions_Zones_2025/MapServer/info/iteminfo)
- [Waimakariri Zones layer 11](https://gisservices.waimakariri.govt.nz/arcgis/rest/services/District_Plan_2025/District_Plan_Decisions_Zones_2025/MapServer/11?f=pjson)
- [Timaru Zones layer 57](https://maps.timaru.govt.nz/server/rest/services/Vector/Timaru_Decisions_Version_District_Plan/MapServer/57?f=pjson)
- [Waikato District Plan Overlay dataset](https://catalogue.data.govt.nz/dataset/district-plan-overlay)
- [Mackenzie MDC_Planning_ODP layer 28](https://gis3.ecan.govt.nz/arcgis/rest/services/Mackenzie_DC/MDC_Planning_ODP/MapServer/28?f=pjson)
- [Waimate RegulatoryData Zone Boundary layer 14](https://gis4.waimatedc.govt.nz/arcgis/rest/services/RegulatoryData/District_Plan/MapServer/14?f=pjson)
- [Waimate RegulatoryData legend](https://gis4.waimatedc.govt.nz/arcgis/rest/services/RegulatoryData/District_Plan/MapServer/legend)
- [Tararua TDC Planning Layer – Zones (not Kaikoura, for reference)](https://catalogue.data.govt.nz/dataset/tdc-planning-layer-zones)
- [Kaikōura District Plan Review page](https://kaikoura.govt.nz/council/plans-policies-reports/district-plan-review)
- [Mackenzie dp-zone-opendata resource (snippet only)](https://catalogue.data.govt.nz/dataset/dp-zone-opendata/resource/7a649c8c-22a7-4523-a385-3caa4d2ebc4c)
