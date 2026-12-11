"""Package the Saudi offline map, Desert Maps favorites, and one visible track layer."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
import xml.etree.ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from build_desert_places import NS, REGIONS, SOURCE, favorites_gpx, parse_export
from build_offroad_map import GPX, SKIP, TRACK_COLOR, add_link, coordinate_pair, map_url


MAP_FILE = "Saudi-arabia_asia.obf"
TRACK_FILE = "tracks/Saudi Desert Roads.gpx"


def desert_roads(contents):
    seen = set()
    root = ET.fromstring(contents)
    for folder in root.findall(".//k:Folder", NS):
        if folder.findtext("k:name", default="", namespaces=NS).strip() != "طرق صحراوية":
            continue
        for feature in folder.findall("k:Placemark", NS):
            name = " ".join(feature.findtext("k:name", default="", namespaces=NS).split())
            if SKIP.search(name):
                continue
            segments = []
            for coordinates in feature.findall(".//k:LineString/k:coordinates", NS):
                points = tuple(
                    coordinate_pair(token) for token in (coordinates.text or "").split()
                )
                if len(set(points)) < 2:
                    continue
                key = min(points, points[::-1])
                if key not in seen:
                    seen.add(key)
                    segments.append(points)
            if segments:
                yield name, segments


def add_road(root, region, name, segments):
    track = ET.SubElement(root, "trk")
    ET.SubElement(track, "name").text = f"{name or 'طريق صحراوي'} • {region}"
    add_link(track, map_url(region), "خريطة المنطقة الأصلية")
    for points in segments:
        segment = ET.SubElement(track, "trkseg")
        for lat, lon in points:
            ET.SubElement(segment, "trkpt", {"lat": str(lat), "lon": str(lon)})


def build(cache, base_map, output):
    gpx = ET.Element("gpx", {
        "xmlns": GPX, "xmlns:osmand": "https://osmand.net", "version": "1.1",
        "creator": "Bar Saudi",
    })
    metadata = ET.SubElement(gpx, "metadata")
    ET.SubElement(metadata, "name").text = "Saudi Desert Roads"
    ET.SubElement(metadata, "desc").text = (
        "مسارات مصنّفة ضمن الطرق الصحراوية في الخرائط البرّية. "
        "سطح كل مسار وحالته وإتاحة المرور غير متحققة ميدانيًا. "
        "جميع الحقوق محفوظة لتطبيق الخرائط السياحية © 2022."
    )
    add_link(metadata, SOURCE, "الخرائط البرّية الأصلية")
    appearance = {
        "color": TRACK_COLOR, "width": "bold", "show_arrows": False,
        "show_start_finish": False, "is_join_segments": False,
    }
    entries = {}
    manifest = [
        {"type": "FILE", "subtype": "obf_map", "file": MAP_FILE},
        {"type": "GPX", "subtype": "gpx", "file": TRACK_FILE, **appearance, "color": f"#FF{TRACK_COLOR[1:]}"},
    ]
    places = roads = segments = gravel = 0
    for number, (region, map_id) in enumerate(REGIONS.items(), 1):
        contents = (cache / f"{map_id}.kml").read_bytes()
        points, counts = parse_export(contents)
        places += counts["saved"]
        # Give the archive reader portable paths and keep Arabic group names in GPX.
        filename = f"favorites-{number:02}.gpx"
        entries[filename] = favorites_gpx(region, map_id, points)
        manifest.append({"type": "FAVOURITES", "file": filename})
        for name, parts in desert_roads(contents):
            add_road(gpx, region, name, parts)
            roads += 1
            segments += len(parts)
            gravel += "ردمية" in name

    extensions = ET.SubElement(gpx, "extensions")
    for key, value in appearance.items():
        extension = ET.SubElement(extensions, f"osmand:{key}")
        extension.text = str(value).lower() if isinstance(value, bool) else value
    entries[TRACK_FILE] = ET.tostring(gpx, encoding="utf-8", xml_declaration=True)

    with NamedTemporaryFile(dir=output.parent, suffix=".tmp", delete=False) as temp:
        staging = Path(temp.name)
    try:
        with ZipFile(staging, "w", compression=ZIP_DEFLATED, compresslevel=4) as archive:
            archive.writestr("items.json", json.dumps({"version": 1, "items": manifest}, ensure_ascii=False))
            archive.write(base_map, MAP_FILE)
            for filename, data in entries.items():
                archive.writestr(filename, data)

        with ZipFile(staging) as archive, base_map.open("rb") as original, archive.open(MAP_FILE) as packed:
            if archive.testzip() is not None or file_digest(packed, "sha256").digest() != file_digest(original, "sha256").digest():
                raise ValueError("Atlas failed archive integrity checks")
        staging.replace(output)
    finally:
        staging.unlink(missing_ok=True)

    print(f"{places:,} places, {len(REGIONS)} regions, {roads:,} source roads, {segments:,} segments, {gravel} named gravel roads")
    print(f"{output.name}: {output.stat().st_size:,} bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Directory of KML exports")
    parser.add_argument("map", type=Path, help="Saudi Arabia OBF from OsmAnd")
    parser.add_argument("output", type=Path, help="Output .osf file")
    args = parser.parse_args()
    build(args.source, args.map, args.output)
