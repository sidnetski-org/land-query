# REPORT: conservation land nearby, DOC (T-136 layer) (worker session, 5 Dec 2026)

Branch `worker/20261205-0729`, on top of `faccc008`. I built the layer the way tsunami and liquefaction were built:
- the fetch keeps last month's lands when a read goes wrong;
- each parcel is placed in a join file;
- it is wired into the map, query services, live check, credits and publish scripts;
- it has tests.

There was no network, so nothing was fetched live, published or installed. The tests use the chief of staff's copy
of the layer (`/home/worker/data/pcl-2026-12-05.geojson`) and stand-ins.

## What changed
- **`pipeline/conservation.py`** (new):
  - `fetch OUT` writes `lands.parquet` and `lands.json`.
  - `build INDEX OUT` writes `parcel_conservation.parquet` and `build.json`. `build.json` names the index build, the
    rows and sha256, and the fetch used, as tsunami and liquefaction do.
- **The fetch**:
  - It checks that the layer is polygons and that its description still states CC BY 4.0.
  - It reads it with outSR 2193 and maxAllowableOffset 1, in pages of 200.
  - DOC's Type maps to five classes. An unknown Type fails the read.
  - The following keep last month's lands, marked stale, so every note says "as of" their date (`keep_last`): a
    failed read, an empty read, a malformed read, a read that no longer states the licence, or a read under half of
    last month's (by count or area).
  - With nothing to keep, the fetch fails and writes nothing.
- **End and start dates**:
  - A record whose **End_Date has passed** is dropped and counted.
  - A record whose **Start_Date is still to come** is **kept**, and its note says "in DOC's record from <date>". DOC
    already lists it as public conservation land; the date lets the reader judge. There are none in today's copy.

### Columns per parcel (every parcel of the national index)
| Column | What it is | Why |
| --- | --- | --- |
| `cons_type` | Class of the nearest land: National park, Conservation area, Reserve, Marginal strip, Wildlife area; **"None within 5 km"** past the cap | A class of its own past the cap, so the map's side panel still shows the note |
| `cons_dist_m` | Metres from the parcel's boundary; **0 within 1 m** (touching or overlapping); empty past 5 km | DOC's outlines are read generalised to 1 m and do not sit exactly on LINZ's lines |
| `cons_name` | DOC's Name of that land | |
| `cons_pct` | Share of the parcel that is conservation land (any record, counted once); slivers under 1 m wide do not count | So a neighbour of a reserve reads 0%, not 0.3% |
| `cons_strip_m` | **(added)** metres to the nearest marginal strip; 0 = touches one; empty past 5 km | Notes are never search conditions in the services, so without it "parcels beside a marginal strip" could not be searched when the parcel is mostly in a reserve |
| `cons_note` | See below | |

The note holds:
- DOC's Name, Type, Legislation and Section (and purpose), for each land touching the parcel (up to five) with its
  share, or for the nearest land with its distance;
- for a parcel touching a marginal strip, the words "Touches a marginal strip (<name>): land along a river, lake or
  the sea kept for conservation and public access (Conservation Act 1987, Part 4A)";
- "DOC Public Conservation Land (layer last edited <date>), fetched <date>";
- the credit;
- "Indicative boundaries; check with DOC and the title."

**Which land names the parcel when several touch it:** the one covering most of it. When none covers any of it (they
only touch), a marginal strip comes first, then the legend order.

### Wiring
- **Map** (`site/build_map.py`):
  - The layer has its own group, "Conservation land (DOC)": `cons_type` is a category; `cons_dist_m`, `cons_pct` and
    `cons_strip_m` are lin measures.
  - Colours: greens for the land classes, marginal strips in water blue, "None within 5 km" in the neutral slate.
  - The note appears under the class.
  - The file is joined from `LQ_CONSERVATION` and checked like the others: a parcel listed twice stops the build.
  - The credit is in the Sources table and the footer of `site/map.html`.
- **Live check**: `site/check_live.py` compares class, distances (within 0.5 m), share and note with the file.
- **Publish**:
  - `publish_full.sh` places the parcels again after a refetch or a new index, and exports `LQ_CONSERVATION` for the
    build and the live check.
  - `publish_if_changed.sh` has the file in its fingerprint, and `test_conservation.py` is in its gate.
  - `publish_free_if_changed.sh` passes `--conservation … --conservation-if-present`, with the file in its
    fingerprint.
- **Query services**:
  - `prepare_national.py --conservation DIR`. The source is national, so the file must hold every parcel of the index.
  - Provenance key `conservation`, naming DOC with its licence, credit and fetch date.
  - `cons_note` is NOTE_ONLY: filter on `cons_type` or `cons_strip_m`.
  - `about` gives the credit.
  - The host takes `LANDQ_CONSERVATION_DIR` (`start.py`, Dockerfile comment).
  - The free service's `GET /` text names DOC (`server_text.py` and `worker/src/index.js`, the same words).
- **Register**: `SOURCES.md` has a register row `conservation` and six column rows; `service/catalogue.py` maps the
  columns.
- **Fixture**: `pipeline/fixtures/conservation/pcl_westhaven_sample.geojson` is real data. It holds every record
  meeting a 10 km window around Whanganui Inlet: 8 records, all five Types, cut to the window, 69 KB. It is described
  in `pipeline/fixtures/README.md`.
- **Timer and unit copies**: `service/laptop/landquery-conservation-fetch.timer` and `.service`, plus a section in
  `service/laptop/README.md`.
- **Docs**: a design note, `docs/proposals/2026-12-05-conservation-land.md`, and the board (TASKS.md, T-136 layers
  line).

