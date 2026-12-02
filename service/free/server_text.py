"""The MCP instructions text, as service/server.py builds it (kept in step by test_free.py)."""


def instructions(lq):
    prov = ("for each source the address, feature count and fetch time of the data each row's 40 km tile was built from"
            if lq.national else "for each source the sha256 and fetch time of the data each row's block was compiled from")
    return (f"Parcel facts for {lq.council.LABEL}{'' if lq.national else ', New Zealand'}, compiled from {lq.dataset_sources()}. "
            "Every response lists, for each column, its kind (published, derived or modelled), meaning, sources, "
            f"fit-for-parcel flag and licence status, and {prov}. Coordinates are NZTM2000 metres. Start with "
            "`about`, then `columns`. Derived and modelled values are estimates; say so when you pass them on. "
            "Empty values mean unknown, never zero. This free service answers parcel lookups and searches of small areas "
            "(a bbox is required); for country-wide questions use the national index download.")
