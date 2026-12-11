"""Prepare the private iOS source variant in a pinned OsmAnd checkout."""

import argparse
from pathlib import Path
import subprocess

IOS_REV = "a58993e0dda61a775d0ebd6e590749d712f72cf7"
ROOT = Path(__file__).resolve().parents[1]
APP = Path("Sources/AppHost/OsmAndAppImpl.mm")
ROUTES = Path("Sources/Router/OARouteProvider.mm")
PROJECT = Path("OsmAnd.xcodeproj/project.pbxproj")
RESOURCE = Path("Resources/bar-saudi.xml")


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Expected exactly one upstream anchor: {before[:120]!r}")
    return source.replace(before, after, 1)


def patch_app(source):
    profile = '''    [OAApplicationMode onApplicationStart];
    if (![OAApplicationMode valueOfStringKey:@"bar_saudi" def:nil])
    {
        OAApplicationModeBean *bean = [OAApplicationModeBean fromJson:@{
            @"stringKey": @"bar_saudi", @"parent": @"car", @"userProfileName": @"بر السعودية",
            @"iconName": @"ic_action_car_dark", @"routeService": @"OSMAND",
            @"derivedProfile": @"default", @"routingProfile": @"bar-saudi.xml/bar_saudi"
        }];
        OAApplicationMode *bar = [OAApplicationMode saveProfile:[OAApplicationMode fromModeBean:bean]];
        [OAApplicationMode changeProfileAvailability:bar isSelected:YES];
        [settings.defaultApplicationMode set:bar];
        [settings.useLastApplicationModeByDefault set:NO];
        [settings.carPlayMode set:bar];
        [settings.isCarPlayModeDefault set:NO];
    }'''
    source = replace_once(source, "    [OAApplicationMode onApplicationStart];", profile)
    source = replace_once(source, "        _customRoutingConfigs = customConfigs;", '''        customConfigs.erase("bar-saudi.xml");
        NSString *barConfigPath = [NSBundle.mainBundle pathForResource:@"bar-saudi" ofType:@"xml"];
        if (barConfigPath)
        {
            auto bar = parseRoutingConfigurationFromXml(barConfigPath.UTF8String, "bar-saudi.xml");
            if (bar)
                customConfigs["bar-saudi.xml"] = bar;
        }
        _customRoutingConfigs = customConfigs;''')
    return replace_once(source, "    if (!router && am.parent)",
                        '    if (!router && am.parent && ![am.stringKey isEqualToString:@"bar_saudi"])')


SNAP_GUARD = '''static BOOL OAIsBarMode(OARouteCalculationParams *params)
{
    return [params.mode.stringKey isEqualToString:@"bar_saudi"];
}

static CLLocation *OABarRoutePoint(const std::shared_ptr<RouteSegmentResult> &segment, int index)
{
    return [[CLLocation alloc] initWithLatitude:get31LatitudeY(segment->object->getPoint31YTile(index))
                                       longitude:get31LongitudeX(segment->object->getPoint31XTile(index))];
}

static BOOL OABarRouteReachesStops(const std::vector<std::shared_ptr<RouteSegmentResult>> &segments,
                                  OARouteCalculationParams *params)
{
    const CLLocationDistance maxSnap = 35;
    const auto &first = segments.front();
    const auto &last = segments.back();
    if ([params.start distanceFromLocation:OABarRoutePoint(first, first->getStartPointIndex())] > maxSnap
        || [params.end distanceFromLocation:OABarRoutePoint(last, last->getEndPointIndex())] > maxSnap)
        return NO;

    for (CLLocation *stop in params.intermediates)
    {
        BOOL nearRoute = NO;
        for (const auto &segment : segments)
        {
            for (int index : {segment->getStartPointIndex(), segment->getEndPointIndex()})
            {
                if ([stop distanceFromLocation:OABarRoutePoint(segment, index)] <= maxSnap)
                {
                    nearRoute = YES;
                    break;
                }
            }
            if (nearRoute)
                break;
        }
        if (!nearRoute)
            return NO;
    }
    return YES;
}

'''


