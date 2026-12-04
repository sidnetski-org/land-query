# Walking distances (T-135), 4 Dec 2026

Goal: for every parcel in the national index, the walking distance along OpenStreetMap paths and roads to the nearest
school, bus stop, supermarket, GP, park and the coast, and which one it is. Owner's OK 2026-12-03: network distance
only, never straight-line; no routes or directions (the page may link out to a map); published as a separate file
under the ODbL beside the CC BY data.

## Source
Geofabrik's New Zealand extract of OpenStreetMap (download.geofabrik.de, .osm.pbf, checked against its md5), read with
pyosmium. Licence ODbL 1.0, attribution "© OpenStreetMap contributors". The extract's timestamp goes in the output's
provenance. Saved in ~/work/projects/land-query-walk/osm (outside the repository).

## Walking network
- Ways with a `highway` tag a person can walk on: footway, path, pedestrian, steps, living_street, residential,
  unclassified, service, track, tertiary(_link), secondary(_link), primary(_link), trunk(_link), cycleway, bridleway,
  road. Left out: motorway(_link), construction, proposed, abandoned, platform, raceway, bus_guideway.
- Left out where `foot=no`, or `access=no|private` without `foot=yes|designated|permissive`.
- Undirected (walking ignores oneway). Edge length: straight segment length in NZTM2000 between consecutive nodes.
- Disconnected islands of the network stay in; a parcel on one simply finds nothing within reach.

## Places (sources)
| measure | OSM tags | as |
|---|---|---|
| school | amenity=school | point or area |
| bus stop | highway=bus_stop; public_transport=platform with bus=yes | point |
| supermarket | shop=supermarket | point or area |
| GP | amenity=doctors; healthcare=doctor | point or area |
| park | leisure=park | area |
| coast | natural=coastline | line |

A point joins the network at its nearest network node within 200 m (that short leg counted in the distance). An area
or line joins at every network node inside it (leg 0) or within 30 m of its edge (leg: the distance to the edge); for a
large park the walk ends at its edge, not its middle. A place that reaches no node is listed in the provenance as unreached.

## Parcels
Each parcel's representative point (rep_x, rep_y) joins the network at its nearest node within 500 m; that leg is added
(it is the walk from the parcel to the street, not a shortcut between places). No node within 500 m: no value.

## Distance
One multi-source shortest-path run per measure on the whole network (scipy.sparse.csgraph.dijkstra, min_only, with
the places as virtual sources carrying their join legs), cut at 10 km: further is "over 10 km" (no value). Output per
parcel: distance in metres (rounded to 10 m) and the nearest place's OSM id and name.

## Output
~/work/projects/land-query-walk/out/parcel_walk.parquet (one row per parcel) and walk.json (provenance: extract date,
counts, unreached places, method, licence). Published as its own file with the ODbL notice; joined into the map and
query service only as a separate, attributed layer (later steps).

## Checks
- Synthetic graph test: known distances, an area source, an island, the 10 km cut.
- Spot checks on a handful of real parcels against a map by hand (recorded here).
- Distance never below the straight-line distance between parcel point and place (a test over all parcels).

## Step 1 done (4 Dec)
Extract 2026-12-01T20:58Z (md5 checked). Network 8.38 M nodes, 8.74 M edges; national build 320 s, 3.6 GB peak.
2,364,375 of 2,470,026 parcels join the network within 500 m. Within 10 km: school 2.20 M parcels, bus stop 1.94 M,
supermarket 1.93 M, GP 1.68 M (OSM maps only 741 GPs: coverage is thin, say so beside the figure), park 2.17 M,
coast 1.39 M. Medians: school 810 m, bus stop 420 m, coast 2.15 km. Check over every parcel: no walk shorter than the
straight line to its place (beyond the 10 m rounding); first run failed it by up to 35 m because areas joined at nodes
outside their edge with no leg, now counted. Walk / straight line median 1.34-1.40. Spot check: 1 Lambton Quay,
Wellington: Wellington Girls' College 370 m, New World 520 m, bus stop at the door, coast 320 m.
Names (4 Dec): a GP practice whose OSM name starts with "Dr"/"Drs" (13 of 741, e.g. a doctor's own name) is published
as "GP practice"; the distance is unchanged (D-52: a person's name is not attached to every parcel nearby).

## Step 2 (map), 4 Dec
Six measures in their own group "Walking distance (OpenStreetMap)" (fixed colour scales: 0-3 km school, bus stop, park;
0-5 km supermarket, GP; 0-10 km coast; grey = no path within 10 km or no path within 500 m of the parcel), the nearest
place's name under each in the side panel. build_map.py joins LQ_WALK beside the area ladder (national_source());
publish_full.sh rebuilds the file when the national index is newer; publish_if_changed.sh counts it as a change;
check_live.py compares sampled parcels' distances with the file. The page credits OpenStreetMap (ODbL) apart from the
CC BY sources and links the published file (step 3). The query service gets the walking and area columns together
when it is deployed (it carries neither yet).

Next: (2) join into the query service and the map as a separate attributed layer (ODbL notice), (3) publish the file
with its licence, (4) school zones and equity index once Education Counts' licence is known (T-131).

## Monthly refresh (5 Dec)
`site/walk_refresh.sh`, run by `landquery-walk-refresh.timer` on the 2nd of each month at 01:15 NZ. It downloads the
md5 first and stops when it equals the extract in use; otherwise it downloads the extract, checks its md5, builds into a
new folder and compares that build's walk.json with the one in use (`pipeline/walk_check.py`): parcels joined and
parcels within the limit per measure may drop at most 5 %, places per measure at most 10 %, and no walk may be shorter
than the straight line. Only then the folders are swapped (the previous kept as `out.prev`). The run holds the map
publish's lock. Any failure keeps last month's file. The ODbL release (`walking-YYYY-MM-01`, from the extract's month)
is a separate step a person runs: `walk_refresh.sh --release`.
