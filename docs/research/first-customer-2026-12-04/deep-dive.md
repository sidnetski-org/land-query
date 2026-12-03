# NZ property-parcel dataset: paying demand by route (as at 4 Dec 2026)

**Bottom line**

- **Strongest paying evidence:** property-software subscriptions (Relab) and hazard data sold to lenders and insurers (Cotality, Climsystems). Both are incumbent markets, and no route publishes a price for the core product a newcomer would sell.
- **Most concrete NZ contract values:** council and government flood and hazard consultancy, $74k to $300k in 2025–26. These are one-off modelling jobs won by consultancies, not dataset licences.
- **Gap:** I found no public buyer of a joined parcel + zoning + hazard + walking-distance dataset. That is a gap in the evidence, not proof of demand.
- **Free substitutes:** LINZ parcels are CC BY 4.0 under the LINZ Data Service, and NZ FloodMap/NIWA data and the NHC portal are free. Any paid offer has to win on joins, coverage, freshness, or API reliability.

## 1. Primary-source checks

**Planning Act 2026**
- The MfE page says the Act "was passed into law on 30 September 2026" ([environment.govt.nz/planning-bill](https://environment.govt.nz/planning-bill/), fetched). Buddle Findlay's article says it "came into force on 30 September 2026" ([buddlefindlay.com](https://www.buddlefindlay.com/insights/resource-management-reform-an-overview-of-the-planning-act-and-natural-environment-act/), article dated 2 Oct 2026).
- I could not open legislation.govt.nz (HTTP 403). A search snippet gave assent as 30 Sept, and another snippet gave 29 Sept, so treat the exact assent day as unconfirmed.
- The MfE "Key milestones" page ([planning.govt.nz/planning-system-overview/key-milestones](https://planning.govt.nz/planning-system-overview/key-milestones/), no date stamp) gives these dated targets:
  - By Sept 2027: first national policy direction; national standards for regional spatial plans finalised.
  - From late 2027: initial national standards introduced.
  - By June 2028: national standards supporting standardised plan provisions finalised; draft regional spatial plans notified.
  - By March 2029: regional spatial plans decided.
  - By Dec 2029: proposed natural environment and land-use plans notified.
  - 2030: plans take effect; "integrated digital planning and consenting environment operational."
- **National standard zones:** the page has no dated zone item. "Standardised plan content" is an undated link. The nearest dated item is the June 2028 target for standards supporting standardised provisions. That is my inference, not a stated zone date.

**Budget 2026 and the e-Plan viewer**
- MfE's Budget page ([environment.govt.nz/news/budget-2026](https://environment.govt.nz/news/budget-2026/), last updated 28 May 2026) gives no dollar amounts and does not mention an e-Plan viewer. It says Phase 1 "will deliver the first stage of the digital and data foundations," covering shared digital tools, data standards, core national datasets, and the NZ Flood Map. Later phases depend on "a detailed business case and future Budget decisions."
- Secondary reports (NZPI, NZ Doctor, search snippets) cite a Phase 1 of about $41m that includes an e-Plan viewer. They give conflicting totals of $261m and $294m over four years. I could not confirm any of these figures from the Beehive release (which returned empty) or the MfE page.
- I found no LINZ or DIA Budget 2026 line for parcel or planning data.
- **Scope and timing:** no dated e-Plan viewer or national planning data platform appears in primary sources.

**NZ Flood Map**
- MfE update, 24 Mar 2026 ([environment.govt.nz/news/update-new-zealand-flood-map](https://environment.govt.nz/news/update-new-zealand-flood-map/)): not yet published; a contractor is integrating local, regional and national data. Early access is expected by end-2026 and the first map in early 2027. No licence terms were stated.
- Procurement notice, last updated 16 Dec 2025 ([environment.govt.nz/news/seeking-proposals-…](https://environment.govt.nz/news/seeking-proposals-for-next-stage-of-national-flood-map-development/)): integration methodology, closed 5 Feb 2026 on GETS, no value stated.
- Jacobs and JBA were selected, announced 4 May 2026 ([jacobs.com](https://www.jacobs.com/newsroom/news/supporting-development-new-zealand-flood-map)). No value found.

## 2. Ranking by strength of paying evidence

| Rank | Route | Strength | Why |
|---|---|---|---|
| 1 | (1) Proptech / software data supplier | Medium–strong | Vendors pay for data and tools with published price points, but mostly for end-user software; data-licence pricing is not public |
| 2 | (3) Insurers / banks / valuers | Medium–strong | Real paid use of hazard data by lenders and insurers, but incumbents dominate and no prices are public |
| 3 | (2) Councils / government | Medium (most concrete $) | Most documented contract values, but they buy consultancy, not licences |
| 4 | (4) Agents / conveyancers | Weak–medium | Per-report add-ons exist; conveyancer-specific buying is thin |
| 5 | (5) Researchers / media | Weak | Public or subsidised data is the norm |
| 6 | (6) AI agents / paid API | Weakest | No NZ evidence found |

This ranking is my judgement. Route 2 is ahead of Route 3 on documented money, but its contracts are not data licences.

## 3. Route detail

### (1) Proptech and software vendors as data supplier

- **Who pays:** Relab, Trade Me, OneRoof and similar businesses buy third-party data; Relab and Koordinates sell subscriptions to users.
- **Evidence:**
  - Relab's pricing page ([relab.co.nz/pricing](https://relab.co.nz/pricing), undated, fetched): Free $0; Pro $56.66/month incl. GST ($679.90 paid annually); Premium $479.10/month incl. GST ($5,748.90 annually); Teams custom. Pro includes planning reports, title ordering from LINZ and bulk exports of 400 per search. Premium includes 800 per search. I could not confirm which tiers include API access.
  - Relab's help centre ([help.relab.co.nz/article/planning-report](https://help.relab.co.nz/article/planning-report), search snippet, undated): 20 free planning reports a month on Pro or Agent; extra reports $17 + GST. API access is listed as Enterprise.
  - Conflicting Relab prices in search snippets: $37.42/month and $28.95/month. Check the live page.
  - Relab claimed about 800 paying B2B customers within six weeks of pushing its B2B product in Sept 2020 (2021 report, [nzbusiness.co.nz/?p=9369](https://nzbusiness.co.nz/?p=9369), snippet). A 2023 report says it had about a quarter of NZ agents ([scoop.co.nz/stories/BU2305/S00227](https://www.scoop.co.nz/stories/BU2305/S00227.htm)).
  - Trade Me and CoreLogic announced a partnership to enhance Property Insights ([corelogic.co.nz](https://corelogic.co.nz/news/corelogic-and-trade-me-partner-supercharge-property-insights-nz), undated). OneRoof teamed up with Valocity ([nzherald.co.nz](https://nzherald.co.nz/business/oneroof-teams-up-with-valocity/XEO255QDMCU7JRXYKEINRWY4WY), undated). Both show proptechs buying third-party data, but the dates are unverified.
  - Koordinates: a NZD 20/month individual plan (search snippet, [koordinates.com/pricing](https://koordinates.com/pricing/)); a third-party tracker shows different figures. Purchases fall under the Koordinates Commercial Geodata Licence.
  - NZ Post's address dataset is a benchmark for commercial re-use pricing: $36,400/year ($41,400 with exclusive data) (search snippet, [nzpost.co.nz](https://nzpost.co.nz/business/shipping-in-nz/quality-addressing/nz-address-dataset)). It is not a LINZ product.
- **What they choose on:** from the sources, price and coverage (agents want regional coverage and reports), plus data-licence clarity. Brand matters less than coverage.
- **Competitors:** CoreLogic/Cotality, Relab, OneRoof, Trade Me, Koordinates. Free LINZ parcels cap the price of anything that is just parcels.
- **Newcomer angle:** sell zoning coverage for councils the big players miss, plus a hazard join, as an API for vendors. Use only CC BY parcel data. Avoid bulk ownership data (see the LINZ note under Route 6).
- **Plot Potential:** no prices shown; customers are developers, agents, architects, builders and homeowners; councils not named; no API mentioned ([plotpotential.co.nz](https://www.plotpotential.co.nz), fetched).
- **SiteLenz:** no information found.
- **Planr:** the only NZ match is a private-equity portfolio tool ([capterra.co.nz/software/1102166/Planr](https://www.capterra.co.nz/software/1102166/Planr)). If you meant a council-planning product, tell me the vendor name.

### (2) Councils, regional councils and central government

- **Who pays:** councils and MfE, for flood, hazard and spatial work, usually via GETS.
- **Evidence (Auckland Council awarded-contracts reports, [aucklandcouncil.govt.nz](https://www.aucklandcouncil.govt.nz/about-auckland-council/how-we-buy-products-and-services/docsawardedcontracts/)):**
  - Opanuku catchment flood modelling, Wood & Partners, $99,990, from 1 Jul 2025 (July 2025 report).
  - Riverhead flood mitigation assessment, AECOM, $84,000, from 1 Jul 2025 (July 2025 report).
  - Lincoln flood mitigation and network modelling, WSP, $96,202.50, from 11 Aug 2025 (August 2025 report).
  - Overland flow path assessments, Wood & Partners, $300,000, from 15 Nov 2025 (November 2025 report).
  - Regionwide urban flood model, Ewaters, $124,130, from 1 Dec 2025 (December 2025 report).
  - SafeSeptic GIS, Morphum Environmental, $150,000, from 6 Jan 2026 (January 2026 report). Hazard relevance unclear.
  - Tamaki North fluvial hazard lines, Tonkin & Taylor, $74,000, from 1 Apr 2026 (April 2026 report). Closest hazard-mapping match.
- **Other public tenders (values not published in what I could see):**
  - NHC web mapping service PS00096: closed 23 May 2025, awarded 26 Sep 2025, no value or winner shown ([australiantenders.com.au/tenders/583847](https://www.australiantenders.com.au/tenders/583847/natural-hazards-commission-web-mapping-service)).
  - Northland Regional Council Stage 2 flood forecasting system: awarded 18 May 2026, no value.
  - LINZ topographic automatic feature extraction: closed 20 Mar 2026 ([australiantenders.com.au/tenders/606717](https://www.australiantenders.com.au/tenders/606717/topographic-data-automatic-feature-extraction-afe)).
  - LINZ hydrographic services: closed 14 Jul 2026 (survey services, not data licensing).
- **Parcel or zoning data purchases by councils:** none found on GETS. I could not query GETS directly, so this rests on aggregators and council report PDFs.
- **Council open data:** Whakatāne publishes its ePlan data as a feature service ([catalogue.data.govt.nz](https://catalogue.data.govt.nz/harvest/whakatane-district-council-harvest?page=2), snippet). That competes with any zoning product.
- **Headwind:** MfE asks councils to pause new IT spend solely for the new planning system until system details are settled (secondary summary; I could not verify the wording on the MfE page).
- **What they choose on:** price, track record and GETS compliance. Consultancies win these contracts.
- **Newcomer angle:** subcontract to Wood, WSP, Tonkin & Taylor, AECOM or Jacobs on flood and zoning data integration. Target the 2028 standards work and the NZ Flood Map integration. Be ready for council data-standards requirements.

### (3) Insurers, banks and valuers buying hazard data

- **Who pays and who supplies now:**
  - **Cotality NZ FloodMap** ([cotality.com/nz/products/floodmap](https://www.cotality.com/nz/products/floodmap), undated, fetched): flood extents by type and return period, plus a 0–5 score for every address. Delivered by API or web platform. It can overlay the customer's own data. Target customers are planning, insurers, lenders, banks and exposure managers. Pricing is not shown: "View plans" leads to an empty table, with "Request a demo," "Buy now" and phone 0800 355 355.
  - **Cotality's released scores** (RNZ via [1News, 18 Nov 2026](https://www.1news.co.nz/2026/11/18/every-residential-property-in-nz-given-a-score-for-flood-risk/)): every NZ residential property scored 0–5 from "detailed third-party data already used by some banks and insurers." Cotality says insurers and lenders are already acting on the data. The article says nothing on access or price.
  - **Westpac lending** ([insurancebusinessmag, 13 Nov 2026](https://www.insurancebusinessmag.com/nz/news/breaking-news/westpac-to-factor-hazard-risk-into-home-lending-as-insurance-link-tightens-597264.aspx)): Climsystems Powered by SLR supplies Natural Hazard Risk Insights reports, "based on the same data the bank uses." No price given.
  - **Westpac insurance quotes** ([mpamag.com](https://www.mpamag.com/nz/news/general/westpac-adds-hazard-risk-data-to-home-insurance-quotes/581320), undated): flood, earthquake, sea surge and landslide exposure from Tower's risk model.
  - **NHC:** the Natural Hazards Portal shows claims data geospatially and launched July 2023 ([naturalhazards.govt.nz](https://www.naturalhazards.govt.nz/news/toka-tu-ake-eqc-launches-natural-hazards-portal/), snippet). NHC says reinsurers use its PRUE model. NHC is funding $3.6m of university research (8 Oct 2026). Hazard data from it arrives "from 2030 onward" ([insurancebusinessmag, 8 Oct 2026](https://www.insurancebusinessmag.com/nz/news/catastrophe/the-hazard-data-brokers-need-wont-arrive-until-2030-592656.aspx)).
- **Demand signals:** AA Insurance paused new policies in Westport. A Finity report (secondary; I could not open it) says high-flood-risk locations got about twice the declines.
- **Pricing:** none found for any hazard feed.
- **What they choose on:** regulated defensibility, validation, coverage and API integration. Brand and track record matter a lot here.
- **Competitors:** Cotality, Climsystems/SLR, Tower's internal model, NHC's PRUE, Earth Sciences NZ (formerly NIWA) flood viewer (free).
- **Newcomer angle:** a validation and benchmarking layer over the free national sources, or a parcel-level join for valuers. Don't sell a competing hazard score head-on. Note the Privacy Act and the regulatory need for defensible inputs.

### (4) Real estate agents and conveyancing lawyers

- **Who pays:** agents and buyers for property reports; buyers pay for LIMs and conveyancing.
- **Evidence:**
  - Relab's per-report price is $17 + GST beyond the free allowance ([help.relab.co.nz](https://help.relab.co.nz/article/planning-report), snippet).
  - Cato Bolam charges a $500 + GST feasibility base, credited if the client proceeds ([catobolam.co.nz](https://catobolam.co.nz/what-we-do/development-feasibility/), snippet). This is a consultancy price, not data.
  - LIM fees (council schedules, 2025/26–2026/27): Upper Hutt residential minimum $400, non-residential $595 ([upperhutt.govt.nz](https://www.upperhutt.govt.nz/council/fees-and-charges/LIM)); Ashburton residential $315 ([ashburtondc.govt.nz](https://www.ashburtondc.govt.nz/__data/assets/pdf_file/0019/115912/5.0-Land-Information-Moemorandum-LIM.pdf)).
  - Conveyancing: $1,400–$2,500 for a purchase (Tremains, [tremains.co.nz/conveyancing-fees](https://tremains.co.nz/conveyancing-fees), undated).
  - I found no conveyancer buying data feeds or property-report add-ons.
- **What they choose on:** price per report and speed; lawyers focus on LIM and title.
- **Newcomer angle:** a cheap per-report hazard and zoning add-on for agents. Conveyancers are a poor first target.

### (5) Researchers, consultancies and media

- **Who pays:** research funders and consultancies, mostly through grants or project budgets.
- **Evidence:**
  - Stats NZ: IDI access for research is permitted, with customised data often free for university staff. The IDI is getting a roughly $60m upgrade (June 2026, [itbrief.co.nz](https://itbrief.co.nz/story/stats-nz-s-most-valuable-source-of-official-data-to-get-58m-makeover), snippet). I found no commercial price list.
  - Koordinates' Public Data Catalog is free and included as standard.
  - NHC's $3.6m research programme (see Route 3) shows funded demand for hazard research, but as grants to universities, not data purchases.
- **Newcomer angle:** low-price academic licences. Expect little revenue.

### (6) AI agents and apps via a paid API

- **Evidence:** I found no NZ paid API for parcel or hazard data sold to AI developers. Koordinates bundles an AI map analyst with its subscription (snippet). That is a tool bundle, not a data sale.
- **Constraint:** LINZ's personal-data licence governs bulk property ownership. Per the LINZ page ([linz.govt.nz/data/licensing-and-using-data/linz-licence-for-personal-data](https://linz.govt.nz/data/licensing-and-using-data/linz-licence-for-personal-data), search snippet; I could not open the page), LINZ has paused new applications while it reviews the process, expected mid-2026. I could not confirm whether the review has finished.
- **Newcomer angle:** pay-per-call hazard or zoning lookup, but no demand evidence yet.

## 4. Could not verify

- legislation.govt.nz (403); exact assent day (29 vs 30 Sept).
- Any dated national zone or standard-template date beyond "by June 2028" (inferred).
- The e-Plan viewer, and whether it is funded. The Budget dollar figures ($41m, $261m, $294m) are unconfirmed; the Beehive release returned empty.
- LINZ Budget 2026 allocation; whether the personal-data licence pause has ended.
- GETS itself (not reachable; I used aggregators and council PDFs). I found no 2025–26 GETS tender for parcel licensing, zoning data or a national planning data platform.
- Cotality NZ FloodMap and hazard-report prices; Climsystems and Tower pricing.
- Relab's current price (three different figures).
- Whether Trade Me, OneRoof or homes.co.nz currently buy hazard data (partnerships are undated).
- SiteLenz pricing and purpose; Planr (only a PE tool found).
- NZ Flood Map contract value.
- Finity and Monash/ICNZ figures (secondary only).

## Instructions found in the content

Several search-tool results ended with a "REMINDER" telling me to include sources in my reply. That is a formatting request, and I have cited sources throughout. I did not act on any other instructions in the content.
exit=0
