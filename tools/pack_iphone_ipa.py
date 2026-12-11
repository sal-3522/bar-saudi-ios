"""Inject the private Saudi atlas into an unsigned iPhone app before local signing."""

import argparse
from hashlib import sha256
from pathlib import Path
import re
import shutil
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


MAP_SOURCE = "Saudi-arabia_asia.obf"
TRACK_SOURCE = "tracks/Saudi Desert Roads.gpx"
ROUTING_SOURCE = "routing/bar-saudi.xml"
FAVORITES = tuple(f"favorites-{number:02}.gpx" for number in range(1, 14))
ROUTING_FILE = Path(__file__).resolve().parents[1] / "ios" / "bar-saudi.xml"


def stream_member(source, target, name, destination):
    info = ZipInfo(destination)
    info.compress_type = ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    digest = sha256()
    with source.open(name) as src, target.open(info, "w", force_zip64=True) as dst:
        while chunk := src.read(1024 * 1024):
            dst.write(chunk)
            digest.update(chunk)
    return digest.hexdigest()


def pack(ipa_path, atlas_path, output_path, map_version):
    if not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", map_version):
        raise ValueError("Map version must be a YYYY-MM-DD date")
    if output_path.resolve() in (ipa_path.resolve(), atlas_path.resolve()):
        raise ValueError("Output must not overwrite an input archive")

    with ZipFile(ipa_path) as ipa, ZipFile(atlas_path) as atlas:
        app_roots = {item.split(".app/", 1)[0] + ".app/" for item in ipa.namelist()
                     if item.startswith("Payload/") and ".app/" in item}
        if len(app_roots) != 1:
            raise ValueError("IPA must contain exactly one Payload/*.app bundle")
        app_root = app_roots.pop()
        expected = (MAP_SOURCE, TRACK_SOURCE, *FAVORITES)
        if any(name not in atlas.namelist() for name in expected):
            raise ValueError("Atlas is missing its Saudi map, roads, or 13 favorites groups")
        if any(name.startswith(app_root + "BarSaudiOffline/") for name in ipa.namelist()):
            raise ValueError("IPA already has a BarSaudiOffline payload")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=output_path.parent, suffix=".ipa.tmp", delete=False) as temp:
            temporary = Path(temp.name)
        try:
            with ZipFile(temporary, "w", allowZip64=True) as output:
                for original in ipa.infolist():
                    with ipa.open(original) as src, output.open(original, "w", force_zip64=True) as dst:
                        shutil.copyfileobj(src, dst, 1024 * 1024)
                base = app_root + "BarSaudiOffline/"
                map_hash = stream_member(atlas, output, MAP_SOURCE, base + "Saudi-arabia_asia_2.obf")
                stream_member(atlas, output, TRACK_SOURCE, base + TRACK_SOURCE)
                output.writestr(base + ROUTING_SOURCE, ROUTING_FILE.read_bytes())
                for name in FAVORITES:
                    stream_member(atlas, output, name, base + "favorites/" + name)
                output.writestr(base + "map-version.txt", map_version + "\n")
            with ZipFile(temporary) as check:
                if check.testzip() is not None:
                    raise ValueError("Packed IPA failed ZIP integrity check")
                with check.open(base + "Saudi-arabia_asia_2.obf") as map_file:
                    digest = sha256()
                    while chunk := map_file.read(1024 * 1024):
                        digest.update(chunk)
                if digest.hexdigest() != map_hash:
                    raise ValueError("Packed map differs from the source atlas")
            temporary.replace(output_path)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"IPA: {output_path} ({output_path.stat().st_size:,} bytes)")
    print(f"Bundled OBF SHA-256: {map_hash}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("unsigned_ipa", type=Path)
    parser.add_argument("atlas_osf", type=Path)
    parser.add_argument("output_ipa", type=Path)
    parser.add_argument("--map-version", required=True)
    args = parser.parse_args()
    pack(args.unsigned_ipa, args.atlas_osf, args.output_ipa, args.map_version)
