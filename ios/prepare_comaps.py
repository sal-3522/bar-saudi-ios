"""Configure a private Bar Saudi iPhone build from the free CoMaps source."""

import argparse
import json
from pathlib import Path
import plistlib
import re
import subprocess


COMAPS_REV = "28105cfb6ca610321815c34f1e61bc41e5a5525b"
APP_DIR = Path("iphone/Maps")
PROJECT = APP_DIR / "Maps.xcodeproj/project.pbxproj"
INFO = APP_DIR / "CoMaps.plist"
ENTITLEMENTS = [APP_DIR / f"CoMaps-{name}.entitlements" for name in ("Debug", "Release")]
ICONSET = APP_DIR / "Images.xcassets/BarSaudi.appiconset"
ROUTER = Path("libs/routing/index_router.cpp")


def replace(source, old, new, count=1):
    if source.count(old) != count:
        raise ValueError(f"Unexpected upstream configuration for {old!r}")
    return source.replace(old, new)


def build_settings(source, bundle_id):
    source = replace(source, 'INFOPLIST_KEY_CFBundleDisplayName = "${PRODUCT_NAME}";',
                     'INFOPLIST_KEY_CFBundleDisplayName = "بر السعودية";', count=2)
    source = replace(source, 'ASSETCATALOG_COMPILER_APPICON_NAME = "Debug Icon";',
                     'ASSETCATALOG_COMPILER_APPICON_NAME = BarSaudi;')
    source = replace(source, 'ASSETCATALOG_COMPILER_APPICON_NAME = Icon;',
                     'ASSETCATALOG_COMPILER_APPICON_NAME = BarSaudi;')
    source = replace(source, 'ASSETCATALOG_COMPILER_INCLUDE_ALL_APPICON_ASSETS = YES;',
                     'ASSETCATALOG_COMPILER_INCLUDE_ALL_APPICON_ASSETS = NO;', count=2)
    source = replace(source, 'DEVELOPMENT_TEAM = 534D2KJBUK;', 'DEVELOPMENT_TEAM = "";', count=2)
    # Both configurations use the same App ID. A development build can be replaced in place.
    for old, suffix in (
        ("app.comaps.debug", ""), ("app.comaps", ""), ("app.comaps.tests", ".tests"),
        ("app.comaps.debug.widgetextension", ".widget"), ("app.comaps.widgetextension", ".widget"),
    ):
        source, actual = re.subn(rf"(?<== ){re.escape(old)}(?=;)", bundle_id + suffix, source)
        if actual != (2 if suffix == ".tests" or not suffix else 1):
            raise ValueError(f"Unexpected number of bundle identifiers: {old}")
    return source


def private_info(contents):
    info = plistlib.loads(contents)
    info.pop("NSUbiquitousContainers", None)
    for scheme in info.get("CFBundleURLTypes", []):
        scheme["CFBundleURLSchemes"] = ["barsaudi"]
    return plistlib.dumps(info, sort_keys=False)


def limit_road_snap(source):
    old = "  auto const isGood = [&](EdgeProjectionT const & edgeProj)\n  {\n"
    new = old + """    constexpr double kBarSaudiMaxSnapMeters = 35.0;
    if (m_router.m_vehicleType == VehicleType::Car &&
        mercator::DistanceOnEarth(checkpoint, edgeProj.second.GetPoint()) > kBarSaudiMaxSnapMeters)
    {
      return false;
    }

"""
    return replace(source, old, new)


def prepare(checkout, bundle_id, carplay):
    git = ["git", "-C", str(checkout)]
    if subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip() != COMAPS_REV:
        raise ValueError(f"Check out pinned CoMaps revision {COMAPS_REV} first")
    paths = [PROJECT, INFO, ROUTER, *ENTITLEMENTS, ICONSET]
    if subprocess.check_output([*git, "status", "--porcelain", "--", *paths]) or (checkout / ICONSET).exists():
        raise ValueError("Use a clean checkout for the files this command customizes")

    files = {
        PROJECT: build_settings((checkout / PROJECT).read_text(encoding="utf-8"), bundle_id).encode("utf-8"),
        INFO: private_info((checkout / INFO).read_bytes()),
        ROUTER: limit_road_snap((checkout / ROUTER).read_text(encoding="utf-8")).encode("utf-8"),
        ICONSET / "BarSaudiIcon.png": (Path(__file__).with_name("BarSaudiIcon.png")).read_bytes(),
        ICONSET / "Contents.json": json.dumps({
            "images": [{"filename": "BarSaudiIcon.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}],
            "info": {"author": "xcode", "version": 1},
        }, indent=2).encode("utf-8"),
    }
    # A normal Personal Team build should not request capabilities it doesn't have.
    signing = plistlib.dumps({"com.apple.developer.carplay-maps": True} if carplay else {})
    files.update({path: signing for path in ENTITLEMENTS})
    for path, contents in files.items():
        target = checkout / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(contents)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--bundle-id", default="com.salailab.barsaudi")
    parser.add_argument("--carplay", action="store_true", help="For a team and App ID approved by Apple for CarPlay")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+){2,}", args.bundle_id) or args.bundle_id.startswith("app.comaps"):
        parser.error("Enter your own reverse-DNS bundle identifier")
    try:
        prepare(args.checkout.resolve(strict=True), args.bundle_id, args.carplay)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
