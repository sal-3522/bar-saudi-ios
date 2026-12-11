"""Build local OsmAnd favorites from the 13 public Desert Maps KML exports."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile


SOURCE = "https://sites.google.com/view/desertmaps/home"
REGIONS = {
    "الرياض": "1zDvUx5fza1RvGTDpoDrx2YeMRrmvbNKe",
    "القصيم": "1uife5mhtb6LyfjWfsSSEk6wuq-R1Nkcq",
    "مكة المكرمة": "1RAERgQNPG6IWwKkK3svbmQNOh8moerCW",
    "حائل": "18fBeGiAoVbLTGNcJoXR2NQUpuaInXepi",
    "الحدود الشمالية": "1Ca79X7Y82zn1FWqZlJlgtxaCc4VSD1_X",
    "المدينة المنورة": "1nB9BEpJwKrBUpNZl0r81Nw8dbLfQhUiw",
    "عسير": "1Ph5YSXGpngGB61eOnlD-5u0LdtBsQN-N",
    "الباحة": "1_Mwi6VATi5tWg-UoFsxnVEjdSbiHXNnU",
    "تبوك": "1ex2Fz9YoPgxm5W0WiEJ7GU6HYDhSnVdJ",
    "الجوف": "1HqaIi2Hp02lQelti20ago_cgtA7fMUcs",
    "نجران": "1WsNswtQtjCouYxJC_7RsdIvwoM_5K30C",
    "الشرقية": "1SPQZ7GkcngMUjwMhYqrw-ANgddZrY7y6",
    "جازان": "12vYaqBx9aijU5r-cIR7NUwNv-xAHafaw",
}
KML = "http://www.opengis.net/kml/2.2"
NS = {"k": KML}
MAX_EXPORT = 16 * 1024 * 1024


@dataclass(frozen=True)
class Point:
    name: str
    layer: str
    lat: float
    lon: float


def parse_export(contents):
    root = ET.fromstring(contents)
    if root.tag != f"{{{KML}}}kml":
        raise ValueError("The export is not KML")
    counts = Counter()
    points = {}

    def visit(container, layer=""):
        for feature in container:
            if feature.tag in (f"{{{KML}}}Folder", f"{{{KML}}}Document"):
                folder = feature.findtext("k:name", default="", namespaces=NS).strip()
                visit(feature, folder if feature.tag.endswith("}Folder") else layer)
            elif feature.tag == f"{{{KML}}}Placemark":
                coords = feature.findtext("k:Point/k:coordinates", namespaces=NS)
                if not coords:
                    counts["other_geometry"] += 1
                    continue
                name = " ".join(feature.findtext("k:name", default="", namespaces=NS).split())
                try:
                    lon, lat, *_ = map(float, coords.strip().split(","))
                except ValueError as error:
                    raise ValueError(f"Invalid coordinates in placemark {name!r}") from error
                if not -90 <= lat <= 90 or not -180 <= lon <= 180:
                    raise ValueError(f"Out-of-range coordinates in placemark {name!r}")
                if not name:
                    counts["unnamed"] += 1
                    continue
                key = (name, round(lat, 6), round(lon, 6))
                if key in points:
                    counts["duplicates"] += 1
                    continue
                points[key] = Point(name, layer, lat, lon)

    visit(root)
    if not points:
        raise ValueError("No named point locations in the export")
    counts["saved"] = len(points)
    return list(points.values()), dict(counts)


def read_export(directory, map_id, download):
    path = directory / f"{map_id}.kml"
    if not download:
        return parse_export(path.read_bytes())
    query = urllib.parse.urlencode({"mid": map_id, "forcekml": 1})
    with urllib.request.urlopen(f"https://www.google.com/maps/d/kml?{query}", timeout=40) as response:
        contents = response.read(MAX_EXPORT + 1)
    if len(contents) > MAX_EXPORT:
        raise ValueError(f"Export exceeds the size limit for {map_id}")
    parsed = parse_export(contents)
    path.write_bytes(contents)
    return parsed


def favorites_gpx(region, map_id, points):
    group = f"بر {region}"
    root = ET.Element("gpx", {
        "version": "1.1", "creator": "Bar Saudi",
        "xmlns": "http://www.topografix.com/GPX/1/1", "xmlns:osmand": "https://osmand.net",
    })
    metadata = ET.SubElement(root, "metadata")
    ET.SubElement(metadata, "name").text = group
    ET.SubElement(metadata, "desc").text = "دبابيس الخرائط البرّية، جميع الحقوق محفوظة لتطبيق الخرائط السياحية © 2022."
    link = ET.SubElement(metadata, "link", {"href": f"https://www.google.com/maps/d/viewer?mid={map_id}"})
    ET.SubElement(link, "text").text = "خريطة المنطقة الأصلية"
    for point in points:
        marker = ET.SubElement(root, "wpt", {"lat": str(point.lat), "lon": str(point.lon)})
        ET.SubElement(marker, "name").text = point.name
        ET.SubElement(marker, "desc").text = f"{point.layer} • الخرائط البرّية، {region}"
        ET.SubElement(marker, "type").text = group
        ET.SubElement(ET.SubElement(marker, "extensions"), "osmand:hidden").text = "true"
    groups = ET.SubElement(ET.SubElement(root, "extensions"), "osmand:points_groups")
    ET.SubElement(groups, "osmand:group", {"name": group, "hidden": "true"})
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def build(source, destination, download):
    source.mkdir(parents=True, exist_ok=True)
    destination.mkdir(parents=True, exist_ok=True)
    entries = {}
    manifest = []
    report = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {r: pool.submit(read_export, source, mid, download) for r, mid in REGIONS.items()}
        for region, job in jobs.items():
            try:
                points, counts = job.result()
            except (OSError, ValueError, ET.ParseError) as error:
                raise ValueError(f"Could not load region {region}: {error}") from error
            filename = f"favorites-بر {region}.gpx"
            entries[filename] = favorites_gpx(region, REGIONS[region], points)
            # OsmAnd's settings manifest uses the British spelling on iOS.
            manifest.append({"type": "FAVOURITES", "file": filename})
            report[region] = {"map_id": REGIONS[region], **counts}

    archive_path = destination / "Bar-Saudi-Places-v2.osf"
    with NamedTemporaryFile(dir=destination, suffix=".osf.tmp", delete=False) as temp:
        temporary = Path(temp.name)
        with ZipFile(temp, "w", compression=ZIP_DEFLATED) as zip_file:
            zip_file.writestr("items.json", json.dumps({"version": 1, "items": manifest}, ensure_ascii=False))
            for filename, data in entries.items():
                zip_file.writestr(filename, data)
    temporary.replace(archive_path)
    summary = {"source": SOURCE, "regions": report}
    (destination / "Bar-Saudi-Places.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(entries)} regions, {sum(values['saved'] for values in report.values()):,} saved locations")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Directory of KML exports")
    parser.add_argument("--download", action="store_true", help="Refresh the public KML exports first")
    parser.add_argument("--output", type=Path, default=Path("dist"))
    args = parser.parse_args()
    build(args.source, args.output, args.download)
