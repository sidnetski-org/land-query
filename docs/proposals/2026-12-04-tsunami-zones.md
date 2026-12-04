# Tsunami evacuation zones per parcel (T-134, first council-layer hazard), 4 December 2026

## Why tsunami first
No national hazard layer may be used commercially (docs/research/2026-12-04-national-hazards.md). Tsunami
evacuation zones have the widest open coverage among council layers, and they follow one national scheme (NEMA's
red, orange and yellow zones), so a single column means the same thing in each region.

## Sources (CC BY on the item; council survey of 4 December)
| Area | Districts | Layer | Zone field |
| --- | --- | --- | --- |
| Taranaki | New Plymouth, South Taranaki, Stratford | services9 .../Taranaki_Tsunami_Inundation_Zones/FeatureServer/0 (CC BY 4.0) | `Zone`, first word (Orange ...) |
| Wairarapa | Masterton, Carterton, South Wairarapa | gis.mstn.govt.nz .../TsunamiEvacuationZones/MapServer/0 (CC BY 3.0 NZ) | `Col_code` red/orange/yellow |
| Marlborough | Marlborough | gis.marlborough.govt.nz .../OpenData1/MapServer/16 (CC BY 4.0) | `EvacuationZone` Orange/Yellow |
| Nelson Tasman | Nelson City, Tasman | topofthesouthmaps.co.nz .../DataHazards/MapServer/0 (CC BY 4.0) | `EvacuationZones` Red/Orange/Yellow |
| Christchurch | Christchurch City | gis.ccc.govt.nz .../WaterCharacteristic/FeatureServer/43 (CC BY 4.0) | `ZoneType` Blue (one zone; "No Zone" left out) |

Held back: Hawke's Bay (open layer has no zone field and says "Historic"), Tararua (zones "1"/"2", meaning not
stated), Greater Wellington (two items for one layer state CC BY 4.0 and BY-NC-ND), Northland (item CC BY, council
terms non-commercial), Bay of Plenty and Waikato (CC BY-ND: no derived work).

## Columns (a join file, like the area ladder and walking distances: no national index rebuild)
- `tsunami_zone`: the most severe zone covering at least 10% of the parcel or 1,000 m2 of it (an edge that only grazes does not count) (Red > Orange > Yellow; Christchurch's Blue is
  its own one-zone scheme and is shown as such). "Outside" where the region maps zones and the parcel touches none;
  empty where the region publishes no open zones.
- `tsunami_zone_pct`: the share of the parcel inside any zone.
- Note: the region's own zone description and the source, as for flood and coastal areas.
Only the parcel's own district's source counts. Areas, not lines; a layer that yields no areas fails the source.

## Check (4 Dec): 160 sampled parcels against each council server's own answer at the parcel's centre point: all agree in or out; 7 differ in colour, each explained by the rule (a zone counts over 10% of the parcel or 1,000 m2; zones are side-by-side bands, so a parcel can be 66% orange with a 5% red strip). Data: docs/findings/2026-12-04-tsunami-server-check.csv. Taranaki held back ("Purple 10 m" zones unexplained).

## Checks before it goes live
Counts per region (any part / half or more), a sample of parcels compared by hand with the council's map, tests on
a made-up layer (zone order, outside versus empty, own district only), and a fresh-eyes review.

## Monthly refetch never loses zones (4 Dec, T-134 follow-up)
`tsunami.py fetch OUT` judges each region against last month's zones in OUT (`pipeline/keep_last.py`). A region whose
read fails, yields no areas, holds a zone value outside the scheme, or shrinks under half of last month's areas (by
count or by total area) keeps last month's zones; `zones.json` records it `stale` (since, last tried, why) and keeps
its `fetched` date, so each parcel's note says "as of <date>" and `build.json` lists the stale regions. A region with
nothing to keep fails as before (empty, never Outside). Both files are replaced together after every region is
settled; a build refuses a zones file and record of different fetches. `publish_full.sh` places parcels again when the
zones were refetched, not only on a newer index. The same rule applies to the flood and coastal areas
(`hazards.fetch_all`, last month's files from `LQ_HAZARDS_PREV`).
