"""Keep tracks visible while disabling car routing on rejected tracks in a private map extract."""

import argparse
from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

import osmium

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bar_profile import (
    ACCESS_KEYS, BARRIERS, FIRM_EVIDENCE, HAZARDS, RESTRICTED_ACCESS, SOFT_OR_UNSPECIFIED,
)


def exclusion(tags, is_node):
    if is_node:
        if tags.get("barrier") in BARRIERS or tags.get("locked") == "yes":
            return "barrier"
        if tags.get("ford") in HAZARDS["ford"] or tags.get("highway") == "ford":
            return "ford"
        return None

    if not tags.get("highway") and tags.get("route") not in HAZARDS["route"]:
        return None
    if any(tags.get(key) in RESTRICTED_ACCESS for key in ACCESS_KEYS):
        return "restricted"
    if any(tags.get(key) in values for key, values in HAZARDS.items()):
        return "hazard_or_non_drivable"
    needs_firm_surface = tags.get("highway") in ("track", "road") or tags.get("surface") in SOFT_OR_UNSPECIFIED
    if needs_firm_surface and not any(tags.get(key) == value for key, value in FIRM_EVIDENCE):
        return "unverified_surface"
    return None


def write_map(source, output):
    if output.exists():
        raise FileExistsError(f"Choose a new output file: {output}")
    if not output.name.endswith(".osm.pbf"):
        raise ValueError("Output name must end in .osm.pbf")

    counts = Counter()
    with TemporaryDirectory(dir=output.parent) as temporary:
        staged = Path(temporary) / output.name
        with osmium.SimpleWriter(staged) as writer:
            for obj in osmium.FileProcessor(source):
                if isinstance(obj, (osmium.osm.Way, osmium.osm.Node)):
                    reason = exclusion(obj.tags, isinstance(obj, osmium.osm.Node))
                    if reason:
                        counts[reason] += 1
                        tags = dict(obj.tags)
                        # Other access modes and feature geometry remain available in the map.
                        for key in (*ACCESS_KEYS, "motorcar:forward", "motorcar:backward"):
                            tags.pop(f"{key}:conditional", None)
                        tags["motorcar"] = "no"
                        obj = obj.replace(tags=tags)
                writer.add(obj)
        staged.rename(output)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Local OSM extract for the region you want in the app")
    parser.add_argument("output", type=Path, help="New .osm.pbf file for a CoMaps map-generation input")
    args = parser.parse_args()
    print(json.dumps(write_map(args.source, args.output), indent=2))
