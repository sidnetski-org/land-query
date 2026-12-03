# National zoning in one schema: scope (T-133)

3 Dec 2026. A first scope for T-133, the largest gap the demand deep dive found (no national zoning dataset exists).

## Where we are

The national index carries district plan zones from 13 councils (`pipeline/zoning.py`; about 22% of parcels), found by
the ArcGIS Online survey of 18 Nov ([findings](../findings/2026-11-18-council-zoning-survey.md)). Each parcel keeps the
council's own zone name (`zone`), a broad class (`zone_class`: 8 classes from the name) and the plan (`zone_plan`).

## New leads (data.govt.nz catalogue, 3 Dec)

One search of the national catalogue ("zoning", first 500 of 2,024 results; its robots.txt asks general agents to keep
off the API, so no further pages were read) found zoning not yet used:

| Council | Dataset | Licence on the catalogue | Note |
| --- | --- | --- | --- |
| Tasman District | TDC Planning : TRMP : Land – Zones : Zones | CC BY 4.0 | Not in the 18 Nov survey; whole district (about 39,000 parcels) |
| Upper Hutt City | District Plan Zones | CC BY 4.0 | Known, "not reached yet" |
| Rotorua District | Zoning (listed under Co-Lab, owned by Rotorua Lakes Council) | CC BY 4.0 NZ on the council's own item | Operative 2016 plan, updated June 2024; added 3 Dec (about 33,000 parcels) |
| Matamata-Piako District (via Co-Lab) | Residential, Business, Kaitiaki, General Industrial zones (separate layers, May 2026) | none stated on the items (catalogue: "other") | Not usable under the licence basis (SOURCES.md) |
| Hamilton City (via Co-Lab) | District Plan Zones (operative, March 2022) | none stated on the item (catalogue: "other") | Not usable; and older than Plan Change 12. For the T-35 list |
| Porirua City | Zones PDP; Zone (Variation 1) | "other" | Already compiled from Porirua's own layers |
| Whakatāne District | Planning Zones | CC BY 4.0 | The 2016 layer already ruled out (predates the plan) |

The catalogue reads the same council ArcGIS services in most cases, so it adds few councils; the big gaps remain the
councils that publish zoning only in their own ePlan viewers: Auckland (licence clause, T-35), Hamilton, Tauranga,
Dunedin, Hutt City, Wellington City (2024 plan, no open licence), Nelson, Napier, Rotorua, Whangārei, Palmerston North
(terms to read).

## A common schema

The National Planning Standards (2019) set one zone framework that every council's plan must move to: about 30 zone
names in groups (residential, rural, commercial and mixed use, industrial, open space and recreation, special purpose,
plus Māori purpose and future urban). Proposal, to confirm against the Standards' own text before building:
1. keep `zone` (the council's words) and `zone_plan` as now;
2. add `zone_standard`: the Planning Standards zone name where the council's zone maps to one (most new plans use
   these names already, so it is often a direct match; older plans need a hand-checked table per council);
3. keep `zone_class` as the coarse group, derived from `zone_standard` where there is one.

The Standards' table 13 (Standard 8, National Planning Standards November 2019, updated 2022; Ministry for the
Environment; read 3 Dec) names 31 zones, and a plan may use only these, except a special purpose zone meeting three
tests (direction 3). In `zone_class` terms:
- residential: large lot residential, low density residential, general residential, medium density residential, high
  density residential, settlement;
- rural: general rural, rural production, rural lifestyle;
- business: neighbourhood centre, local centre, commercial, large format retail, mixed use, town centre, metropolitan
  centre, city centre;
- industrial: light industrial, general industrial, heavy industrial;
- open space: natural open space, open space, sport and active recreation;
- special purpose: airport, corrections, future urban, hospital, Māori purpose, port, stadium, tertiary education
  (and any further special purpose zone a council creates under direction 3).

A lead for step 4: the Standards' data requirement says publicly accessible datasets used in preparing a plan,
available under CC BY 4.0, "must be listed or uploaded to data.govt.nz". Councils that have moved to the Standards
should therefore list their zones there; the catalogue (read gently, robots.txt) is the place to look for each.

## Next steps, cheapest first

1. Done 3 Dec: Tasman and Rotorua added to `pipeline/zoning.py` (Upper Hutt was already in): about +72,000 parcels, from the January build.
2. Done 3 Dec: the other Co-Lab items are Matamata-Piako's and Hamilton's, with no licence stated (read from their ArcGIS item records).
3. Done 3 Dec: `zone_standard` (`pipeline/zoning.py`) by name only, not a hand table: the Standards name or code in any word order, optionally with a sub-zone; a plan's own zones stay empty (no equivalence guessed). On the 3 Dec index: 257,956 of 542,268 zoned parcels. `zone_class` kept as it was (airports and ports stay infrastructure in every plan, where the Standards group them as special purpose).
4. For the ePlan-only councils: check each viewer's terms for automated use and an open-data statement; contact is
   ruled out (project rule 2), so any that need permission go to the owner's T-35 list.
