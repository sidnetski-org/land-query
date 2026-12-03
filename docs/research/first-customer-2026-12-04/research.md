## Summary

I could not find a dominant NZ paid tool for site-finding screening, and I found no public customer counts for any vendor. Most NZ-specific products I checked cover only Auckland or are not NZ products at all. Only a few council zone datasets clearly state an open licence, and Wellington's explicitly says none. Part 3 turned up official discussion of a data gap, but nothing I could verify that asks for a national zoning search tool.

## (1) Who sells site/feasibility screening in NZ

| Product | Price (as found) | NZ coverage | Paying-user evidence | Weaknesses |
|---|---|---|---|---|
| **Cotality Property Guru** (CoreLogic) | Lite $189.75/mo, Base $230/mo, Premium $287.50/mo, Pro $379.50/mo, each with a 12-month minimum (Pro $4,554 incl. GST). Tier figures conflict across pages. [cotality.com/nz/products/property-guru](https://www.cotality.com/nz/products/property-guru) | National. Zoning overlays are a listed feature. | None published | Generic property data, not a feasibility engine. Pricing is inconsistent across pages. |
| **Relab** | Pro $56.66/user/mo ($679.90/yr); Premium $479.10/user/mo (contact sales); Teams custom. NZD incl. GST, per the page. [relab.co.nz/pricing](https://relab.co.nz/pricing) | Subdivision calculator, planning feasibility report and consents are "only available in certain regions"; regions not named | None published | Key feasibility features are region-limited and the regions are not listed. |
| **Plot Potential** | No prices on the page; free tier, paid tiers unpriced | Says "any NZ address" but only Auckland examples shown | No customer numbers or testimonials | Marketing claims ("weeks saved") are unmeasured. [plotpotential.co.nz](https://www.plotpotential.co.nz) |
| **SiteLenz** | Free snapshot; NZ$25 per report (described as a "Black Friday special"); custom team plans | Auckland only | None stated | Single city. [sitelenz.co.nz](https://sitelenz.co.nz/) |
| **Land Insight** (Land.tech) | Pro £150/mo ex VAT; Unlimited on request | No NZ coverage; UK only | None | Not an NZ product. [land.tech pricing](https://land.tech/landinsight-pricing-plans) |
| **Archistar** | Pricing page: Basic A$95, Professional A$345, National A$595/mo (AUD); councils by quote | Australia only ("currently Australia datasets only") | None NZ | Not NZ. A different Archistar pricing snapshot showed $495/$895/$2,495, so the figures vary by page version. [archistar.ai/pricing](https://archistar.ai/pricing) |
| **Planr** | Not retrieved (the page returned 403) | Free zone lookup; claims Auckland, Christchurch, Waimakariri, Wellington, Lower Hutt, Hamilton | None | Pricing unverified. [planr.co.nz](https://planr.co.nz/) |
| **Feasibility.co.nz** | Not retrieved (page truncated) | Unknown | Unknown | Unverified. |
| **Homes.co.nz pro** | Not found | — | — | Search returned only listing/advertising pages. |
| **Emap** (Cotality) | No price found | National; zoning shown per parcel | None | Price not public. [corelogic.co.nz emap](https://www.corelogic.co.nz/software-solutions/emap) |
| **Urbanise** | Not found | — | — | The only Urbanise result was a facilities product. |
| **Plan Heat, Mapsearch, Unlimited Potential** | Not found | — | — | I could not find these as NZ products. "Planeto" is a district-heating tool and is not a match. |

Others surfaced in search without pricing: Project Alpha, Feasly (AU/NZ), Feasibility.pro, Consenty, and the Land Information NZ-linked tools.

**Planning consultant desktop checks, typical prices:**
- One Auckland planning firm (Plan Co) lists typical jobs at $1,500–$20,000 (Houzz profile, from a search snippet, not fetched). [houzz.co.nz/pro/planco](https://www.houzz.co.nz/pro/planco/plan-co-nz-ltd)
- Another firm lists a feasibility report at a flat $695, but the snippet does not say what it covers.
- Some firms offer a free desktop assessment as a lead-in (e.g. [catobolam.co.nz](https://catobolam.co.nz/what-we-do/development-feasibility/)).

I did not find a reliable per-site desktop zoning check price. Quotes from two or three local planners would settle it.

## (2) Council zone datasets: licence status

| Council | Dataset / source | Licence stated | Status |
|---|---|---|---|
| **Wellington City** | [WCC District Plan Zones](https://catalogue.data.govt.nz/dataset/wcc-district-plan-zones3) | **"No License Provided"** (updated 3 May 2025). The site footer says CC 4.0 unless otherwise stated. | Do not assume open use; ask WCC. |
| **Hutt City** | [Hutt City Proposed District Plan](https://catalogue.data.govt.nz/dataset/hutt-city-proposed-district-plan) | "Other licensing (check with source agency)" (updated 26 Jan 2026) | Not open by default |
| **Tararua** (not Tauranga) | [TDC Planning Layer – Zones](https://catalogue.data.govt.nz/dataset/tdc-planning-layer-zones) | CC BY 4.0 | Verified; but Tararua is not a listed council |
| **Upper Hutt** | [Upper Hutt District Plan Zones](https://catalogue.data.govt.nz/dataset/upper-hutt-city-council-district-plan-zones) | CC BY 4.0 per search snippet only; the page did not load | Unverified |
| **Christchurch** | [Data sources page](https://ccc.govt.nz/the-council/plans-strategies-policies-and-bylaws/plans/christchurch-district-plan/additional-information/data-sources) | Says data sources are licensed under "Creative Commons 3.0 and 4.0 New Zealand". Zone dataset not confirmed; the page lists no zone download. | Partial |
| **Auckland** | [Unitary Plan Base Zone](https://catalogue.data.govt.nz/dataset/unitary-plan-base-zone-layer-file1) and [council licence page](https://aucklandcouncil.govt.nz/geospatial/how-to-use-council-open-data/Pages/user-licence-auckland-council-open-data.aspx) | Older Unitary Plan releases carry CC BY 3.0 (per FYI responses). Dataset page returned 404; the council licence page returned 406. | Unverified for the current layer; third-party on-supply limits flagged |
| **Palmerston North** | [PNCC District Plan Zones](https://catalogue.data.govt.nz/dataset/pncc-district-plan-zones5) | Not retrieved (404) | Unverified |
| **Napier** | [NPDC proposed district plan decisions zone](https://catalogue.data.govt.nz/dataset/npdc-strategy-proposed-district-plan-decisions-zone1) | Dataset exists in catalogue; licence not read | Unverified |
| **Waimakariri** | ArcGIS service for proposed-plan zones (per search) | Not read | Unverified |
| **Whangārei** | GIS server with operative-plan area-specific layer (per search) | None found | None found |
| **Hamilton** | "District Plan Zones" dataset (per search) | Zones dataset licence not found. Its LINZ-based parcel dataset is CC BY 4.0, which doesn't settle the zones. | Not found |
| **Tauranga** | [GIS ePlan](https://gis.tauranga.govt.nz/server/rest/services/ePlan/ePlan_Sections1to3/MapServer/35/iteminfo?f=pjson) | Restricted data; needs a Data Licence Agreement for non-staff | Not open |
| **Queenstown-Lakes** | ePlan and "Find your zone" tool | No downloadable zone licence found | None found |
| **Dunedin** | 2GP indexes (PDF) | None found | None found. The NZ Initiative's "supermarket zoning" GeoJSON covers Dunedin and Queenstown-Lakes, but its licence is not stated. |
| **Selwyn, Nelson** | — | None found | None found |

**Bottom line:** no council on the list clearly offers a verified CC BY zoning dataset usable commercially, apart from Tararua. Upper Hutt and Christchurch are the strongest leads, but both still need to be checked against the live dataset pages. Wellington's dataset is explicitly unlicensed.

## (3) Evidence of demand for a national zoning or site-search tool

- **Infrastructure Commission / RNZ, 12 June 2025:** Commissioner Simon Upton said data gaps, which are place-based, would slow fast-track approvals. The article covers land use, water, and groundwater, and does not mention zoning specifically. [rnz.co.nz](https://www.rnz.co.nz/news/national/563965/fast-track-or-slow-track-the-data-problem-that-could-hurt-development)
- **Infrastructure Commission "Using land for housing" inquiry (undated in my search):** Found no consistent, comparable national data on land-use regulation stringency. [tewaihanga / swa.govt.nz](https://thehub.swa.govt.nz/resources/inquires-using-land-for-housing/)
- **Property Council submission (2025, date not confirmed):** Developers must modify identical proposals for different district plans. [propertynz.co.nz](https://www.propertynz.co.nz/wp-content/uploads/2025/08/250815-PCNZ-Submission.pdf) (dated 15 Aug 2025 from URL)
- **LINZ District Valuation Roll:** Zoning is held there, but most of it is now restricted to central and local government (per a data.govt.nz request; date not confirmed).
- **Planning reform (MfE page):** The Planning Act is recorded as passed on 30 September 2026. [environment.govt.nz/planning-bill](https://environment.govt.nz/planning-bill/) This is a single source; I did not check royal assent or commencement. The reform aims to cut about 1,175 bespoke local zones to a national standard set, with a second tranche (standard zones and overlays) due mid-2027 per a DLA Piper summary. Budget 2026 funds a national data foundation and an e-Plan viewer. The $294m figure comes from a National Party release, so treat it as secondary.
- **Developer/architect requests:** I found no LinkedIn post, forum thread or article in which NZ developers or architects ask for a national zoning search tool. The search returned only vendor marketing. This part is unverified.

## What I could not verify
- Vendor customer counts, revenue, and council customer lists: none published.
- Current prices for Homes.co.nz, Emap, Urbanise, Planr, and Feasibility.co.nz.
- Licences for Auckland, Palmerston North, Upper Hutt, Napier, Waimakariri and Hamilton zone datasets (pages failed to load or were not read).
- Date and wording of the Property Council and LINZ items.
- Whether the Planning Act commencement or royal assent date matches the MfE page.
exit=0
