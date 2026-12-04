# Public conservation land near each parcel (T-139, DOC), 5 December 2026

## Source
DOC Public Conservation Land (Department of Conservation), ArcGIS FeatureServer/0 at
services1.arcgis.com/3JjYDyG3oajxU6HO/ArcGIS/rest/services/DOC_Public_Conservation_Land: polygons, EPSG:2193,
maxRecordCount 1000. Checked by the chief of staff on 5 Dec 2026: 10,953 records, last edited 4 Dec 2026. Licence in
the layer's description: "This work is licensed under the Creative Commons Attribution 4.0 International License."
(copyrightText "Department of Conservation"). Credit used on the map page (once, with the layer's dates) and in every note of the query services: "Contains DOC
Public Conservation Land data from the Department of Conservation, licensed CC BY 4.0".

As read (the chief of staff's full copy, 5 Dec): Type MARGINAL_STRIP 4,126, RESERVE 3,601, CONSERVATION_AREA 3,211,
NATIONAL_PARK 14, WILDLIFE_AREA 1. No record has an End_Date. No Start_Date lies in the future (the latest is 20 May
2026). Private_Ownership, Vested, Control_Managed and Overlays are "No" on every record. 319 outlines are invalid and
are repaired (`hazards.polygonal`). Total area is 87,359 km².

## Built like tsunami and liquefaction (`pipeline/conservation.py`)
- **`fetch OUT`** (monthly). It writes `lands.parquet` (one row per record: NaPALIS_ID, class, DOC's Type, Name,
  Legislation, Section, purpose, start date if still to come, outline) and `lands.json` (fetch time, the layer's
  edit date, counts per class, ended and not-yet-started records). A read is not used if it:
  - fails;
  - is not a polygon layer;
  - no longer states CC BY 4.0 in its description;
  - yields nothing;
  - holds an unknown Type;
  - shrinks under half of last month's (`keep_last.SHRINK`, by count or area).

  In each of those cases last month's lands are kept, marked stale, and every note says "as of" their date. With
  nothing to keep, the fetch fails and writes nothing. Both files are replaced together.
- **`build INDEX OUT`**. It places every parcel of the national index and writes `parcel_conservation.parquet` and
  `build.json`. `build.json` holds the counts, the index build, the rows and sha256, and the fetch used, so the query
  services can refuse a stale file, as they do for tsunami and liquefaction.

## Records
- **Ended records.** A record whose End_Date has passed at the fetch is dropped and counted.
- **Records starting later.** A record whose Start_Date is still to come is kept, and its note says "in DOC's record
  from <date>". DOC lists it in its public conservation land layer now, so dropping it would hide land DOC already
  shows. Saying the date lets the reader judge. (There are none today.)
- **Unknown Types.** An unknown Type stops the read, so last month's lands are kept, as liquefaction does with an
  unknown label.

## Columns, and why
| Column | Meaning |
| --- | --- |
| `cons_type` | Class of the nearest land: National park, Conservation area, Reserve, Marginal strip, Wildlife area; "None within 5 km" past the cap. |
| `cons_dist_m` | Metres from the parcel's boundary to that land; 0 where they touch or overlap; empty past 5 km. |
| `cons_name` | DOC's Name of that land. |
| `cons_pct` | Share of the parcel that is conservation land (any record, counted once). |
| `cons_strip_m` | Metres to the nearest marginal strip; 0 where one touches; empty past 5 km. |
| `cons_note` | DOC's record of the land(s), the layer's edit date and the fetch date, the credit, and "Indicative boundaries; check with DOC and the title". The query services' note. |
| `cons_note_map` | The map's short note (see "The map's note" below); not served. |

- **Touching.** Touching means within 1 m, which is then a distance of 0. DOC's outlines are read generalised to 1 m
  (maxAllowableOffset 1), and they do not sit exactly on LINZ's boundaries. Without this tolerance, a parcel that
  shares a boundary with a reserve would read "0.4 m away".
- **Slivers.** Overlap pieces thinner than 1 m (a morphological test, a -0.5 m buffer) are boundary noise and do not
  count toward `cons_pct`. A neighbour of a reserve then reads 0%, not 0.3%. A real overlap keeps its exact area.
- **Which land names the parcel.** Where several lands touch, `cons_type` and `cons_name` are the land covering most
  of the parcel. Where none covers any of it (they only touch), a marginal strip comes first, then the legend order.
  The note lists up to five touching lands with their shares, so nothing is hidden.
- **Marginal strips.** Marginal strips matter to professionals because of public access along water. A parcel
  touching one is said so in its note, in words ("Touches a marginal strip (<name>): land along a river, lake or the
  sea kept for conservation and public access (Conservation Act 1987, Part 4A)"). It also gets `cons_strip_m` = 0.
  The separate column exists because the query services never take a note as a search condition: without it,
  "parcels beside a marginal strip" could not be searched when the parcel is mostly in a reserve.
- **The 5 km cap.** Past 5 km a distance says little about a site. Those parcels get `cons_type` "None within 5 km"
  (a legend class of its own, which says it on the map) and empty distances.

## Placing 2.5 million parcels
- **Cutting outlines into pieces.** DOC's outlines are cut into pieces of at most 256 points: their boxes are halved
  along the longer side until each piece is small enough. That gives 18,110 pieces from 10,953 records in 10 s.
  Fiordland alone has 77,000 points, and a nearest search beside it would otherwise walk its whole outline. The
  pieces cover each land exactly, and a test checks that distances and shares match the whole outline.
- **Parcels in chunks.** Parcels are read 200,000 at a time, in the index's order, and sorted by parcel_id at the
  end. Sorting 2.5M outlines in DuckDB would cost memory.
- **Touching parcels.** These come from `STRtree.query(predicate="dwithin", distance=1)` on the arrays. Their shares
  come from `national_index.overlap`, which clips both shapes to their shared box first.
- **The rest.** `STRtree.query_nearest(max_distance=5000, all_matches=True)` finds the nearest land. A second tree,
  marginal strips only, gives `cons_strip_m`.

Timing:
- **Fixture.** The real 10 km window, a grid of 3,600 parcels, takes under 1 s.
- **National stand-in.** The full DOC layer (all 10,953 records through the real fetch path, a stand-in reader) with
  synthetic parcels: half within a few km of conservation land, half anywhere in New Zealand's box, 15-60 m boxes.
  250,000 parcels built in 40 s (peak 1.04 GB); 2,470,000 parcels in 316 s (peak 2.99 GB).
  Real parcels have more points than boxes, so allow up to twice the time.

## Where it goes
- **The map.** The map has a group of its own, "Conservation land (DOC)", with `cons_type` (category: greens; marginal
  strips the blue of water; none within 5 km the neutral slate), the two distances and the share. The short note
  (`cons_note_map`, below) sits under the class. It is joined from `LQ_CONSERVATION` and checked like the other files,
  so a parcel listed twice, or a file without `cons_note_map`, stops the build. The live check compares the new
  columns, the short note, and the page's group note with the `build.json` beside the file.
- **The query services.** `prepare_national.py --conservation DIR`. The provenance key is `conservation`, naming DOC
  with its licence, credit and fetch date. The file must hold every parcel of the index, since the source is national.
  `cons_note` is a note to read, never a search condition (filter on `cons_type`, or `cons_strip_m` = 0).
- **Publish.** `site/publish_full.sh` places the parcels again after a refetch or a new index.
  `publish_if_changed.sh` and `publish_free_if_changed.sh` include the file in their fingerprints, and the conservation
  tests are part of the publish gate.

## The map's note (chief of staff's review, 5 Dec)
The full note is about 370 characters a parcel. On all 2.47M parcels it would add about 0.9 GB to the map's 1.7 GB
of side-panel data (4,512 files; the build uses 14,357 of its 20,000-file limit), and more `DETAIL_MAX` splits. So
the map takes a short note, `cons_note_map`, written by `conservation.py` next to the full one:
- **touching:** up to three lands, "Name (class), share" or "Name (class), touches", then "and N more"; for a
  marginal strip, "Touches a marginal strip (Name): public access along the water";
- **nearest within 5 km:** "Name (class), N m" (the name is nowhere else on the map);
- **none within 5 km:** no note (the class says it).

A record starting later adds ", in DOC's record from <date>" inside the brackets. The fixed sentences go once on the
page: the layer's edit date and fetch date (or "as of", for lands kept from an earlier month), the credit, "Indicative
boundaries; check with DOC and the title", and what a marginal strip is. They come from `conservation.page_note`, built
from the lands' record that `build.json` keeps (as `lands.json` held it when the parcels were placed). `meta.json`
carries it as `group_notes`, and `map.js` shows it under the legend and once under the group in the side panel. The
Sources table says what a marginal strip is. Tsunami and liquefaction still repeat their dates, credit and caveat in
each parcel's note; they were left as they are.

Measured on the 2.47M-parcel synthetic run (the full DOC layer; half the parcels near conservation land, half anywhere,
so 40% are past 5 km), as JSON in the side panel (UTF-8, quotes and commas):

| Map note | Mean characters | Total characters | Side-panel JSON |
| --- | --- | --- | --- |
| Before: the full `cons_note` | 370.4 | 914.8 M | 922 MB |
| After: `cons_note_map` | 33.5 (56.2 where there is one) | 82.8 M | 92 MB |

With the other four columns (81 MB), the layer adds about 0.17 GB to the side panel, not 1.0 GB: about +10% on 1.7 GB.
Real parcels are closer to conservation land than the synthetic half placed anywhere. If every parcel had a note of
the mean length where there is one, the layer would add about 0.22 GB. The join file grows from 44 MB to 61 MB.
Placing takes the same time (312 s, peak 2.34 GB).

## Not done
- DOC tracks: the other half of the T-139 item.
- Whether a parcel is itself DOC land in LINZ's titles: the share answers it approximately.
- A check of a sample against DOC's own map viewer. This needs the network: do it at the first live build.
