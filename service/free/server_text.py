"""The MCP instructions text, as service/server.py builds it (kept in step by test_free.py), and HOME, what GET / answers
in both services (the free Worker keeps the same text in index.js; test_area_worker.py checks they are the same)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from landquery import TERMS_URL

HOME = f"""land-query: New Zealand land parcel facts from public data, as an MCP server (streamable HTTP, JSON) at /mcp.
Tools: about, columns, parcel, search. The about tool lists every source, its licence and the credit it asks for.

Notice: information only, not advice. Derived and modelled values are estimates from public data; check against the
sources (and with the council) before relying on them. Provided as is, without warranty of any kind.
Terms of use: {TERMS_URL}
Contains LINZ data (CC BY 4.0), Stats NZ data (CC BY 4.0), the NZDep2023 index (Otago, CC BY 4.0), and council
zoning, hazard, tsunami zone and liquefaction data (CC BY 4.0; Wairarapa's tsunami zones CC BY 3.0 NZ; each credit in
about); DOC public conservation land and DOC tracks (CC BY 4.0, Department of Conservation); OpenStreetMap-derived
walking distances under the ODbL.
Contact and source code: https://github.com/sidnetski-org/land-query (issues).
"""


def instructions(lq):
    prov = ("for each source the address, feature count and fetch time of the data each row's 40 km tile was built from"
            if lq.national else "for each source the sha256 and fetch time of the data each row's block was compiled from")
    return (f"Parcel facts for {lq.council.LABEL}{'' if lq.national else ', New Zealand'}, compiled from {lq.dataset_sources()}. "
            "Every response lists, for each column, its kind (published, derived or modelled), meaning, sources, "
            f"fit-for-parcel flag and licence status, and {prov}. Coordinates are NZTM2000 metres. Start with "
            "`about`, then `columns`. Derived and modelled values are estimates; say so when you pass them on. "
            "Empty values mean unknown, never zero. This free service answers parcel lookups and searches of small areas "
            "(a bbox is required); for country-wide questions use the national index download.")
