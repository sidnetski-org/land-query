# Shovels.ai for New Zealand: feasibility research

**Bottom line:** New Zealand has no national consent dataset. The only sources I could confirm are a few councils that sell periodic lists, plus Stats NZ's aggregated statistics. None of the consent lists I found carries an explicit reuse licence, and nothing I found is published as CC BY consent-level data. The paid lists give a cheap baseline (Auckland and Christchurch together cost about NZ$2,060 a year), but covering the rest of the country means one-off requests to each council or scraping. Privacy is the biggest design constraint: council lists include applicant and owner names and addresses.

I could not fetch several key official pages (they returned 403/404/406), so some prices below come from search-result snippets. Those are flagged.

## 1. Shovels.ai (US model)

**What it sells** (from shovels.ai, fetched 4 Dec 2026):
- Shovels Online: a self-serve web app to search, filter and export permit, contractor and decision data.
- Shovels API: REST API.
- Enterprise: full datasets as parquet or table shares in Snowflake, Databricks or BigQuery.
- Also a CLI, a Google Sheets add-on, and Esri ArcGIS hosted feature layers.
- Four datasets: Permits, Decisions (zoning and land use), Contractors, and Properties ("parcels and addresses with full permit and ownership history").
- Self-reported scale: "217M+" permits, "4,150+" jurisdictions, "4.40M+" licensed contractors, "7M+" new permits monthly. An older aggregator gave different figures (1,800+ jurisdictions, 130M+ permits), so treat the company's own numbers as current.
- The site says data is "gathered directly from every jurisdiction… not licensed and not brokered."

**Prices** (Sacra, sacra.com/c/shovels, retrieved 4 Dec 2026; the site itself lists no prices):
- Free: 500 credits a month, one year of history.
- Basic: $599/month. Pro: $999/month. Enterprise and Enterprise Data Licenses: custom.
- Currency is not stated; presumably USD.

**Customers:** The homepage shows 16 "trusted by" logos, including AWS, Google, Oracle, Redfin, Houzz, Angi, D.R. Horton and JLL. These are self-reported. Sacra estimates the customer base is "still in the dozens," with enterprise data licences likely a meaningful share of revenue.

**Funding and revenue** (all Sacra estimates unless noted):
- Seed: $5M in June 2025, led by Base10 Partners (Commercial Observer, Sacra). An earlier round of about $1.5M was led by Coelius Capital (Sacra).
- Total raised: about $6.5M per Sacra and Commercial Observer; CB Insights shows $7.6M.
- ARR: about $500K at end-2024; $1M+ in May 2025; about $1.5M at end-2025; about $250K MRR (about $3M ARR) in Aug 2026. Sacra reports 200% year-on-year growth for 2025. These are third-party estimates, not company disclosures.

**Personal data handling** (Shovels privacy policy, effective 7 Jan 2025; shovels.ai/privacy):
- Covers only data about people who use the service: account name, email, username and password, plus cookie and usage data.
- It does not say whether owner or homeowner names from public permit records are processed.
- It makes no mention of New Zealand, GDPR, or any non-US jurisdiction.
- It states no retention period and no data-subject rights beyond marketing opt-out and deletion of Google add-on records.
- Its legal basis is user consent.
- The Properties dataset advertises "ownership history" and the Contractors dataset includes "contact details," yet the policy does not address either.

## 2. NZ supply: what councils publish or sell

Coverage is uneven. Where I could not find anything, that means I searched and found nothing. It does not mean nothing exists.