def patch_routes(source):
    anchor = "static BOOL OAHasValidExternalTimestamps("
    source = replace_once(source, anchor, SNAP_GUARD + anchor)
    source = replace_once(source, "bool oldRouting = [[OAAppSettings sharedManager].useOldRouting get];",
                          "bool oldRouting = OAIsBarMode(params) || [[OAAppSettings sharedManager].useOldRouting get];")
    source = replace_once(source, "if ([[OAAppSettings sharedManager].useSharedRouting get])\n            return [self findSharedRoute",
                          "if (!OAIsBarMode(params) && [[OAAppSettings sharedManager].useSharedRouting get])\n            return [self findSharedRoute")
    source = replace_once(source, "skipComplex:NO];\n\n        if (!env)", "skipComplex:OAIsBarMode(params)];\n\n        if (!env)")
    source = replace_once(source, "router->setUseFastRecalculation(settings.useFastRecalculation);",
                          "router->setUseFastRecalculation(!OAIsBarMode(params) && settings.useFastRecalculation);")
    source = replace_once(source, "ctx->setConditionalTime(cf->routeCalculationTime);\n    if (params.previousToRecalculate && params.onlyStartPointChanged)",
                          "ctx->setConditionalTime(cf->routeCalculationTime);\n    if (!OAIsBarMode(params) && params.previousToRecalculate && params.onlyStartPointChanged)")
    source = replace_once(source, "if ([OAAppSettings.sharedManager.enableTimeConditionalRouting get:params.mode])\n    {\n        cf->routeCalculationTime",
                          "if (OAIsBarMode(params) || [OAAppSettings.sharedManager.enableTimeConditionalRouting get:params.mode])\n    {\n        cf->routeCalculationTime")
    anchor = "            OARouteCalculationResult *res = [[OARouteCalculationResult alloc] initWithSegmentResults:[OACppRouteConverter toSharedSegments:result]"
    source = replace_once(source, anchor, '''            if (OAIsBarMode(params) && !OABarRouteReachesStops(result, params))
                return [[OARouteCalculationResult alloc] initWithErrorMessage:
                    @"ما فيه طريق متصل قريب من نقطة البداية أو الوجهة. اختر نقطة على طريق معروف."];

''' + anchor)
    source = replace_once(source, "calculateFirstAndLastPoint:YES initialCalculation:params.initialCalculation];\n            // The C++ router",
                          "calculateFirstAndLastPoint:!OAIsBarMode(params) initialCalculation:params.initialCalculation];\n            // The C++ router")
    anchor = "            BOOL calcGPXRoute = [self shouldCalculateGpxRouteWithParams:params];"
    return replace_once(source, anchor, '''            if (OAIsBarMode(params) && (params.mode.getRouterService != OSMAND || params.gpxRoute
                || ![params.mode.getRoutingProfile isEqualToString:@"bar-saudi.xml/bar_saudi"]
                || ![params.mode.getDerivedProfile isEqualToString:@"default"]))
                return [[OARouteCalculationResult alloc] initWithErrorMessage:
                    @"وضع بر السعودية يوجّه على الطرق المحمّلة. افتح أثر GPX من الخريطة لمراجعته."];
''' + anchor)


def patch_project(source):
    anchors = {
        "BB2726FA19CB3878007C5613 /* routing.xml in Resources */ =":
            '\t\tBC1100000000000000000001 /* bar-saudi.xml in Resources */ = {isa = PBXBuildFile; fileRef = BC1100000000000000000002 /* bar-saudi.xml */; };',
        "BB2726F719CB3878007C5613 /* routing.xml */ =":
            '\t\tBC1100000000000000000002 /* bar-saudi.xml */ = {isa = PBXFileReference; lastKnownFileType = text.xml; name = "bar-saudi.xml"; path = "Resources/bar-saudi.xml"; sourceTree = SOURCE_ROOT; };',
        "BB2726F719CB3878007C5613 /* routing.xml */,":
            "\t\t\t\tBC1100000000000000000002 /* bar-saudi.xml */,",
        "BB2726FA19CB3878007C5613 /* routing.xml in Resources */,":
            "\t\t\t\tBC1100000000000000000001 /* bar-saudi.xml in Resources */,",
    }
    for needle, addition in anchors.items():
        line = next(line for line in source.splitlines() if needle in line)
        source = replace_once(source, line + "\n", line + "\n" + addition + "\n")
    return source.replace('APP_DISPLAY_NAME = "OsmAnd Maps";', 'APP_DISPLAY_NAME = "بر السعودية";')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    args = parser.parse_args()
    checkout = args.checkout.resolve(strict=True)
    git = ["git", "-C", str(checkout)]
    head = subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip()
    if head != IOS_REV:
        parser.error(f"iOS checkout must be pinned to {IOS_REV}")
    modified = subprocess.check_output([*git, "status", "--porcelain", "--", APP, ROUTES, PROJECT, RESOURCE])
    if modified or (checkout / RESOURCE).exists():
        parser.error("The four managed paths must be clean before applying the customization")

    payload = (ROOT / "dist" / "bar-saudi.xml").read_bytes()
    changes = {path: patch((checkout / path).read_text(encoding="utf-8"))
               for path, patch in ((APP, patch_app), (ROUTES, patch_routes), (PROJECT, patch_project))}
    (checkout / RESOURCE).parent.mkdir(exist_ok=True)
    for path, value in changes.items():
        (checkout / path).write_text(value, encoding="utf-8", newline="\n")
    (checkout / RESOURCE).write_bytes(payload)


if __name__ == "__main__":
    main()
