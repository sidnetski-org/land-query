# REPORT: DOC tracks per parcel (T-139, the tracks half of "conservation land and tracks") (worker session, 5 Dec 2026)

Branch `worker/20261205-0919`. The goal: add DOC tracks beside the live conservation land layer, built the same way:
- a monthly fetch with keep_last;
- a join file;
- a short map note and a group note;
- the query services, check_live and publish fingerprints;
- tests.

No network was used. Nothing was fetched, published, deployed or installed. The layer was read only from the chief of
staff's copy, `/home/worker/data/tracks-2026-12-05.geojson`. The conservation land columns are unchanged.

## What was built
**`pipeline/tracks.py`** (new; 21 tests in `pipeline/test_tracks.py`; a real 10 km fixture at Punakaiki, 13 tracks of
six types, in `pipeline/fixtures/tracks/`). It has its own folder, join file and `build.json`. `prepare_national.py`
and the map read a fixed `build.json` beside each join file, and a separate folder means a bad tracks read can never
hold back conservation land.

**`fetch OUT`** reads DOC_Tracks_Open_Data FeatureServer/0 (outSR 2193, maxAllowableOffset 1) into `tracks.parquet`
and `tracks.json`. Last month's is kept, marked stale with "as of", when the read:
- fails;
- is not a polyline layer;
- has an item record whose `licenseInfo` no longer says "Creative Commons Attribution 4.0 International" (the licence
  is checked in the item, not the layer description);
- has an item titled "deprecated";
- reads empty;
- has an unknown SubObjectType, SubObjectTypeKey or ObjectType, a missing field, or a non-line shape;
- shrinks under half by count or by total length.

A first fetch that fails writes nothing.

**`build INDEX OUT`** places every parcel and writes `parcel_tracks.parquet` and `build.json` (counts, the tracks
record, index build, sha256, the fetch used).

**Columns.**

| Column | Meaning |
| --- | --- |
| `track_type` | DOC's type as a class |
| `track_dist_m` | Straight-line distance, never a walking distance: 0 where a track crosses the parcel or is within 3 m; empty past 5 km, with `track_type` "None within 5 km" |
| `track_name` | DOC's asset name, kept as written (often abbreviated) |
| `track_note` | The services' note: track(s), DOC type and asset id (FlocID), distance; layer edit date, "acquired from DOC on <date>; it may now be out of date", the credit, "DOC's asset record, not track status: check doc.govt.nz before going" |
| `track_note_map` | The map's short note: "Name (class), N m" or "Name (class), at the parcel" (up to 3, "and N more") |

**Classes: my decisions.**
- **"Short Walk (disabled)"** becomes "Short walk, easy access (wheelchair)". DOC's own web category says "Easy access
  (wheelchair)", and the words "disabled", "closed" and "open" appear in no class or caveat (a test checks this).
- **Pavement (10)** is left out and counted. These are paved paths at visitor centres and villages ("School Path",
  "DOC Admin Path", "YHA Path"); naming one as the nearest DOC track would mislead.
- **Cycle Track (9)** is kept. These are visitor tracks for bikes (Old Coach Road sections, Hokonui MTB).
- **Empty type (4)** takes the type its SubObjectTypeKey names. All 4 have a key (they become 2 walking, 1 tramping, 1
  easy tramping). A record with neither type nor key would be left out and counted.
- **Order.** The eight classes fill the map shader's 8 colours, so "None within 5 km" is drawn as no value, with its
  own legend words. The order (easiest first, then cycle) also breaks ties.

**Wired in like conservation land:**
- **Query services.** `prepare_national.py --tracks DIR [--tracks-if-present]`, national: the file must hold every
  index parcel, and a stale or mismatched file is refused. `track_note` is note-only. The provenance key `tracks` names
  DOC with its licence, credit and acquisition date; `about`, the credits and the dataset list name DOC tracks.
  Register rows are in SOURCES.md and the catalogue.
- **Host and free service.** The host reads `LANDQ_TRACKS_DIR` (Dockerfile note). The free publish passes the folder
  and fingerprints it. The terms text in `server_text.py` and the Worker says DOC tracks.
- **Map.** A group "DOC tracks" sits straight after "Conservation land (DOC)", with `track_type` and `track_dist_m`
  and the short note under the class.
  - Once on the page: the fixed sentences (DOC's edit date, the acquisition date, "it may now be out of date", the
    credit, the caveat, "straight lines, not walking distances; names are DOC's asset names"). They reach `meta.json`
    `group_notes` from `build.json`.
  - The Sources table and footer carry the credit with "may now be out of date".
  - `map.js` is unchanged; it already shows group notes.
- **Live check.** `check_live.py` compares each sample parcel's class, distance (to the metre) and short note with
  `LQ_TRACKS`'s file, and the group note with `build.json`.
- **Publish.** `publish_full.sh` places parcels again after a refetch or a new index, and exports `LQ_TRACKS` for the
  build and the live check. `publish_if_changed.sh` fingerprints the file and runs `test_tracks.py` in its gate.