| Rank | Council | What is available | Frequency | Price | Fields (confirmed) | Licence |
|---|---|---|---|---|---|---|
| 1 | **Auckland** | Paid building and resource consent reports, emailed by area | Weekly or monthly | Weekly $1,865/yr; monthly $894/yr; single request $175. A resource-consent page shows $1,906 weekly and $914 monthly. An older fee PDF shows $1,781 and $854. | Date, brief description, status. Applicant, owner and address not confirmed. | None stated for the report. Open-data licence not verified; third-party data may carry on-supply limits. |
| 2 | **Christchurch** | Monthly "building consents issued" list (e-mailed PDF) | Monthly, within 5 working days | $16 per list; 12 lists = $192 | Applicant (builder or owner) name and address, project description, value of work | No reuse terms on the page. The geospatial "Building (OpenData)" layer is said to be CC BY 4.0, but it is area-abstracted, not consent-level. |
| 3 | **Dunedin** | Electronic-only building consent lists | Subscription (frequency per tier) | Annual $355; monthly $36; a weekly-generated report $60/month (the difference is unclear). Quarterly consent dashboard since 2009. | Not verified | Not verified |
| 4 | **Queenstown-Lakes** | No standing feed. Three-month summary of received consents; bulk data only by request | Ad hoc | Not found | 2023 OIA spreadsheet fields: resource consent number, site address, property/valuation number, decision date | Not stated |
| 5 | **Wellington City** | Individual issued consents on request; a 2016 OIA produced a spreadsheet | On demand | Per-copy fee (not verified) | Not verified | Terms of use disclaim completeness; no reuse licence seen |
| — | **Selwyn** | Fees schedule shows a $180 minimum for storing consents issued by other authorities. No list found. | — | — | — | — |
| — | **Hamilton, Tauranga, Hutt, Palmerston North, Nelson, Napier, Hastings, Whangārei, New Plymouth, Rotorua, Waimakariri, Kapiti** | Nothing confirmed. Hutt has a "Consents issued" page and Palmerston North has a fees page, but both returned 403 or were unreadable. | — | — | — | — |
| — | **Whanganui, Invercargill** | Not searched | — | — | — | — |

Notes:
- Hamilton's terms require attribution and say its data is not the authoritative source. I found no consent dataset.
- Tauranga figures appear only in press coverage citing council data.
- MBIE's statutory-timeframe reports (Dec 2025 and Mar 2026) include Napier and Hastings processing times. These are performance measures, not consent records.

**Stats NZ:** Stats NZ compiles building consents from all territorial authorities each month. It counts consents valued at $5,000 or more and covers only work that requires a building consent (not resource consents). Published tables are aggregated: monthly by region and by institutional sector and control, going back to 1965. I found no unit-record access. Its general copyright is CC BY 4.0 (census.govt.nz copyright page; the dataset-level licence and stats.govt.nz copyright page were not accessible). The Stats NZ API terms permit commercial use with attribution, but not re-identifying individuals.

**MBIE / building system:** The Building Consent System review was still "working out" delivery options as of its page update on 15 Jan 2026. Options consulted on included a national online consenting portal, and submitters said data standardisation would improve the evidence base. MBIE publishes quarterly performance monitoring, including a June 2026 quarter report and a September 2026 timeframes report. I found no national consent-data product or decision.

**ACAM:** I could not identify what this refers to in NZ building regulation. It did not appear in any result. Please give me the full name or a source if you meant something specific.

**LINZ:** LINZ Data Service content is generally CC BY 4.0. Property ownership layers that contain personal information require an extra LINZ Licence for Personal Data (version 2.2 and 2.3 both appear in sources). This matters if an NZ product tries to publish owner names. LINZ pricing was not found.

## 3. NZ demand: who pays today

- **Auckland Council:** Weekly list $1,865/yr, monthly $894/yr (see above). Number of subscribers: not found.
- **Relab:** Covers consents in Auckland, Waikato, Christchurch and Wellington, with consent data updated weekly. Plans from $28.95 per user per month, per an undated marketing document. Not confirmed whether consent data is included in the base plan. The help page does not mention owner names or addresses.
- **BCI Central / Hubexo:** BCI Central was rebranded as Hubexo in May 2025 and acquired Building Tender Services (BTSL) in September 2025, according to search summaries. LeadManager pricing is "contact sales." No consent-data product was confirmed.
- **Plans Online, BuildingLink, Construction Industry Council:** No pricing or product pages found.
- **Third-party scraper:** An Apify "NZ Building Consent Notice Monitor" lists from $3.00 per 1,000 rows. It scrapes council pages, so its terms and legality would need checking.
- **BRANZ Build Insights:** Includes consenting data. Subscription-style, price not found.
- **Customer numbers:** None confirmed for any NZ provider.

