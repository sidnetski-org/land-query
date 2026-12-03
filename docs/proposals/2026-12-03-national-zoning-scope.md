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

### Step 4 findings (3 Dec, data.govt.nz catalogue API, `package_search` "zone AND (district plan)", 357 results read)

- Added: Rangitīkei (`EPLAN_zones_2024` layer 48, CC BY 4.0, Planning Standards names, 41 shapes). Taupō's record
  asks for the statement "This work is a derivative of the Taupō District Plan."; now in its licence text.
- Environment Canterbury's combined layer (`Canterbury_Operational_District_Plan_Zones_(View)`, CC BY 4.0, refreshed
  Nov 2026, field `Source` per council) covers nine councils we lack: Hurunui 414 shapes, Ashburton 256, Timaru 227,
  Mackenzie 192, Selwyn 190, Waitaki 97 (its Canterbury part), Waimakariri 83, Kaikōura 63, Waimate 15. Not added
  yet: it carries older plans for some (Selwyn's old names, "Inner Plains", "Business 1", though its new plan with
  Standards names is partly operative; Waimakariri's and Timaru's bare codes, "Res4a", "R 1"). Next: per council,
  which plan is operative now; add those whose layer matches, with a code table where only codes are given (Timaru:
  R rural, RES residential, REC recreation, IND industrial, COM commercial; Waimakariri: Res, Bus, RU). Waitaki needs
  `Zone_Type='ZONE'` (policy areas are mixed in); Mackenzie names sit in `Zone_Type` (`Zone_Description` empty).
- Waikato District (`District_Plan_Zones_Operative`, CC BY 4.0): the old plan's names ("Living", "Country Living");
  the same currency check as Canterbury before use.
- Stale records: Whakatāne's service (2017 plan) is gone; Palmerston North's layer 12 is now "Miscellaneous".
- Then added from it (plans in force checked 3 Dec through council pages and search; several council sites refuse
  automated reads, 403): Hurunui (operative 2018 plan; 15,208 of 15,236 parcels zoned), Ashburton (2014; 23,400 of
  23,405), Waitaki (2010; 26,470 of 26,513, the whole district). Left out: Waimate (town zones only, 3,237 of 8,552),
  Selwyn, Waimakariri and Waikato (the layers carry the old plan; newer plans are in force, partly under appeal),
  Timaru, Mackenzie, Kaikōura (which plan is in force is unclear; Timaru's decisions are dated Mar 2026).
- ArcGIS Online search, 3 Dec (council_survey.search, "<council> zone"): no current open layer for the ones left out.
  Selwyn, Timaru: no district zoning layer listed. Waimakariri: its proposed plan's zone layers (Apr 2024, before the
  2025 decisions) and a search layer, not the decisions version. Waikato: only the old-plan layer. Mackenzie: two
  layers with no licence stated. Revisit at the next council survey (or when a council lists one on data.govt.nz).
- Seen: `zone_class("Village Business")` gives residential ("village" matched first).
