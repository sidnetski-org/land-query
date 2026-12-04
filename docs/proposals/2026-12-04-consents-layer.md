# A national consents layer ("Shovels for NZ"), 4 December 2026

T-136 (first paying customer). Owner's direction 4 Dec 11:25–11:37: "Shovels for NZ". The zoning site-finder was a
no-go (see the [first-customer proposal](2026-12-04-first-paying-customer.md)). The
[consents research](../research/first-customer-2026-12-04/consents.md) found that New Zealand has no national
consent dataset. Auckland, Christchurch and Dunedin sell periodic lists for about NZ$2,400 a year together. None of
these lists carries a reuse licence, and they include names.

This note covers the design. Code exists for the schema, reading a list, parcel matching, the store, roll-ups and
alerts (`pipeline/consents.py`, tests in `pipeline/test_consents.py`), and it has run on made-up fixtures only.
No council data has been read yet.

## What it is

- **Platform:** one table of building and resource consents across councils. Each consent is matched to a parcel of
  the national index and placed in the area ladder (T-132). It is served through the query service and as a file.
- **Product:** a weekly "new consents in your area" export (CSV) for builders, trades and suppliers. A subscriber
  picks areas (SA2s or districts) and optional filters: consent type, work class, building use and minimum value.

Who it is for: businesses that sell to people building, judged on function and price (lead lists). It is not for
consumers deciding whether to buy a house. That fits the owner's rules: information, not advice, sold
business to business.

## Schema (`consents.SCHEMA`)

| Column | Kind | Meaning |
| --- | --- | --- |
| `consent_id` | derived | `council_code:consent_number`, unique in NZ |
| `council`, `council_code` | published / derived | territorial authority, named as in the national index |
| `consent_number` | published | the council's own number, trimmed and upper-cased |
| `consent_type` | derived | `building`, `resource_land_use`, `resource_subdivision`, `resource_other`, `other` |
| `work_class` | derived | `new_building`, `addition_alteration`, `demolition`, `relocation`, `pool`, `solid_fuel_heater`, `plumbing_drainage`, `retaining_wall`, `earthworks`, `signage`, `subdivision`, `other` |
| `building_use` | derived | `dwelling`, `multi_unit_dwelling`, `minor_dwelling`, `accessory`, `commercial`, `industrial`, `community`, `farm`, `unknown` |
| `status` | derived | `lodged`, `processing`, `granted`, `issued`, `refused`, `withdrawn`, `lapsed`, `ccc_issued`, `unknown` |
| `value_nzd` | published | estimated value of work as stated; empty if not given (never 0) |
| `lodged_date`, `decision_date`, `ccc_date` | published | ISO dates; councils' day-first dates are read as such |
| `parcel_id`, `parcel_ids` | derived | matched LINZ parcel (the first) and all matched parcels |
| `match_method`, `match_note` | derived | `coordinates`, `address`, `address_base_number`, `appellation` or `none`; and why |
| `source`, `source_licence`, `source_date` | source | the list the row was last read from |
| `first_seen` | source | the date of the first list that held the consent (alerts use this) |

Rules: "work description" is `work_class` plus `building_use`, from keyword rules over the council's description.
The description itself is read only to classify the work and is never stored. Unknown types and statuses are
counted (`problems` in the run log), not guessed; they read `other` or `unknown`.

## Privacy (no names, contact details or free text)

Basis: the Privacy Act 2020 (IPP 11) and Case Note 324485 [2024] NZPrivCmr 3 (a council breached privacy by
publishing correspondence from a consent file). Enforced in code:

1. A council's columns are read only through a mapping to schema fields. A mapping that names an applicant, owner,
   agent, contact, phone, email, postal, builder, designer, notes, conditions or officer column fails before
   anything is read (`FORBIDDEN_HEADER`). The fixture list includes applicant and phone columns to prove this.
2. The council's description is used for classification and then dropped.
3. The site address, legal description and coordinates are kept in a separate locations file, used only for
   matching. The consent row holds the parcel id, not the council's address string. An address or legal description
   that contains an email address or phone number is dropped.
4. Every output passes `assert_no_personal()`: schema columns only, no email address or phone pattern in any text,
   and coded columns limited to their lists. `row()` refuses any key outside the schema.

**Open question for the owner (one word):** should the alert name the parcel, or only the area? A consent's parcel
plus LINZ's address points to someone's home even without a name. The research treats "address linked to a name"
as the higher risk, and that is the case we avoid. Builders want the site, but the lower-risk default is
area-only. **The code defaults to area-only:** `parcel_level: true` in a subscription adds `parcel_id`.
Christchurch's own paid list gives name and address, and Auckland's fields are unconfirmed.

## Matching consents to parcels (`ParcelFinder`, `match`)

