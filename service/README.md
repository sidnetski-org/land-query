# Query service

A read-only MCP server over the compiled Kāpiti Coast results (T-36). It answers parcel, area and filter queries, and
serves the five precomputed district queries. Every response gives, for each column, its kind (published, derived or
modelled), meaning, sources, fit-for-parcel flag and licence status. For each source it gives the dataset, URL, licence,
and the sha256 and fetch time of the data each row's block was compiled from. All of this comes from `SOURCES.md` and the
run's `provenance.json`.

## Run it locally

```bash
pip install -r service/requirements.txt
python3 service/fetch_results.py service/results
LANDQ_RESULTS=service/results LANDQ_AUDIENCE=internal python3 service/server.py
```

To use it from Claude Code:

```bash
claude mcp add land-query --env LANDQ_RESULTS=$PWD/service/results --env LANDQ_AUDIENCE=internal -- python3 $PWD/service/server.py
```

## Audience

- **`public`** (the default) serves only columns whose every source has a licence stated on the dataset. Columns that
  rely on a council's portal-wide statement are withheld, and cannot be filtered on, until the councils confirm in
  writing (T-35, D-12).
- **`internal`** serves everything, for the owner. Don't expose it to outside users.

## Tools

| Tool | What it does |
| --- | --- |
| `about` | Dataset, run and commit, audience, licence notes; with the hazard files, `credits`: each council source of the tsunami and liquefaction columns with its licence and credit |
| `columns` | Each column's kind, meaning, sources, fit flag, licence status and whether it is served |
| `parcel` | One parcel by LINZ parcel id or exact appellation; on the national index prepared with the area files (`prepare_national.py INDEX OUT AREAS_DIR`, T-132), each row also has `area`: SA2, town, district and NZDep2023 decile in plain words, with the source and licence. The free service's publish (`service/free/publish_free_if_changed.sh`) and the host (`LANDQ_AREAS_DIR`, `service/host/start.py`) pass the area files when both are there and stop on a half set or files of another index build. The decile is in `parcel` answers only: never a `search` condition or column |
| `search` | Parcels in a bounding box (NZTM2000, at most 20 km across) and/or matching filters; up to 500 rows per call. On the national index prepared with area files that hold the ladder's district and region (T-136), `district` or `region` (one of them): the ladder's exact name or code (Stats NZ 2023, for example "Kāpiti Coast District" or "047"; the meshblock holding the parcel's point decides), alone or with `bbox` and `where`; an unknown name is refused with the closest names. The answer then has `scope`. The four ladder columns are a scope only: never a column, a condition or in the free Worker's files |
| `export` | The matching parcels as CSV (`columns` required, after unit_id, appellation and block_id; `where`, `bbox`, `district`, `region` as in `search`) with a sidecar text: the query, the build, each column's meaning and sources, each source's licence and fetch dates, each credit once, and the notices (information only, not advice; check the district plan and the title; the zoning, hazard, conservation and tracks caveats for the columns chosen). At most 5,000 rows a file (1,000 with more than 20 columns or any note column); `next_offset` gives the next part, up to offset 100,000. Public rules in both audiences: licence-cleared, publicly served columns only; never the decile or the meshblock code, as a column or a condition. The same query gives the same bytes |
| `query` | Q1 to Q5 with their SQL, rows and provenance |

Filters are a list of `{column, op, value}`. The ops are `=`, `!=`, `<`, `<=`, `>`, `>=`, `in`, `is_null`, `not_null` and
`contains`. Overlay columns also take `has_class`, with a class name or `{class, min_pct}`. Column names are checked
against the catalogue and values are passed as parameters, so a query cannot run arbitrary SQL.

Hazards (T-134): prepared with `--tsunami DIR` and `--liquefaction DIR` (`pipeline/tsunami.py`'s and
`pipeline/liquefaction.py`'s folders; the free service's publish passes them from `LQ_TSUNAMI` and `LQ_LIQUEFACTION`,
the host from `LANDQ_TSUNAMI_DIR` and `LANDQ_LIQUEFACTION_DIR`), the national index also serves `tsunami_zone`,
`tsunami_zone_pct`, `liq_class` and `liq_pct`, which are search conditions (`liq_class = "Possible"`, `tsunami_zone`
`in ["Red", "Orange"]`), and the notes `tsunami_zone_note` and `liq_note`, returned with every row but never a
condition (filter on the class). A parcel file that build.json, its fetch record (`zones.json`, `areas.json`) or the
index build does not match stops the preparation: rebuild it with the pipeline step's `build`.

## Export from the command line

```bash
cd service
python -m export RESULTS sites.csv --columns address,zone_class,area_m2,liq_class --district "Kāpiti Coast District" \
  --where '[{"column": "zone_class", "op": "=", "value": "residential"}, {"column": "area_m2", "op": ">=", "value": 800}]'
```

writes `sites.csv` and `sites.csv.txt` (the sidecar) and prints the counts and, for a larger result, the `--offset` of
the next part. A result past 100,000 rows (a whole region, say) is not an export: it is a bulk extract from the national
index, made by the owner from the release, outside the service.

## Tests

```bash
LANDQ_RESULTS=service/results python3 service/test_service.py
```

The district workflow runs these against each new set of results before publishing. It stops if any compiled column is
missing from `SOURCES.md` or from the catalogue in `catalogue.py`.
