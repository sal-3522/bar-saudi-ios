"""Make a GPX overlay from explicitly named gravel tracks and selected landmarks."""

import argparse
from collections import defaultdict
from pathlib import Path
import re
import xml.etree.ElementTree as ET

from build_desert_places import NS, REGIONS, SOURCE, parse_export


GPX = "http://www.topografix.com/GPX/1/1"
TRACK_COLOR = "#D62E92"
SKIP = re.compile(r"(?:[اأ]نابيب|كهربا|ميدان|عسكري|حرس الحدود|[اأ]رامكو)")
LANDMARKS = (
    ("الرياض", "روضة الخرارة", "روضة الخرارة", None,
     "https://www.visitsaudi.com/ar/riyadh/attractions/al-kharrarah-national-park"),
    ("الرياض", "وادي الثمامة", "وادي الثمامة", 46.811392,
     "https://www.visitsaudi.com/ar/campaigns/al-urmah-season"),
    ("حائل", "نقوش صخور جبة", "نقوش صخور جبّة", None,
     "https://www.visitsaudi.com/ar/destinations/hail"),
    ("تبوك", "الديسة", "قرية الديسة", None,
     "https://www.visitsaudi.com/ar/stories/10-beautiful-spots-in-saudi-for-sunsets"),
    ("عسير", "مطل شعف آل خريم - الحروس", "مطل شعف آل خريم", None, None),
)


def map_url(region):
    return f"https://www.google.com/maps/d/viewer?mid={REGIONS[region]}"


def coordinate_pair(token):
    lon, lat, *_ = map(float, token.split(","))
    if not (15 <= lat <= 33 and 34 <= lon <= 57):
        raise ValueError(f"Unexpected coordinates: {token}")
    return lat, lon


def gravel_tracks(contents):
    root = ET.fromstring(contents)
    tracks = defaultdict(list)
    seen = set()
    for folder in root.findall(".//k:Folder", NS):
        if folder.findtext("k:name", default="", namespaces=NS).strip() != "طرق صحراوية":
            continue
        for feature in folder.findall("k:Placemark", NS):
            name = " ".join(feature.findtext("k:name", default="", namespaces=NS).split())
            if "ردمية" not in name or SKIP.search(name):
                continue
            for coordinates in feature.findall(".//k:LineString/k:coordinates", NS):
                points = tuple(coordinate_pair(token) for token in (coordinates.text or "").split())
                if len(set(points)) < 2:
                    continue
                key = (name, min(points, points[::-1]))
                if key not in seen:
                    seen.add(key)
                    tracks[name].append(points)
    return tracks


def add_link(parent, href, label):
    ET.SubElement(ET.SubElement(parent, "link", {"href": href}), "text").text = label


def add_landmark(root, name, region, lat, lon, source, guide=None):
    mark = ET.SubElement(root, "wpt", {"lat": str(lat), "lon": str(lon)})
    ET.SubElement(mark, "name").text = f"{name} • {region}"
    ET.SubElement(mark, "desc").text = "معلم للزيارة أو الاستكشاف. الدبوس يحدد المعلم؛ راجع مدخله المخصص قبل التوجه."
    add_link(mark, source, "مصدر الإحداثيات")
    if guide:
        add_link(mark, guide, "دليل الزيارة")
    ET.SubElement(mark, "type").text = "معالم بر السعودية"


def build(cache, output):
    maps = {region: (cache / f"{mid}.kml").read_bytes() for region, mid in REGIONS.items()}
    root = ET.Element("gpx", {"xmlns": GPX, "xmlns:osmand": "https://osmand.net", "version": "1.1", "creator": "Bar Saudi"})
    metadata = ET.SubElement(root, "metadata")
    ET.SubElement(metadata, "name").text = "ردميات ومعالم بر السعودية"
    ET.SubElement(metadata, "desc").text = "طبقة استكشاف من الخرائط البرّية وOpenStreetMap. حالة الردميات وإتاحة المرور غير متحققتين ميدانيًا. جميع الحقوق محفوظة لتطبيق الخرائط السياحية © 2022."
    add_link(metadata, SOURCE, "الخرائط البرّية الأصلية")
    for region, original, title, longitude, guide in LANDMARKS:
        places, _ = parse_export(maps[region])
        candidates = [point for point in places if point.name == original and (longitude is None or point.lon == longitude)]
        if len(candidates) != 1:
            raise ValueError(f"Expected exactly one source point for {original}, {region}")
        p = candidates[0]
        add_landmark(root, title, region, p.lat, p.lon, map_url(region), guide)
    add_landmark(root, "مطل فوهة الوعبة", "مكة المكرمة", 22.8953725, 41.1318738,
                 "https://www.openstreetmap.org/node/12633139798",
                 "https://www.visitsaudi.com/ar/do/adventure-activities/discover-the-al-wahbah-crater")

    summary = {}
    for region, contents in maps.items():
        tracks = gravel_tracks(contents)
        if tracks:
            summary[region] = (len(tracks), sum(map(len, tracks.values())))
        for name, pieces in sorted(tracks.items()):
            track = ET.SubElement(root, "trk")
            ET.SubElement(track, "name").text = f"{name} • {region}"
            ET.SubElement(track, "desc").text = "مسمّاة ردمية في الخريطة المصدر. راجع إتاحة الطريق وحالته. الأجزاء المنفصلة معروضة كما وردت في المصدر."
            add_link(track, map_url(region), "المصدر: الخرائط البرّية")
            for points in pieces:
                segment = ET.SubElement(track, "trkseg")
                for lat, lon in points:
                    ET.SubElement(segment, "trkpt", {"lat": str(lat), "lon": str(lon)})
    appearance = ET.SubElement(root, "extensions")
    ET.SubElement(appearance, "osmand:color").text = TRACK_COLOR
    ET.SubElement(appearance, "osmand:width").text = "bold"
    ET.SubElement(appearance, "osmand:show_arrows").text = "false"
    ET.SubElement(appearance, "osmand:show_start_finish").text = "false"
    ET.indent(root)
    with output.open("xb") as result:
        ET.ElementTree(root).write(result, encoding="utf-8", xml_declaration=True)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for name, (tracks, pieces) in build(args.cache, args.output).items():
        print(f"{name}: {tracks} named tracks, {pieces} mapped segments")
