"""Create an isolated road graph for checking access rules in a generated OBF."""

from pathlib import Path
import sys
import xml.etree.ElementTree as ET


CASES = {
    "firm": {"surface": "compacted", "tracktype": "grade2"},
    "sand": {"surface": "sand", "tracktype": "grade2", "motor_vehicle": "yes"},
    "unknown": {"motor_vehicle": "yes"},
    "private": {"surface": "compacted", "access": "private", "motor_vehicle": "yes"},
    "ford": {"surface": "gravel", "ford": "yes"},
    "4wd": {"surface": "compacted", "4wd_only": "yes"},
    "gate": {"surface": "compacted"},
}


def create(path):
    root = ET.Element("osm", {"version": "0.6", "generator": "bar-routing-qa"})
    for index, case in enumerate(CASES):
        for step, lon in enumerate((46.0, 46.01, 46.07, 46.13, 46.14)):
            node = ET.SubElement(root, "node", {"id": str(100 * index + step + 1),
                                                "lat": str(24 + index * 0.3), "lon": str(lon)})
            if case == "gate" and step == 2:
                ET.SubElement(node, "tag", {"k": "barrier", "v": "gate"})
    for index, tags in enumerate(CASES.values()):
        for offset, (nodes, road_tags) in enumerate((
            ((1, 2), {"highway": "residential", "surface": "asphalt"}),
            ((2, 3, 4), {"highway": "track", **tags}),
            ((4, 5), {"highway": "residential", "surface": "asphalt"}),
        )):
            way = ET.SubElement(root, "way", {"id": str(10 * index + offset + 1)})
            for node in nodes:
                ET.SubElement(way, "nd", {"ref": str(index * 100 + node)})
            for key, value in road_tags.items():
                ET.SubElement(way, "tag", {"k": key, "v": value})
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    create(Path(sys.argv[1]))
