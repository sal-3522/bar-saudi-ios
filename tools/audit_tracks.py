"""Measure OSM track tagging in sample boxes; find segments for offline router QA."""

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

import osmium

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bar_profile import ACCESS_KEYS, FIRM_EVIDENCE, HAZARDS, RESTRICTED_ACCESS


# Deliberately bounded samples, not estimates for the entire country.
AREAS = {
    "Riyadh west": (24.15, 45.50, 25.05, 46.40),
    "Riyadh north / Thumamah": (25.05, 46.40, 25.60, 46.95),
    "Al Qassim": (25.75, 43.40, 26.65, 44.55),
    "Hail": (27.30, 40.90, 28.00, 41.75),
    "Eastern Province": (25.05, 48.70, 26.10, 49.65),
}


def audit(path):
    stats = {area: Counter() for area in AREAS}
    samples = {area: {} for area in AREAS}
    ways = osmium.FileProcessor(path, osmium.osm.NODE | osmium.osm.WAY).with_locations().with_filter(
        osmium.filter.TagFilter(("highway", "track"))
    )
    for way in ways:
        if not isinstance(way, osmium.osm.Way):
            continue
        if len(way.nodes) < 2 or not way.nodes[0].location.valid() or not way.nodes[-1].location.valid():
            continue
        start, end = way.nodes[0], way.nodes[-1]
        area = next((name for name, (s, w, n, e) in AREAS.items()
                     if s <= start.lat <= n and w <= start.lon <= e), None)
        if area is None:
            continue
        tags = way.tags
        result = "unknown_or_other_surface"
        if any(tags.get(key) in values for key, values in HAZARDS.items()) or any(
            tags.get(key) in RESTRICTED_ACCESS for key in ACCESS_KEYS
        ):
            result = "explicit_exclusion"
        elif any(tags.get(key) == value for key, value in FIRM_EVIDENCE):
            result = "firm_surface_or_grade"
        stats[area][result] += 1
        if tags.get("surface") is None and tags.get("tracktype") is None:
            stats[area]["missing_both_surface_and_grade"] += 1
        score = (start.lat - end.lat) ** 2 + (start.lon - end.lon) ** 2
        if result != "unknown_or_other_surface" and score > samples[area].get(result, {}).get("score", 0):
            samples[area][result] = {
                "osm_way": way.id, "start": [start.lat, start.lon], "end": [end.lat, end.lon],
                "score": score, "tags": dict(tags),
            }
    return {area: {"counts": stats[area], "samples": samples[area]} for area in AREAS}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pbf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(audit(args.pbf), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
