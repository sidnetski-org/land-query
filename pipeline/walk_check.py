"""Sanity checks on a fresh walking build (T-135 monthly OpenStreetMap refresh) against the one in use, before
site/walk_refresh.sh swaps it in. Reads only the two walk.json files that pipeline/walking.py writes.

Usage:
  walk_check.py OLD_WALK_JSON NEW_WALK_JSON     # exit 0 and "ok ..." lines if the new build may replace the old;
                                                # exit 1 and one "refused: ..." line per failed check otherwise
Checks (each measure in walking.MEASURES; the counts are those walk.json records):
  - parcels within 10 km of a place (measures[m].parcels_within_limit) and parcels joined to the network
    (parcels_joined) drop by at most PARCEL_DROP (5 %);
  - places per measure (measures[m].places) drop by at most PLACE_DROP (10 %);
  - no walk shorter than the straight line beyond the rounding allowance (shorter_than_straight[m].over_allowed is 0;
    walking.py already stops on this, the check is here so a file that slipped through is never swapped in);
  - every measure of the old build is in the new one, and the new one names its extract and its licence.
A first build (no old walk.json) gets only the checks that need no old file.
"""
import json, os, sys

MEASURES = ["school", "bus_stop", "supermarket", "gp", "park", "coast"]   # as pipeline/walking.py's MEASURES
PARCEL_DROP, PLACE_DROP = 0.05, 0.10


def _drop(old, new, most, what, problems, notes):
    if not old: return
    if new < old * (1 - most):
        problems.append(f"{what} fell from {old:,} to {new:,} ({(old - new) / old:.1%}; at most {most:.0%} allowed)")
    else: notes.append(f"{what}: {old:,} -> {new:,}")


def compare(old, new):
    """old, new: walk.json contents (old may be None). Returns (problems, notes): the build may be swapped in only
    when problems is empty."""
    problems, notes = [], []
    if not new.get("extract"): problems.append("the new build names no extract date")
    if new.get("licence") != "ODbL 1.0": problems.append(f"the new build's licence is {new.get('licence')!r}, not 'ODbL 1.0'")
    nm = new.get("measures") or {}
    for m in MEASURES:
        if m not in nm: problems.append(f"{m}: missing from the new build"); continue
        sts = (new.get("shorter_than_straight") or {}).get(m)
        if nm[m].get("places") and sts is None: problems.append(f"{m}: the new build has no shorter-than-straight check")
        elif sts and sts.get("over_allowed", 0) != 0:
            problems.append(f"{m}: {sts['over_allowed']:,} walks shorter than the straight line beyond the rounding allowance")
    if old:
        _drop(old.get("parcels_joined", 0), new.get("parcels_joined", 0), PARCEL_DROP, "parcels joined to the network", problems, notes)
        for m, om in (old.get("measures") or {}).items():
            if m not in nm:
                if m not in MEASURES: problems.append(f"{m}: in the old build, missing from the new")
                continue
            _drop(om.get("parcels_within_limit", 0), nm[m].get("parcels_within_limit", 0), PARCEL_DROP, f"{m}: parcels within the limit", problems, notes)
            _drop(om.get("places", 0), nm[m].get("places", 0), PLACE_DROP, f"{m}: places", problems, notes)
    return problems, notes


def main(old_path, new_path):
    new = json.load(open(new_path))
    old = json.load(open(old_path)) if os.path.exists(old_path) else None
    problems, notes = compare(old, new)
    print(f"extract {old.get('extract') if old else '(no previous build)'} -> {new.get('extract')}")
    for n in notes: print("ok", n)
    for p in problems: print("refused:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    if len(sys.argv) != 3: print(__doc__); sys.exit(2)
    sys.exit(main(*sys.argv[1:]))
