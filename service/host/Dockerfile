# The query service over HTTP (T-26), on the newest published national index. Build from the repository root:
#   docker build -f service/host/Dockerfile -t land-query .
#   docker run -p 8000:8000 -e LANDQ_ALLOWED_HOSTS=your.host.name land-query
# At start it fetches the newest national-* release (public, no key), prepares it for the service and serves MCP at
# /mcp (stateless, JSON), with /health for the host's checks. Give it 2 GB of memory: preparing the index peaks at
# about 1.4 GB, and serving takes about 1.1 GB at most (DuckDB is capped at 1 GB).
# To serve the area columns (T-132), mount pipeline/areas.py's output for that index and name it:
#   -v /path/to/areas/out:/data/areas:ro -e LANDQ_AREAS_DIR=/data/areas
# (with pipeline/area_stats.py's files in that folder, parcels' `area` also has the SA2's jobs and new dwellings, T-139)
# and the tsunami and liquefaction columns (T-134), pipeline/tsunami.py's and pipeline/liquefaction.py's folders for it:
#   -v /path/to/land-query-tsunami:/data/tsunami:ro -e LANDQ_TSUNAMI_DIR=/data/tsunami
#   -v /path/to/land-query-liquefaction:/data/liquefaction:ro -e LANDQ_LIQUEFACTION_DIR=/data/liquefaction
# and the conservation land columns (T-139), pipeline/conservation.py's folder for it:
#   -v /path/to/land-query-conservation:/data/conservation:ro -e LANDQ_CONSERVATION_DIR=/data/conservation
# and DOC's tracks (T-139), pipeline/tracks.py's folder:
#   -v /path/to/land-query-tracks:/data/tracks:ro -e LANDQ_TRACKS_DIR=/data/tracks
FROM python:3.12-slim
RUN pip install --no-cache-dir "mcp==2.3.0" duckdb pandas pyarrow shapely requests uvicorn
WORKDIR /app
COPY SOURCES.md /app/SOURCES.md
COPY pipeline/councils /app/pipeline/councils
COPY pipeline/provenance.py /app/pipeline/provenance.py
# prepare_national.py checks the area files with pipeline/areas.py (check_files)
COPY pipeline/areas.py /app/pipeline/areas.py
# ... and the area stats (T-139: jobs, new dwellings consented by SA2) with pipeline/area_stats.py, when the areas
# folder holds them (area_stats.parquet, area_stats.json)
COPY pipeline/area_stats.py /app/pipeline/area_stats.py
COPY service /app/service
ENV LANDQ_TRANSPORT=http LANDQ_HOST=0.0.0.0 LANDQ_AUDIENCE=public LANDQ_RESULTS=/data/results PORT=8000 LANDQ_RATE=60
EXPOSE 8000
CMD ["python3", "/app/service/host/start.py"]