## 4. Privacy: publishing consent records

- **Case Note 324485 [2024] NZPrivCmr 3** (published 4 Oct 2024): A council published a resource-consent applicant's emails, which included sensitive personal details. The Commissioner found breaches of IPP 3 (transparency) and IPP 11 (disclosure). The council argued RMA s35(5)(g) required publication. The Commissioner held that the statutory override covered the application and its evidence, but not the emails, and that IPP 3 duties still apply where an override operates. Remedies: an apology, removal of the emails, redaction of contact details, and a settlement. The council agreed to update its privacy statement.
- **Case Note 256547 [2015] NZPrivCmr 4:** No breach, because the submitter had accepted terms that amounted to consent to publication.
- **OPC 2016 report, "Privacy and online property information"** (1 March 2016): Written after over 100 complaints and enquiries. It is meant to balance open access against privacy. I could not read the full report, so I cannot quote its field-by-field recommendations.
- **Privacy Act 2020:** I could not retrieve the text of IPP 11 or the s7 definition of "publicly available publication" from legislation.govt.nz. A secondary summary says the publicly-available exception applies only where disclosure "would not be unfair or unreasonable in the circumstances."

**Fields: my analysis, not OPC guidance.** I could not verify current OPC field-level guidance.
- Lower risk: consent number, council, date, consent type, work description, status, and estimated value. Keep location at suburb or meshblock level where possible.
- Higher risk: applicant and owner names, contact details, and street address linked to a name. Christchurch currently publishes name plus address in its paid list. Ownership data also triggers the LINZ personal-data licence.
- Avoid correspondence or free-text fields. The 2024 case turned on exactly that.
- Any Shovels-style "ownership history" product for NZ would need a documented basis under the Privacy Act and the LINZ licence. Under the Privacy Act, an overseas company doing business in NZ is generally covered (my understanding, not verified here).

## Ranking for a NZ dataset build

1. **Auckland**: most complete and recurring, with a known price. Licence and resale rights need legal review before any redistribution.
2. **Christchurch**: cheap and monthly, but personal names and addresses are in the list. Geospatial layer is CC BY 4.0 but not consent-level.
3. **Dunedin**: priced subscriptions exist; contents unverified.
4. **Queenstown-Lakes**: one-off OIA spreadsheet; ask for a standing feed.
5. **Wellington, Selwyn**: request-only or unclear.
6. **Everyone else**: nothing confirmed. Each needs a direct request.

**Estimated cost of the confirmed paid lists:** about NZ$2,400 a year for Auckland ($1,865), Christchurch ($192) and Dunedin ($355 annual tier). The rest of the 67 territorial authorities are unpriced and unverified.

## What I could not verify

- Auckland's subscription page (406), Dunedin's charges page (403), Hutt's consents page (403), and the Stats NZ release page (only its title was returned) could not be read directly. Their figures come from search snippets.
- Stats NZ's dataset-specific licence.
- The Privacy Commissioner's 2016 report text, its background paper (the PDF did not parse), and the IPP 11 and s7 wording.
- Shovels' own pricing page (not listed on the site) and current NZ coverage.
- Relab's base-plan contents and BCI/Hubexo pricing.
- LINZ Data Service pricing.
- Whanganui, Invercargill and Kapiti were not searched in depth.
- ACAM's meaning in this context.

## Sources