The search covers only the parcels of the council's own district in the national index. The same street address
and appellation exist in many districts, and a test proves the Otherton twin is not taken. Methods are tried in
order, and the first one that finds a parcel stands:

1. **Coordinates**, where the council gives them (NZTM, or WGS84 converted). The point must fall inside a parcel.
   Points outside NZTM's NZ extent are ignored.
2. **Address**, against LINZ NZ Addresses (CC BY 4.0), not the index's single `address` column, which keeps only the
   lowest-numbered address per parcel. Each address point is placed in its parcel once. Parsing handles units
   (`2/14A`, `Flat 2, 14`), ranges (`12-14` → 12), suffixes (St, Rd, Ave, ...), and leading St/Mt (Saint/Mount).
   If several parcels share a street address in one district, the council's suburb or town decides. If it still
   cannot, the consent is left unmatched with a note. A unit missing from LINZ falls back to the building number,
   but only when every address at that number is on one parcel (`address_base_number`).
3. **Legal description** (`appellation`): "Lot 1-3 DP 12345", "Lots 1 & 2 DP 500, Pt Lot 4 DP 600" and "Sec 12 SO
   3456" are expanded and normalised to LINZ's form. A multi-lot consent lists every parcel in `parcel_ids`.

When a later method finds a different parcel, the note records it ("appellation found another parcel"). The first
method still stands, and the share of such conflicts is a quality figure to report per council. Unmatched consents
are kept and counted at district level by their council.

Scale: national matching uses shapely's STRtree over the index (`load_finder`, parquet). The plain-Python grid
fallback exists so that the tests run without third-party packages, and for single small districts.

## The store across lists (`merge`)

Lists overlap, and a consent reappears as it moves from lodged to issued to CCC. The store is keyed by `consent_id`:

- A newer list updates the fields of a consent already held.
- An empty field never erases a known one.
- A list dated before the stored row changes nothing.
- `first_seen` never moves.
- If the newer list cannot place a consent that was matched before, the known parcel is kept.

## Area roll-ups (`rollup`)

Each area is counted per week (Monday start, by `decision_date`), consent type and work class. The areas are the
SA2 (roughly a suburb) and the region, from areas.py's `parcel_areas`, plus the district. The figures are the
number of consents, the sum of stated values and the number with a value; the sum is empty when none has one. Only
granted, issued and CCC-issued consents are counted, which is close to Stats NZ's "consents issued". Stats NZ
publishes monthly regional totals, so a reconciliation per region and month is the natural accuracy check once
real data exists.

The roll-ups hold no parcel or consent numbers, so they are the part that can be free and public (a funnel).

## API shape (platform, through the query service)

These fit the existing read-only MCP service (`service/server.py`). They are not built yet:

- `consents(area=<sa2|district|region code>, since=<date>, consent_type=, work_class=, building_use=, min_value=)`
  returns consent rows (area-only columns for the public audience).
- `consent(consent_id)` returns one row with its source and match method.
- `parcel(...)` gains a `consents` list where the audience allows parcel-level data (internal only until the
  owner's answer above).
- `consent_figures(level, code, from_week, to_week)` returns the roll-up rows (public).

Every response carries the source list, its date and licence, and the notice below. The weekly alert export is the
same query, run per subscription, written as CSV with the notice on its first line (`consents.py alert`).

Notice: "Information only, from council consent lists as published; not advice. Check the council's own record
before relying on any row. Parcel and area matches are derived and may be wrong (match_method says how)."

## Gaps before anything is sold

1. **Supply and licence.** No council list is mapped yet. The mappings are written when real lists arrive; none is
   guessed. Redistribution rights for Auckland's and Christchurch's paid lists are unconfirmed (research §2). Each
   needs the council's written terms before any row reaches a customer. Buying a list costs money: Auckland
   NZ$894–1,865/yr, Christchurch NZ$192/yr, Dunedin NZ$355/yr. That needs the owner's yes and an entry in
   `docs/SPENDING.md`.
2. **Demand.** No NZ buyer has said they would pay. Relab and Hubexo already sell consent data in some regions, so
   price and coverage decide the case.
3. **Privacy review.** Parcel-level versus area-only (above), and a fresh-eyes review of the privacy gate before
   outside use.
4. **Payment route and outreach.** Both are owner decisions, as in the first-customer proposal.

## Next steps

1. Chief of staff: obtain one real list (Christchurch's NZ$16 monthly list is the cheapest) and its reuse terms,
   with the owner's OK for the spend.
2. Lead: map that council in `COUNCILS`, run `normalise` → `match` against the national index and LINZ addresses
   on the laptop, and report the match rate per method and the conflicts. Then compare monthly totals with Stats NZ.
3. Add the API tools to the query service (public: figures; internal: rows).
4. Fresh-eyes review of the privacy gate and matching before any outside use.