- **Timer.** `service/laptop/landquery-tracks-fetch.{service,timer}` runs on the 1st at 01:10 NZ; the laptop README
  is updated.
- **Docs.** Design note: `docs/proposals/2026-12-05-doc-tracks.md`. The TASKS.md T-139 line is updated.

## Findings in the data (for the lead)
- **USER_STATUS.** The layer **does** have a status-like field: CharName2 USER_STATUS, CharValue2 OPEN 3,129 /
  CLSD 131 / INIT 7 / REMD 2. Also SYSTEM_STATUS (CharValue15) INAC 5. The very first record ("T3: Coppermine Track")
  reads CLSD. Its meaning for visitors is undocumented, so it is **not used**, and nothing says open or closed. If
  CLSD means closed or decommissioned, those 131 tracks may still be named as a parcel's nearest. That is a decision
  for the lead or owner (see "Needs lead").
- **Accuracy.** Every line's DataCaptureAccuracyStr is "Automatically generated by script (default geometry)".
- **Type and key disagree** on 4 records, so SubObjectType comes first and the key is used only where the type is
  empty.

## Measured (national stand-in)
The full DOC Tracks copy went through the real fetch path, with a stand-in reader (0.2 s, 3,259 tracks: 10 Pavement
left out, 4 typed from their key). The parcels were synthetic, 15-60 m boxes in shuffled id order: half within 3 km of
a track, half anywhere in New Zealand's box. Real parcels have more points than boxes, so allow up to twice the time.

| Parcels | `tracks.py build` (wall) | Peak RSS | Join file |
| --- | --- | --- | --- |
| 250,000 | 10 s | 0.72 GB | 7 MB |
| 2,470,000 | 93 s | 3.85 GB | 63 MB |

Side panel, as JSON (UTF-8, quotes and commas), on the 2.47M run:

| Column | Size |
| --- | --- |
| `track_type` | 43 MB |
| `track_dist_m` | 14 MB |
| `track_note_map` | 77 MB (27 characters mean; 50 where there is one) |
| **Total** | **about 0.13 GB**, about +8% on the 1.7 GB side panel |
| The full `track_note` instead (360 characters mean) | 0.9 GB, which is why the map takes the short note |

Counts on the 2.47M run:
- 46% none within 5 km;
- 23,052 parcels with a track at the parcel;
- 656,485 within 1 km.

Real parcels sit closer to tracks than the "anywhere" half, so expect more notes and up to about 0.2 GB. Peak memory
(3.85 GB) is comparable to conservation land's (2.3-3.0 GB). It comes from holding all parcels' columns before the
sort, as conservation.py does.

## How it was checked
Each suite was run with `/usr/local/lib/claude-worker/venv-landquery/bin/python`. All passed, none skipped:

| Suite | Result |
| --- | --- |
| Every pipeline test file | 13 files: test_areas 9, test_area_stats 13, test_consents 32, test_conservation 21, test_finish 3, test_liquefaction 38, test_measures 5, test_national 46, test_review 55, test_tracks 21 (new), test_tsunami 22, test_walking 5, test_zoning 5 |
| `site/test_site.py` | 63 ok (6 new tracks tests) |
| `site/test_popup.py` | all ok |
| `service/test_service.py` | 70 ok (3 new) |
| `service/free/test_area_worker.py` | 7 ok |

The new tests cover the lead's list:
- keep-last: failure, unknown type, licence moved or missing (a stand-in server whose item lacks licenseInfo, with the
  licence only in the layer description), empty, shrink by count and by length;
- the deprecated item;
- unknown type, key and ObjectType;
- the 5 km cap;
- touching (3 m) and crossing;
- tie order;
- pieces equal to the whole line;
- determinism (shuffled input gives identical columns);
- the build in order;
- the services' refusal of stale files;
- the free publish fingerprint;
- the host;
- check_live (values and the group note);
- the credit once on the page and the publish rebuild condition.

One existing test was loosened. A site test pinned the exact source text of the join line, which now ends with the
tracks join. It now checks the parts, as was done for liquefaction when conservation land was added.

## First fetch and build (exact commands, on the laptop)
```
cd ~/work/projects/land-query
.venv/bin/python pipeline/tracks.py fetch ~/work/projects/land-query-tracks
.venv/bin/python pipeline/tracks.py build ~/work/projects/land-query-national/index.parquet ~/work/projects/land-query-tracks
```
(`~/work/projects/land-query-national` is `publish_full.sh`'s default `$NAT`; after the fetch, the next
`site/publish_full.sh` runs the build by itself.) Then install the timer:
```
cp service/laptop/landquery-tracks-fetch.{service,timer} ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now landquery-tracks-fetch.timer
```

## Needs lead
- **Network and laptop.** The first live fetch (network) and build, the timer install, then a publish. Check a few
  parcels against DOC's own map at that time.
- **USER_STATUS.** Decide whether CLSD (131) and SYSTEM_STATUS INAC (5) records should be left out or said so; this
  needs DOC's meaning, which I did not seek (no contact, no web).
- **Merge and deploy.** Merging this branch, and deploying the free service and the host with `--tracks` /
  `LANDQ_TRACKS_DIR`.