- Shovels homepage: https://shovels.ai (fetched 4 Dec 2026)
- Shovels privacy policy (effective 7 Jan 2025): https://shovels.ai/privacy (fetched 4 Dec 2026)
- Sacra Shovels profile: https://sacra.com/c/shovels/ (fetched 4 Dec 2026)
- Commercial Observer, Shovels $5M seed (June 2025): https://commercialobserver.com/2025/06/shovels-proptech-permits/
- Auckland Council subscription page: https://aucklandcouncil.govt.nz/en/buying-property/order-property-report/subscribe-building-or-resource-consents-reports.html (search snippet; fetch returned 406)
- Auckland Council resource-consent fees: https://www.aucklandcouncil.govt.nz/en/building-and-consents/resource-consents/resource-consent-fees-deposits.html (search snippet)
- Christchurch building consents issued: https://ccc.govt.nz/consents-and-licences/property-information-and-lims/building-consents-issued (fetched 4 Dec 2026)
- Christchurch Building (OpenData): https://catalogue.data.govt.nz/dataset/building-opendata (search snippet)
- Wellington building consent search and terms: https://wellington.govt.nz/property-rates-and-building/property/reports/building-consent-search and https://wellington.govt.nz/property-rates-and-building/property/reports/building-consent-search/terms-of-service (search snippets)
- Dunedin building services charges: https://www.dunedin.govt.nz/services/building-services/building-services-charges (search snippet; fetch returned 403)
- Dunedin building consent maps: https://www.dunedin.govt.nz/council/district-plan/monitoring-and-research/building-consent-maps (search snippet)
- Queenstown-Lakes resource consents: https://qldc.govt.nz/services/resource-consents/current-resource-consents (search snippet)
- Queenstown-Lakes 2023 OIA response: https://www.qldc.govt.nz/media/0lod3mnu/13-rural-area-resource-consents-information-sent-20-june-2023-_redacted.pdf (search snippet)
- Hamilton and Tauranga: search results only; no primary council page confirmed.
- Selwyn fees: https://www.selwyn.govt.nz/services/fees-and-charges/data/building,-planning-and-regulatory-services-charges/building (search snippet)
- Palmerston North fees: https://www.pncc.govt.nz/Council/Fees-and-charges/Building-Services-fees-and-charges (search snippet)
- Hutt consents issued: https://www.huttcity.govt.nz/property-and-building/property/consents-issued (403)
- Stats NZ building consents (March 2023 release): https://www.stats.govt.nz/information-releases/building-consents-issued-march-2023 (title only retrieved)
- Stats NZ copyright (census.govt.nz mirror): https://census.govt.nz/copyright/ (search snippet)
- Stats NZ API terms: https://portal.apis.stats.govt.nz/terms (search snippet)
- figure.nz Stats NZ mirror (aggregation notes): https://figure.nz/table/l3oVRY0uK2LkFv4f (search snippet)
- MBIE building consent system reform: https://www.building.govt.nz/getting-started/building-system-reforms/review-building-consent-system (search snippet; last updated 15 Jan 2026)
- MBIE performance monitoring: https://www.mbie.govt.nz/building-and-energy/building/building-system-insights-programme/building-consent-system-performance-monitoring (search snippet)
- Relab consents help: https://help.relab.co.nz/article/consents (fetched 4 Dec 2026)
- Hubexo project information: https://hubexo.com/products/project-information/ (search snippet)
- LINZ attribution and personal-data licence: https://www.linz.govt.nz/products-services/data/licensing-and-using-data/attributing-linz-data and https://data.linz.govt.nz/license/linz-licence-personal-data-22/ (search snippets)
- Privacy Commissioner Case Note 324485 [2024] NZPrivCmr 3: https://www.privacy.org.nz/resources-and-learning/case-notes-and-court-decisions/case-note-324485-2024-nzprivcmr-3-council-publishes-personal-information-online-in-connection-with-resource-consent-application/ (fetched 4 Dec 2026)
- Privacy Commissioner Case Note 256547 [2015] NZPrivCmr 4: https://privacy.org.nz/publications/case-notes-and-court-decisions/case-note-256547-2015-nz-privcmr-4-man-complains-he-received-spam-emails-after-council-published-his-submission-online (search snippet)
- Privacy Commissioner, Privacy and online property information report (1 March 2016): https://privacy.org.nz/publications/decision-notes/privacy-and-online-property-information-report (fetched 4 Dec 2026; summary page only)
- Privacy Act 2020: https://www.legislation.govt.nz/act/public/2020/31/en/2024-07-01/ (fetch returned 403; not read)
- Apify NZ Building Consent Notice Monitor: https://apify.com/k0nkupa/nz-building-consent-notice-monitor (search snippet)
exit=0
