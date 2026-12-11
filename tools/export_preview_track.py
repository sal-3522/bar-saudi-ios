"""Export a mapped dirt-road sample with start and end markers for CoMaps import."""

import argparse
from pathlib import Path
import xml.etree.ElementTree as ET

import osmium

from prepare_map_data import exclusion


def write_preview(input_path, output_path, way_id):
    objects = osmium.FileProcessor(input_path, osmium.osm.NODE | osmium.osm.WAY).with_locations()
    for obj in objects:
        if isinstance(obj, osmium.osm.Way) and obj.id == way_id:
            if obj.tags.get("highway") != "track" or exclusion(obj.tags, is_node=False):
                raise ValueError(f"Way {way_id} does not pass the mapped-track filter")
            points = [(node.lat, node.lon) for node in obj.nodes]
            break
    else:
        raise ValueError(f"Way {way_id} was not found in the extract")
    if len(points) < 2:
        raise ValueError(f"Way {way_id} is missing its geometry")

    root = ET.Element("gpx", {"version": "1.1", "creator": "Bar Saudi", "xmlns": "http://www.topografix.com/GPX/1/1"})
    metadata = ET.SubElement(root, "metadata")
    ET.SubElement(metadata, "name").text = "بر السعودية — عيّنة للمعاينة"
    ET.SubElement(metadata, "desc").text = "© OpenStreetMap contributors. معاينة من الخريطة. لم يُتحقق من حالة الطريق ميدانيًا."
    attribution = ET.SubElement(metadata, "link", {"href": "https://www.openstreetmap.org/copyright"})
    ET.SubElement(attribution, "text").text = "OpenStreetMap contributors"
    for point, label in ((points[0], "بداية العينة"), (points[-1], "نهاية العينة")):
        marker = ET.SubElement(root, "wpt", {"lat": str(point[0]), "lon": str(point[1])})
        ET.SubElement(marker, "name").text = label
    track = ET.SubElement(root, "trk")
    ET.SubElement(track, "name").text = "ردمية للمعاينة — بر السعودية"
    segment = ET.SubElement(track, "trkseg")
    for lat, lon in points:
        ET.SubElement(segment, "trkpt", {"lat": str(lat), "lon": str(lon)})
    ET.indent(root)
    with output_path.open("xb") as output:
        ET.ElementTree(root).write(output, encoding="utf-8", xml_declaration=True)
    print(f"Way {way_id}: exported {len(points)} map points")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("extract", type=Path)
    parser.add_argument("way_id", type=int)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write_preview(args.extract, args.output, args.way_id)
