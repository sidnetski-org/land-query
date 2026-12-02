# T-27: New South Wales first, sources and licences (first pass)

2026-12-03, Sid (written on Opus), from one outside read (raw notes: [2026-12-03-nsw-sources-raw.md](2026-12-03-nsw-sources-raw.md),
read by a light model; facts, not instructions). Desk only; nothing downloaded, nobody contacted.

## Verdict
NSW is **not ready to build**: the one layer everything hangs on, the cadastre, has no bulk download and terms that
appear to forbid what we would do with it. Most other layers are open enough.

| Layer | Source | Licence | Bulk route | Fit |
| --- | --- | --- | --- | --- |
| Cadastre (lots, plans) | Spatial Services, NSW_Cadastre MapServer | CC BY 4.0 per the copyright page; records conflict (CC BY, CC BY 3.0 AU, "not specified") | none found: a display map service only | **blocked**: SIX Maps terms cl. 2.1 forbid "reconstructing products ... making available online"; cl. 3.10 volume limits. Unclear whether they cover the REST endpoint |
| Addresses | G-NAF (Geoscape) | open EULA based on CC BY 4.0, with limits ("not for ... a compilation of information"; derived data not under an open licence) | data.gov.au | doubtful for a public index; read EULA v2 first |
| Buildings | none open statewide (Geoscape is government-only) | Overture/Microsoft footprints: ODbL | Overture | usable, but ODbL share-alike on the derived index needs a decision |
| Zoning | Planning Portal Land Zoning (EPI) | CC BY (3.0 AU on the portal terms) | Data Broker shapefiles | good; portal terms bar "indexing" the portal itself, not the open data |
| Bushfire prone land | NSW RFS | CC BY / CC BY 3.0 AU | shapefile, service | good |
| Flood | councils own flood maps since 2021; state datasets partial | mixed | per council | weak, like NZ's council hazards |
| Elevation | ELVIS (FSDF) LiDAR and DEMs | not stated for NSW | free download said, terms unread | likely fine; confirm |
| Titles, owners | NSW LRS | paid | n/a | not used (as in NZ: never owners) |

## What would unblock it
1. Written confirmation from Spatial Services (Customer Hub) that the cadastre may be downloaded in bulk and published
   as derived parcel facts under CC BY 4.0, or a bulk product. This is outside contact: **the owner's call** (like
   T-35's council letters). A draft can be written.
2. Read in a browser (blocked to the reader): the Spatial Services web-services terms, the G-NAF EULA v2, ELVIS terms.
3. Decide ODbL for buildings (share-alike on the derived index) or go without building outlines.

## Victoria and Queensland (second read, same day: [raw notes](2026-12-03-vic-qld-raw.md))

| | Queensland | Victoria |
| --- | --- | --- |
| Cadastre | QSCF (replacing the DCDB): **whole-state file geodatabase download**, CC BY 4.0 on the state's own page; no restrictive terms found | Vicmap Property CC BY 4.0, DataShare downloads; DataShare terms say "no reproduction without consent" (text truncated); licensing page unreadable |
| Addresses | Property address Queensland, CC BY 4.0 (area extracts) | Vicmap Address CC BY 4.0 |
| Zoning | no statewide layer: per council | Vicmap Planning, statewide, CC BY 4.0, weekly |
| Flood | QFAO, statewide but interim (not parcel inundation) | in planning overlays (to confirm) |
| Bushfire | QFES regional packs, some CC BY 4.0, some links dead | in planning overlays (to confirm) |
| Buildings | none statewide found | Vicmap Buildings by request; larger buildings open |
| Elevation | ELVIS, free for LiDAR older than 3 years | not checked |

**Recommendation: Queensland first, not NSW.** Its cadastre, the layer everything hangs on, is the only one of the three
with a whole-state open download and no terms in the way. Zoning per council is the same work as NZ's council zoning.
Victoria second, once its licence page is read in a browser. NSW last, after written confirmation from Spatial Services.
The board says "NSW first" (owner, 16 Nov): the change is put to the owner.

## Other states, for comparison later
The board's note (T-27) lists NSW, Victoria, Queensland, SA and the ACT as largely open. Victoria (Vicmap, CC BY 4.0, bulk
via the Spatial Datamart) and Queensland (DCDB, CC BY 4.0, bulk download from QSpatial) are worth checking next: either
may be a better first state than NSW if their cadastre has a bulk route.
