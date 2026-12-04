# REPORT: conservation land, review fixes (T-139) (worker session, 5 Dec 2026)

Branch `worker/20261205-0745`, on top of `worker/20261205-0729` (`d1f48932`). The two changes the chief of staff asked
for:
1. a short note on the map, with the fixed sentences once on the page;
2. the layers item renumbered to T-139.

No network was used, and nothing was fetched, published or installed.

## 1. The map's short note
**`pipeline/conservation.py`** writes a second column, **`cons_note_map`**, for the map only. The full `cons_note`
is unchanged and stays in the join file and the query services (`prepare_national.py` takes its columns by name, so
`cons_note_map` is not served).

The short forms (`note_map`):
- **touching:** up to 3 lands, `Name (class), 25%` or `Name (class), touches`, then `; and N more`. For a marginal
  strip, `. Touches a marginal strip (Name[, …][ and N more]): public access along the water`;
- **nearest within 5 km:** `Name (class), 1,018 m`;
- **none within 5 km:** empty (the class says it);
- a record starting later: `Name (class, in DOC's record from 2027-01-01)`.

**The fixed sentences, once on the page:** `conservation.page_note(record)` gives the layer, its edit date and fetch
date (or "as of …" for lands kept from an earlier month), the credit, "Indicative boundaries; check with DOC and the
title", and what a marginal strip is.
- **Where the dates come from.** `build.json` now keeps the lands' record (`lands`), as `lands.json` held it when the
  parcels were placed. So the page's dates always belong to the lands the parcels show, even when a refetch has come
  in since. That is why I read it from `build.json`, not `lands.json`.
- **`site/build_map.py`.** It joins `cons_note_map` (not `cons_note`) and shows it under the class. It puts the
  fixed sentences in `meta.json` as `group_notes` ({"Conservation land (DOC)": …}). A join file lacking one of the
  map's columns (one built before this change) stops the build with "rebuild it". An older `build.json` without
  the record gives a warning, and the page then names DOC without dates.
- **`site/map.js`.** It shows the group note under the legend, for the four conservation measures. It also shows it
  once under the group heading in the side panel. It is read from `meta.json`, never from each parcel's row.
- **`site/map.html`.** The Sources row now says what a marginal strip is, and that the dates are shown with the
  measures. The credit was already in the row and in the footer.
- **Tsunami and liquefaction** repeat their fetch date, credit and caveat in every parcel's note. The page had no
  per-source date place before this one. As asked, I did not change them.

**`site/check_live.py`** compares what the map shows:
- the class, distances, share and `cons_note_map` against the file (`LQ_CONSERVATION`);
- the page's `group_notes` against `page_note` from the `build.json` beside that file.

**Size** (the 2.47M-parcel synthetic run: full DOC layer, the same index as last session, rebuilt with the new code):

| Map note | Mean chars | Total chars | Side-panel JSON |
| --- | --- | --- | --- |
| Before (full `cons_note`) | 370.4 | 914.8 M | 922 MB |
| After (`cons_note_map`) | 33.5 (56.2 where there is one; 1,471,483 of 2,470,000) | 82.8 M | 92 MB |

- **Expected side-panel growth.** The whole layer (the note plus the other four columns, 81 MB) adds **about
  0.17 GB, not about 1.0 GB**: about +10% on 1.7 GB.
- **Caveat on the measure.** In the synthetic run, 40% of parcels are past 5 km. Real parcels are closer to
  conservation land, so allow up to **about 0.22 GB** (every parcel with a note of the mean length).
- **Other changes.** The longest note is 368 characters (three Mavora Lakes lands, two strips). The join file grows
  from 44 to 61 MB. Placing takes the same time: 312 s, peak 2.34 GB.

## 2. Renumbering
The board keeps **T-136** for "First paying customer". "The other top-10 layers" is now **T-139**. I also changed:
- T-27's "top-10 layers (T-131 to T-136)", which now reads "T-131 to T-135 and T-139";
- every layers reference in `pipeline/conservation.py`, `test_conservation.py`, `site/build_map.py`, `check_live.py`,
  `test_site.py` and `publish_full.sh`;
- the same in `service/` (`catalogue.py`, `landquery.py`, `prepare_national.py`, `test_service.py`, `host/start.py`,
  `host/Dockerfile`, `laptop/README.md` and `free/publish_free_if_changed.sh`);
- `SOURCES.md`, the conservation design note, and `docs/research/demand-2026-12-03/licences.md` ("look in LINZ title
  memorials when building T-136" is the right-of-first-refusal flag of the layers item).

The consents files (`consents.py`, `test_consents.py`, fixtures README, consents proposal, the 4 Dec report) keep
T-136.

## How I checked it
- `pipeline/test_conservation.py`: **21 passed**. The new test covers:
  - each short form: four lands with "and 1 more" and the strip line; inside one; 10 m away; none; a later start;
    unnamed; five strips → three named and "and 2 more";
  - no credit, caveat, dates, DOC record or strip definition in any map note, and each shorter than the services'
    note;
  - the same text from a fresh run (deterministic);
  - the page note's exact words, with "as of" for kept lands.

  The real-fixture strip parcel checks its exact short note. The build test checks the new column, no "as of" per
  parcel, and `build.json`'s `lands` = `lands.json`'s record.
- `site/test_site.py`: **50 passed**, including:
  - the join takes `cons_note_map` and never `cons_note`;
  - an old file without `cons_note_map` stops the build with a reason;
  - `group_notes` from `build.json` (exact words, none without the file, older `build.json` → None), the map.js
    hooks, and the Sources row;
  - check_live fails on: the services' full note shown in place of the short one, a wrong short note, a missing
    group note, and a stale group note (plus all the earlier cases).
- `service/test_service.py`: **63 passed**.
- **Other pipeline tests all pass:** areas 8, consents 32, finish 3, liquefaction 38, measures 5, national 46,
  review 55, tsunami 22, walking 5, zoning 5. So do free/test_area_worker 6, test_density 4 and test_deploy 6.
- `service/free/test_free.py` fails the same way on the untouched tree (it needs arguments and a running
  `wrangler dev`; it is not a unit test).
- `node --check site/map.js` is clean.
- I did not run a full map build. It needs the published result branches through `git fetch`, which is network.

## Needs lead
- **`docs/research/2026-12-05-crime-jobs-sources.md` is not in this repository** (no branch here has it), so I could
  not renumber its "T-136 items 2 and 3" and "(T-136)". Where it lives, those should read T-139, and "T-136 Shovels for
  NZ" stays.
- **The first live build** (from last session's list) must place the parcels with this code. A
  `parcel_conservation.parquet` built before it lacks `cons_note_map`, and the map build stops on it by design. On the
  laptop no such file exists yet, so the steps in the previous report stand.
- **After the first full build, check the real growth.** Expected about +0.17 to 0.22 GB of side-panel JSON; also
  check the file count and the `DETAIL_MAX` splits.