## The timer line
```
OnCalendar=*-*-01 01:00:00 Pacific/Auckland      (Persistent=true; TimeoutStartSec=1h; Nice=10, idle I/O)
```
`systemd-analyze calendar` gives the next run as Fri 2027-01-01 01:00 NZDT. It does not clash with anything:
- tsunami (01:30) and liquefaction (01:45) on the 1st;
- walking on the 2nd at 01:15;
- the 02:20 publish.

The fetch only writes the lands. The next publish places the parcels (about 5–10 min nationally), as with tsunami and
liquefaction.

## How I checked it
**Tests:**
- `pipeline/test_conservation.py`: 20 passed. They cover:
  - fetch fails → last month's kept, stale since the first failure;
  - shrink under half → kept; a changed but valid read → taken;
  - unknown Type → kept, and fails `features_to_lands` loudly;
  - empty read → kept; a first fetch failing → nothing written;
  - ended record dropped; a future start kept and noted;
  - touching (and within 0.8 m) = 0, while 1.5 m → 2 m;
  - overlap share, with two overlapping lands counted once and a 0.4 m sliver → 0%;
  - which land names the parcel; touching-only puts a marginal strip first;
  - cap: 4,999 m kept, 5,001 m → "None within 5 km" with empty distances;
  - cutting outlines into pieces gives the same distances and shares as whole outlines;
  - the note's source, edit date, credit, caveat and "as of";
  - the build writes every parcel in parcel order, from chunks of 2;
  - the build refuses a lands file and record of different fetches;
  - the register rows.

  On the real fixture: all five classes named; a parcel inside Kahurangi = 100%; a parcel beside the Whanganui Inlet
  strip gets distance 0, strip 0, share 0 and the marginal-strip sentence.
- `site/test_site.py`: 48 passed, including the new tests for:
  - the map join and colours;
  - a parcel listed twice stopping the build;
  - the DOC credit in the Sources table and the footer;
  - the publish placing parcels again after a refetch or a new index;
  - the fingerprint and the missing-file case;
  - check_live comparing the new columns: wrong class, a distance 2 m out, a missing value, wrong share and wrong
    note each fail.
- `service/test_service.py`: 63 passed. I changed one existing test, which assumed every NOTE_ONLY column is a hazard
  column. New tests cover:
  - columns served and searchable (`cons_strip_m = 0`), the note refused as a condition, provenance and credits;
  - a file missing an index parcel, a parcel twice, or a refetch since placing, each refused;
  - the CLI, the free publish (fingerprint, skip with a warning) and the host.
- **All other pipeline tests pass**: areas, consents, finish, liquefaction, measures, national, review, tsunami,
  walking, zoning. So do the free service's test_area_worker, test_density and test_deploy.
- `service/free/test_free.py` is not a unit test. It compares against a running `wrangler dev`, needs arguments, and
  fails the same way on the untouched tree.

**Performance:** the full DOC layer (10,953 records through the real fetch path with a stand-in reader) with synthetic
parcels (15–60 m boxes, half within a few km of conservation land, half anywhere in New Zealand's box):

| Run | Time | Peak RAM |
| --- | --- | --- |
| Fixture window (3,600-parcel grid) | under 1 s | — |
| 250,000 parcels | 40 s build (10 s cutting 18,110 pieces) | 1.04 GB |
| **2,470,000 parcels** | **316 s build, 5 min 38 s with the fetch** | **2.99 GB** (time -v: 3.16 GB) |

Real parcels have more points than boxes, so allow **about 5–10 min and under 4 GB** nationally. That is well under
the map build's 10.2 GB. It runs before the map build, not during it.

**Size:** the mean note is about 370 characters. Every parcel has one, so the map's side-panel JSON grows by about
0.9 GB before compression. It compresses well, since most of the text repeats. See "needs lead".

## Commands for the chief of staff: first live fetch and build (on the laptop)
```bash
cd ~/work/projects/land-query && git fetch && git checkout main && git merge --ff-only <this branch merged>
mkdir -p ~/work/projects/land-query-conservation
.venv/bin/python pipeline/test_conservation.py
.venv/bin/python pipeline/conservation.py fetch ~/work/projects/land-query-conservation        # a few minutes; prints counts
cat ~/work/projects/land-query-conservation/lands.json     # expect 10,953 lands, edited 2026-12-04, ended 0
nice .venv/bin/python pipeline/conservation.py build ~/work/projects/land-query-national/index.parquet ~/work/projects/land-query-conservation \
  > ~/work/projects/land-query-conservation/build.log 2>&1   # ~5-10 min; build.json: counts, seconds, peak_gb
# then the timer (copies in service/laptop/):
cp service/laptop/landquery-conservation-fetch.{timer,service} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now landquery-conservation-fetch.timer
```
After that, the next `site/publish_if_changed.sh` picks the file up through its fingerprint, and
`publish_free_if_changed.sh` adds the service columns. Before publishing, compare about 10 parcels against DOC's own
map. This is a network step I could not do. Check a parcel beside a river marginal strip, one inside a national park
and one about 1 km from a reserve.

## Needs lead
- **Two T-136s on the board.** "First paying customer" (Next, line 37) and "The other top-10 layers" (line 43) share
  the ID. I recorded this work on the layers line. Please renumber one.
- **The first live fetch, build, timer install and publish** are above; they need the network and the laptop.
- **Map size.** The note adds about 0.9 GB of side-panel JSON before compression across 2.47M parcels. The file count
  limit (20,000 files) and `DETAIL_MAX` splitting should be watched at the first full build. If it is too much, the
  note could drop the fixed sentences (credit, caveat) on the map only, since the page carries them, and keep them in
  the services. I did not do that, because the brief asked for the credit in the note.
- **DOC tracks**, the other half of the item, were not started.
