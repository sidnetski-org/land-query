# Who needs land-query's data, and what to make excellent (deep dive, 2026-12-03)

Asked by the owner (Seal Chat 2026-12-03 11:17–11:20 NZ): find what data is useful to all kinds of users, the unlocks a joined parcel service enables, and datasets we are not using, then optimise around the most useful. Desk research by four light-model readers (raw summaries with sources in `raw/q1.md` to `raw/q4.md`); judged here on Opus. Limits: forum posts could not be read (Reddit blocked), so how often buyers ask each question is inferred from official guides and news, not counted; several licence pages could not be fetched (marked *unconfirmed*).

## 1. Who needs it, ranked

| # | Users | What they need most | Who serves them today | Gap land-query can fill |
| --- | --- | --- | --- | --- |
| 1 | **Home and land buyers** | Insurance and hazards first (flood, slip, coast), then consents, title, rates (raw/q2) | LIM from council (~NZ$440, varies by council); resellers charge up to NZ$1,299 for the same (Waitaki DC, Oct 2026); free maps scattered across 67 councils | One free, plain hazard and planning summary per parcel, the same everywhere in NZ, with clear limits ("not a LIM") |
| 2 | **Insurers and lenders** | Parcel-level flood, coastal, landslide exposure; overseas the best-evidenced paying segment (Cotality, PriceHubble; raw/q3) | Private models; ~10,000 NZ homes may become hard to insure from 2035 (govt report) | Open, documented hazard layers they can check and build on; sea-level rise per parcel |
| 3 | **Developers, architects, councils** | Zoning, overlays, what can be built (Archistar, LandInsight model) | No national NZ zoning dataset: each council publishes its own (raw/q1); LINZ's 2024 review: customers want one authoritative source | **A national zoning layer**, joined across councils, in one schema |
| 4 | **Researchers, journalists, NGOs** | Area statistics joined to places | Stats NZ, figure.nz, separate downloads | The area ladder with figures rolled up from parcels |
| 5 | **AI agents and apps** | A queryable API about any NZ place | Nobody in NZ found (raw/q1); overseas only Cotality claims an MCP server | Land-query's free query service, agent-ready from day one |
| — | Agents and valuers | Valuations, sales | CoreLogic/Cotality (NZ$2.3–4.6k a year), Relab, QV | **Not ours:** valuation rolls are restricted (DVR to government only) |

## 2. Unlocks (things that only exist once every parcel carries joined, fresh data)

1. **Search the whole country by conditions**: "flat, north-facing, outside flood zones, 10 min walk to a primary school, residential zone". No NZ tool does this; it needs national zoning + hazards + walking distances on every parcel.
2. **National zoning in one schema**: on its own the biggest gap found; unlocks feasibility screening for developers and comparison across councils.
3. **Change alerts**: a parcel's zoning, hazard overlay or nearby consent changed (plans change often; LIMs must now carry more hazard detail since 1 July 2025, unconfirmed from a snippet).
4. **Bulk screening**: one query over every parcel for an insurer's book, a council's plan change, a researcher's study.
5. **Agent-native answers**: an AI assistant answering a buyer's questions with sourced, parcel-level facts, not guesses.

## 3. Proposed top 10 layers to make excellent (in order)

| # | Layer | Status in land-query | Licence |
| --- | --- | --- | --- |
| 1 | Hazards, complete and national (flood, coastal + sea-level rise, liquefaction, landslide, faults, tsunami) | Partly in (council builds) | Mixed per council: check each |
| 2 | National zoning, one schema | Not in | Per council: check each (catalogue.data.govt.nz) |
| 3 | Area ladder (meshblock → NZ) + NZDep deprivation | Not in | Stats NZ boundaries; NZDep CC BY 4.0 (from manual summary) |
| 4 | Walking distance to schools, with zone and equity index | Not in | OSM ODbL (see below); EQI *unconfirmed* |
| 5 | Walking distance to everyday needs (bus stop, supermarket, GP, park, coast) | Not in | OSM ODbL |
| 6 | Land cover (LCDB v6) | Not in | CC BY 4.0, commercial use allowed |
| 7 | Crime by meshblock (Police victimisations) | Not in | CC BY 4.0 (confirmed); no re-identification |
| 8 | Jobs and industry by area (business demography) | Not in | Stats NZ: *unconfirmed* (usually CC BY 4.0; check) |
| 9 | Conservation land and tracks nearby (DOC) | Not in | CC BY 4.0 for main sets |
| 10 | Māori land and Treaty right-of-first-refusal flags | Not in | Māori Land Court spatial: CC (version *unconfirmed*); RFR: no dataset licence found |

Later or not at all: broadband (no licence found: treat as restricted), Transpower lines (mixed; some commercially sensitive), NZTA traffic counts (terms unclear, state highways only), mining permits (no licence found), regional GDP (Stats NZ/MBIE, *unconfirmed*). Not ours: valuations, insurability quotes, building condition.

## 4. Decision needed: OpenStreetMap's share-alike

A table of walking distances computed from OSM is most likely a *derivative database* under ODbL 1.0, so if published it must stay ODbL (share-alike) with a machine-readable copy offered; a map or a few numbers in a report is a *produced work* (any licence, with a notice). Proposal: publish OSM-derived layers as a separate ODbL file next to the CC BY data, never mixed into one database. Fits an open project; to confirm with the owner.

## 5. Next steps (after this week's review and the free query service)

1. Confirm the *unconfirmed* licences on their own pages (web-read), starting with Stats NZ, EQI, Māori land, RFR.
2. Build the area ladder + NZDep (smallest, unlocks the roll-ups).
3. Scope national zoning: count councils with open zoning layers, their licences, and a common schema (largest gap, largest job).
4. Walking distances (ODbL file) for schools first.
Evidence quality: vendor and customer facts are from public pages fetched 2026-12-03 by a light model; treat prices and customer claims as indicative.
