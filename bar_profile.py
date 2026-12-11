"""Build the personal Saudi desert profile on OsmAnd's offline car router."""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import urllib.request
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile


UPSTREAM_REV = "16ae3a3ab79659642a40e435a4be3b3ffba71310"
UPSTREAM_URL = (
    "https://raw.githubusercontent.com/osmandapp/OsmAnd-resources/"
    f"{UPSTREAM_REV}/routing/routing.xml"
)
ROUTER_FILE = "bar-saudi.xml"
PROFILE_KEY = "bar_saudi"
PROFILE_NAME = "بر السعودية"

FIRM_SURFACES = ("compacted", "gravel", "fine_gravel", "asphalt", "paved", "concrete")
FIRM_GRADES = ("grade1", "grade2")
FIRM_EVIDENCE = [("surface", value) for value in FIRM_SURFACES] + [
    ("tracktype", value) for value in FIRM_GRADES
]
SOFT_OR_UNSPECIFIED = ("unpaved", "ground", "dirt", "earth", "uncompacted")

RESTRICTED_ACCESS = ("no", "private", "agricultural", "forestry", "emergency", "military", "delivery", "customers")
ACCESS_KEYS = ("access", "vehicle", "motor_vehicle", "motorcar")
HAZARDS = {
    "surface": ("sand", "mud", "grass", "snow", "ice"),
    "tracktype": ("grade4", "grade5"),
    "smoothness": ("very_bad", "horrible", "very_horrible", "impassable"),
    "4wd_only": ("yes", "recommended"),
    "ford": ("yes", "stepping_stones"),
    "highway": ("ford", "path", "footway", "steps", "cycleway", "bridleway", "construction", "proposed"),
    "military": ("yes", "danger_area", "range"),
    "route": ("ferry", "shuttle_train"),
}
BARRIERS = (
    "gate", "lift_gate", "swing_gate", "sliding_gate", "sliding_beam", "chain",
    "bollard", "block", "border_control", "debris", "jersey_barrier", "bus_trap",
)


def selection(tag, value, result):
    return ET.Element("select", {"t": tag, "v": value, "value": str(result)})


def exact_rules(rules, result):
    return [selection(tag, value, result) for tag, values in rules.items() for value in values]


def prepend(parent, rules):
    parent[0:0] = rules


def deny_without_firm_evidence(tag, value):
    rule = ET.Element("if", {"t": tag, "v": value})
    inside = rule
    for evidence_tag, evidence_value in FIRM_EVIDENCE:
        inside = ET.SubElement(inside, "ifnot", {"t": evidence_tag, "v": evidence_value})
    ET.SubElement(inside, "select", {"value": "-1"})
    return rule


def build_routing_xml(source):
    upstream = ET.fromstring(source)
    router = deepcopy(upstream.find("routingProfile[@name='car']"))
    if router is None:
        raise ValueError("Upstream car router is missing")

    result = ET.Element(upstream.tag, {**upstream.attrib, "defaultProfile": PROFILE_KEY})
    result.extend(deepcopy(upstream.findall("attribute")))
    if "heuristicCoefficient" not in {item.get("name") for item in result}:
        ET.SubElement(result, "attribute", {"name": "heuristicCoefficient", "value": "1.0"})
    result.insert(0, ET.Comment(f" Derived from OsmAnd car routing, revision {UPSTREAM_REV}. See LICENSES.md. "))

    router.set("name", PROFILE_KEY)
    router.set("minSpeed", "4.0")
    router.remove(router.find("attribute[@name='derivedProfiles']"))
    for param in ("allow_private", "prefer_unpaved"):
        router.remove(router.find(f"parameter[@id='{param}']"))

    restrictions = {tag: RESTRICTED_ACCESS for tag in ACCESS_KEYS}
    access = router.find("way[@attribute='access']")
    prepend(access, exact_rules({**HAZARDS, **restrictions}, -1) + [
        deny_without_firm_evidence("highway", value) for value in ("track", "road")
    ] + [deny_without_firm_evidence("surface", value) for value in SOFT_OR_UNSPECIFIED])

    obstacle = router.find("point[@attribute='obstacle']")
    prepend(obstacle, exact_rules({**restrictions, "ford": HAZARDS["ford"],
                                  "highway": ("ford",), "locked": ("yes",),
                                  "barrier": BARRIERS}, -1))

    # Keep OsmAnd's usual priority on paved roads and degrade all dirt shortcuts.
    priority = router.find("way[@attribute='priority']")
    assert priority is not None
    prepend(priority, exact_rules({"smoothness": ("bad",)}, 0.4)
            + exact_rules({"surface": ("compacted", "fine_gravel", "gravel"),
                           "tracktype": FIRM_GRADES}, 0.8)
            + exact_rules({"highway": ("track", "road")}, 0.65))
    speed = router.find("way[@attribute='speed']")
    prepend(speed, exact_rules({"surface": ("compacted", "fine_gravel", "gravel"),
                                "highway": ("track", "road"),
                                "tracktype": ("grade2",)}, 25))

    result.append(router)
    ET.indent(result)
    return ET.tostring(result, encoding="utf-8", xml_declaration=True) + b"\n"


def build_package(source, destination):
    destination.mkdir(parents=True, exist_ok=True)
    xml = build_routing_xml(source)
    (destination / ROUTER_FILE).write_bytes(xml)
    profile_file = f"{PROFILE_KEY}.json"
    manifest = {
        "version": 1,
        "items": [
            {"type": "FILE", "subtype": "routing_config", "file": f"/routing/{ROUTER_FILE}"},
            {
                "type": "PROFILE", "file": f"/{profile_file}",
                "appMode": {
                    "stringKey": PROFILE_KEY, "userProfileName": PROFILE_NAME,
                    "parent": "car", "routeService": "OSMAND", "derivedProfile": "default",
                    "routingProfile": f"{ROUTER_FILE}/{PROFILE_KEY}",
                    "iconName": "ic_action_car_dark",
                },
            },
        ],
    }
    with ZipFile(destination / "Bar-Saudi.osf", "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("items.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        archive.writestr(f"routing/{ROUTER_FILE}", xml)
        archive.writestr(profile_file, '{"voice_provider":"ar-tts"}\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--routing-source", type=Path, help="Local copy of the pinned upstream routing XML")
    parser.add_argument("--output", type=Path, default=Path("dist"))
    args = parser.parse_args()
    if args.routing_source:
        source = args.routing_source.read_bytes()
    else:
        with urllib.request.urlopen(UPSTREAM_URL, timeout=30) as response:
            source = response.read()
    build_package(source, args.output)


if __name__ == "__main__":
    main()
