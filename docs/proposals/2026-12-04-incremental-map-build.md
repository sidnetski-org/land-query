# Incremental map build: redraw only the pieces whose inputs changed

Status: design, measured 2026-12-04 (Sid, written on Opus). Owner asked 2026-12-03 17:13/17:23: redraw only changed
pieces, identical output, same Cloudflare home, orders of magnitude faster, no quality loss.

## Measured
- Two national indexes 11 days apart (built 2026-11-21 and 2026-12-02): 952 parcels added, 333 removed, 1,868 reshaped,
  2,467,206 unchanged. The changed shapes fall in 689 of the 4,825 street-level (L0) pieces (14%).
- Values (53 columns other than the shape) changed on 10,960 parcels, in 2,525 L0 squares (52%): the side-panel detail
  files change about half the time; the value files (data/v) change whenever any value does. Neither holds shapes.
- Build time by stage (national, under cProfile 2026-12-04 00:0x, 1,359 s in all; without the profiler about 15 min):
  drawing the levels 598 s (level_shapes 158, square 42, gzip 38, encode 34, detail files the rest); fetching the
  outside layers 317 s (water 269, land outline 29, coastline 19); sea parts 171 s; search shards 114 s (search_key
  56); colour_arrays 62 s; reading parcels 33 s; blend cells 16 s; value files 14 s.
- Upload is already incremental: Workers static assets skip files whose content is already uploaded
  (3 Dec 16:52: 6,468 uploaded, 7,738 already there, 77 s). So any piece whose bytes stay the same costs nothing.

## Why every piece changes today
Each piece stores, per parcel, its *place* in the value files. Places are positions in the sorted parcel list
(detailed parcels, then blended cells, then the rest), so one new parcel shifts every later place, which changes the
bytes of nearly every piece, so nearly every piece is redrawn and uploaded. The outside layers (water, land outline,
coastline) are also fetched live at every build, so two builds of the same index can differ (3 Dec: 15 sea pieces).

## Design
1. Stable places. A place map (parcel id -> place; blended cell (level, column, row) -> place) is kept with the
   build state and carried from build to build. Sections stay as now (detailed, cells, rest) so council-only measures
   stay short files, each with spare room (2% parcels, 5% cells). A parcel keeps its place while it exists; a removed
   parcel's place is left empty (value 0 = none, which the page already draws grey) and handed to a new parcel in the
   same section; when a section is full the map is renumbered from scratch (a full build, as today). No page change:
   map.js already reads places and treats 0 as none.
2. Fixed snapshots of the outside layers. Water, land outline and coastline are saved once per national index (with
   its date) instead of fetched every build. Builds become repeatable: same inputs, same bytes.
3. Piece cache. Each piece gets a fingerprint of everything that sets its bytes: level and tolerance; per parcel its
   id, place, council, shape hash, area and point; its blended cells; its water shapes; and a hash of the drawing code
   (build_map.py's encode/level_shape/square). A piece whose fingerprint matches the last build is copied (hard link)
   with its index entry; only the rest are drawn. Sea parts are cached per parcel by (shape hash, land snapshot id).
4. Proof of identical output. An incremental build must equal a full build from the same place map and snapshots,
   byte for byte (data_id). Checked (a) in test_site.py on the council build with a planted change (one parcel added,
   one removed, one reshaped), and (b) in the background after each national-index change: a full build is made and
   compared; a mismatch alerts and the full build is the one published.

## One-time change
The first build with stable places renumbers once (new data id, every piece uploaded once, as any full publish today).
After that a typical week should redraw and upload a few percent of pieces.

## Expected gain (estimate from the profile, not yet measured)
- Snapshots remove the 317 s fetch from every build but the monthly one; the sea-part cache removes ~170 s.
- Drawing: on the 11-day change above, 14% of L0 pieces and a larger share of the coarser levels (more parcels per
  piece) would be redrawn: roughly 600 s -> 100-150 s.
- What is left runs over every parcel each build (search shards, colour arrays, reading, blending: ~240 s).
- So about 3-4x from caching alone (15 min -> ~4-5 min), not orders of magnitude. Getting further needs the per-parcel
  Python loops on arrays (search_key, colour_arrays' generators, square) and search shards cached by their rows; each
  of those is checked the same way (identical data id). Worth doing in that order: snapshots (largest, simplest, also
  makes builds repeatable), then stable places + piece cache, then the loops.
- Step 1 DONE 4 Dec (d683fea): snapshots in ~/work/projects/land-query-layers; national build 932 -> 724 s; two builds
  byte-identical (after fixing the national search rows' order, which differed run to run).
- Inside drawing (598 s): level_shapes 158, clean() for the detail files 110 (one Python call per value: ~150 M),
  write_level's own loops 90, square 40, bounds 38, encode 34, gzip 29, json 15. clean() on arrays must match Python's
  round() exactly (numpy's rint(x*10)/10 can pick another digit near a half: keep round() for those); or cache detail
  files per square by a hash of their rows.

## Not in scope
Splitting the value files per area, a different piece format, or any page change.

## Step 2 measured (4 Dec, branch incremental-map-design)
Stable places coded (stable_places; LQ_PLACES state file). Without a state file the numbering is today's: national
data id e5263e4496236610, the same as main. With state, from the 2026-11-21 index to the 2026-12-02 one (same water
snapshot): pieces changed L0 317/4,825, L1 211/1,400, L2 69/140, L3-5 28/61 (10% of pieces in all); detail 1,096/4,370;
value files 47/47; search 2,108/3,362 (shard splits move: next). Build time unchanged (737 s) until the piece cache.

## Piece cache measured (4 Dec)
Fingerprint per piece (parcel ids, places, councils, shape hashes, areas, points; blended cells; water shape hashes;
the drawing code's own text, GEOS and numpy versions); sea parts cached per parcel. Same data id in every case
(56afa1d6d2c4a10d): cold cache 753 s; warm, nothing changed 298 s; after the 11-day index change 526 s (736 of 6,426
pieces drawn, 147 sea parts). On in publish_full.sh (state in ~/work/projects/land-query-state; delete it for a full
build). The first publish with it numbers places afresh with spare room: a new data id once. Left (step 3): ~300 s
that runs over every parcel each build (search shards 114, clean() 110, colour arrays 62, water simplified at every level).

## Step 3, first part (4 Dec, branch fast-step3)
Side-panel values rounded a column at a time (clean_column: numpy where the answer is certain, Python's round() near
halves), search keys with an ASCII fast path and sizes counted once in the shard split, measure positions found once
for all measures. Same national data id as live (c9655e8ef88a53c9) cold and warm; warm build under the profiler 543 ->
360 s (clean 109 -> 26 + 39, search shards 112 -> 53, colour arrays 61 -> 39). Left: the council/pilot side-panel rows
(still one clean() a value), clean_column's text columns, json, write_level's own loops, water simplify per level.
