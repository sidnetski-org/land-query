# First paying customer: proposal (4 Dec 2026)

land-query is #1 in the owner's triage list (Seal Chat 2026-12-04 11:14: everything beyond running costs goes to the
top project). Standing goal: a first paying customer. Written by Sid on Opus from what the repository already holds; no
new outside research yet (that is step 1 below).

## Rules this must fit (owner, 4 Dec)

- No debt, no uncapped liability reaching the owner (sole trader); information, never advice; plain reliance notices.
- Compete only where buyers choose on function or price, never where they choose on trust or brand. So: no consumer
  "should I buy this house" product (trust-driven, high reliance; the pre-LIM idea was dropped for this reason).
- Judge before building: money already flowing for this or something close, a clear reason ours wins, small to build.
- No contacting people without the owner's yes; no personal data.

## Who pays, from the demand deep dive (docs/research/demand-2026-12-03)

| Segment | Paid today? | Fits the rules? | Our edge |
| --- | --- | --- | --- |
| Developers, architects, planners: feasibility screening (zoning, overlays, hazards, parcel size) | Yes: Archistar/LandInsight-style tools overseas; in NZ each council's own viewer, by hand | Yes: professionals, function-driven, they check the plan themselves | One national schema; search the country by conditions; bulk queries. Nobody in NZ has it |
| Insurers, lenders: hazard exposure | Yes (Cotality, PriceHubble) | No: trust/brand-driven, high reliance | — |
| Home buyers | Yes (LIM ~NZ$440; resellers up to NZ$1,299) | No: consumer reliance, trust | — |
| Researchers, journalists, NGOs | Little | Weak payer | Area ladder roll-ups |
| AI agents and apps | Thin (x402 market ~US$50k/week total, small sellers earn cents; 2x scan 4 Dec) | Yes | First NZ parcel API; keep free as a funnel, not the revenue |

So the first paying segment is the professional one: developers, architects, planners and small subdivision or
infill builders screening sites.

## Smallest sellable version

"Site finder" for professionals: search parcels in a district by conditions (zone class, area, hazard flags, slope later)
and download the matching list with sources and dates, per run. Information only, each row with its source, date and a
"check the district plan" notice. Price per export or a small monthly plan; sold as a business-to-business service, so
the CGA can be contracted out in writing and caps can hold.

What exists already: the national parcel index, zoning for ~22% of parcels (13 councils + Tasman, Rotorua from 3 Jan),
national hazard layers in progress (T-134, tsunami shipping 5 Dec), the query service (free version deploying after
review). Missing: coverage in the big cities (Auckland licence clause T-35; Wellington, Hamilton, Tauranga, Dunedin
publish only in ePlan viewers), a condition-search front end, export, payment.

## Honest gaps

- Coverage: without Auckland, Wellington, Hamilton, Tauranga, Christchurch-level coverage the product is weak where most
  developers are. Which big councils are open (licence) decides the first market; Christchurch and Canterbury districts
  need checking.
- Demand proof: no NZ buyer has said they would pay. Before building the paid part: evidence of NZ professionals paying
  for site-finding today (tools, prices, counts).
- Payment route: business buyers; card processors carry an uncapped seller indemnity (2x research 4 Dec); bank transfer
  or invoice puts the owner's name on documents. Owner decision when we get there.
- Reaching buyers needs contact or publishing: owner's yes.

## Steps

1. Chief of staff (outside research): who in NZ pays for site-finding/feasibility today, at what price; which big
   councils' zoning is openly licensed. Judge go / no-go on that evidence.
2. Lead (code, no web): condition search over the national index + CSV export with sources, dates and notices, on
   what we have; tests.
3. If go: owner questions (payment route; first outreach) as one-word asks.

## Step 1 result (same day; docs/research/first-customer-2026-12-04/research.md)

- Paying market exists: Cotality Property Guru NZ$190-380/mo (12-month minimum), Relab NZ$57-479/user/mo (feasibility
  region-limited), SiteLenz NZ$25/report (Auckland only), Plot Potential, Planr (free zone lookup in 6 cities).
  No customer counts published.
- Licences: no big council verified as openly licensed for zoning. Wellington City "No License Provided", Hutt "check
  with source", Tauranga needs a data licence agreement, Auckland unverified (CC BY 3.0 on older releases).
  Christchurch and Upper Hutt are the best leads, unverified.
- Government is moving: the Planning Act (recorded as passed 30 Sep 2026, single source) moves ~1,175 local zones to a
  national standard set (second tranche mid-2027), and Budget 2026 funds a national data foundation and e-Plan viewer.
  A free national zoning viewer from government within ~1-2 years would undercut a paid national zoning search.
- No NZ developer/architect asks for a national tool found (vendor marketing only).

Verdict (Sid, Opus): NO-GO for a paid national zoning site-finder now: the big cities are not ours to use, incumbents
already sell to the professionals, and government is building the national layer. Keep zoning work to open councils
only. The paying path for land-query is not proven; owner to decide whether it stays #1.
