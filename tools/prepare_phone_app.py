"""Prepare the private iPhone app with Desert Maps favorites and a trip menu."""

import argparse
import json
from pathlib import Path
import plistlib
import re
import subprocess

IOS_REV = "a58993e0dda61a775d0ebd6e590749d712f72cf7"
ROOT = Path(__file__).resolve().parents[1]
PROJECT = Path("OsmAnd.xcodeproj/project.pbxproj")
APP = Path("Sources/AppHost/OsmAndAppImpl.mm")
HUD = Path("Sources/Controllers/Map/OAMapHudViewController.mm")
ROUTE = Path("Sources/Router/OARouteProvider.mm")
INFO = Path("Resources/OsmAnd-Info.plist")
ENTITLEMENTS = Path("OsmAnd Maps.entitlements")
ICON = Path("Resources/Images.xcassets/BarSaudi.appiconset")


def replace_once(source, before, after):
    if source.count(before) != 1:
        raise ValueError(f"Expected one upstream anchor: {before[:110]!r}")
    return source.replace(before, after, 1)


PRELOAD = '''    NSUserDefaults *barDefaults = NSUserDefaults.standardUserDefaults;
    if (![barDefaults boolForKey:@"BarSaudiImportedPlacesV1"])
    {
        NSFileManager *manager = NSFileManager.defaultManager;
        NSURL *seed = [NSBundle.mainBundle URLForResource:@"favorites" withExtension:nil inDirectory:@"BarSaudiOffline"];
        NSError *readError = nil;
        NSArray<NSURL *> *files = seed ? [manager contentsOfDirectoryAtURL:seed includingPropertiesForKeys:nil options:0 error:&readError] : nil;
        BOOL finished = files.count == 13;
        for (NSURL *file in files)
        {
            if (![file.pathExtension isEqualToString:@"gpx"])
            {
                finished = NO;
                continue;
            }
            NSString *destination = [self.favoritesPath stringByAppendingPathComponent:file.lastPathComponent];
            if ([manager fileExistsAtPath:destination])
                continue;
            NSError *copyError = nil;
            if (![manager copyItemAtPath:file.path toPath:destination error:&copyError])
            {
                NSLog(@"Bar Saudi: could not preload %@: %@", file.lastPathComponent, copyError);
                finished = NO;
            }
        }
        if (finished)
            [barDefaults setBool:YES forKey:@"BarSaudiImportedPlacesV1"];
        else
            NSLog(@"Bar Saudi: favorites bundle import incomplete: %@", readError);
    }
    NSString *sourceTrack = [NSBundle.mainBundle pathForResource:@"Saudi Desert Roads" ofType:@"gpx" inDirectory:@"BarSaudiOffline/tracks"];
    if (sourceTrack)
    {
        NSString *destination = [self.gpxPath stringByAppendingPathComponent:@"Saudi Desert Roads.gpx"];
        if (![NSFileManager.defaultManager fileExistsAtPath:destination])
        {
            NSError *trackError = nil;
            if (![NSFileManager.defaultManager copyItemAtPath:sourceTrack toPath:destination error:&trackError])
                NSLog(@"Bar Saudi: could not preload desert roads: %@", trackError);
        }
        if ([NSFileManager.defaultManager fileExistsAtPath:destination])
            [settings.mapSettingVisibleGpx addUnique:@"Saudi Desert Roads.gpx"];
    }
    [OAFavoritesHelper initFavorites];'''


MAP_PRELOAD = '''    NSString *sourceMap = [NSBundle.mainBundle pathForResource:@"Saudi-arabia_asia_2" ofType:@"obf" inDirectory:@"BarSaudiOffline"];
    NSString *versionFile = [NSBundle.mainBundle pathForResource:@"map-version" ofType:@"txt" inDirectory:@"BarSaudiOffline"];
    NSString *mapVersion = versionFile ? [NSString stringWithContentsOfFile:versionFile encoding:NSUTF8StringEncoding error:nil] : nil;
    mapVersion = [mapVersion stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    NSString *mapDir = [_documentsPath stringByAppendingPathComponent:RESOURCES_DIR];
    NSString *targetMap = [mapDir stringByAppendingPathComponent:@"Saudi-arabia_asia_2.obf"];
    if (sourceMap && mapVersion.length > 0 &&
        (![[NSUserDefaults.standardUserDefaults stringForKey:@"BarSaudiMapVersion"] isEqualToString:mapVersion] ||
         ![NSFileManager.defaultManager fileExistsAtPath:targetMap]))
    {
        NSFileManager *manager = NSFileManager.defaultManager;
        NSError *copyError = nil;
        if ([manager createDirectoryAtPath:mapDir withIntermediateDirectories:YES attributes:nil error:&copyError])
        {
            NSString *staging = [mapDir stringByAppendingPathComponent:@"BarSaudiMap.pending"];
            [manager removeItemAtPath:staging error:nil];
            if ([manager copyItemAtPath:sourceMap toPath:staging error:&copyError])
            {
                NSError *replaceError = nil;
                BOOL activated = NO;
                if ([manager fileExistsAtPath:targetMap])
                {
                    activated = [manager replaceItemAtURL:[NSURL fileURLWithPath:targetMap]
                        withItemAtURL:[NSURL fileURLWithPath:staging] backupItemName:nil options:0
                        resultingItemURL:nil error:&replaceError] != nil;
                }
                else activated = [manager moveItemAtPath:staging toPath:targetMap error:&replaceError];
                if (activated)
                {
                    [targetMap applyExcludedFromBackup];
                    [NSUserDefaults.standardUserDefaults setObject:mapVersion forKey:@"BarSaudiMapVersion"];
                }
                else NSLog(@"Bar Saudi: could not activate offline map: %@", replaceError);
            }
            else NSLog(@"Bar Saudi: could not copy offline map: %@", copyError);
            [manager removeItemAtPath:staging error:nil];
        }
        else NSLog(@"Bar Saudi: could not create offline map directory: %@", copyError);
    }

    _webClient = std::make_shared<OAWebClient>();'''


TRIP_MENU = '''- (IBAction) onOptionsMenuButtonClicked:(id)sender
{
    OARootViewController *root = OARootViewController.instance;
    if (!root || root.presentedViewController || root.navigationController.presentedViewController)
        return;
    MyPlacesNavigator *places = [[MyPlacesNavigator alloc] initWithRootViewController:root];
    UIAlertController *menu = [UIAlertController alertControllerWithTitle:@"بر السعودية"
                                                                    message:nil
                                                             preferredStyle:UIAlertControllerStyleActionSheet];
    [menu addAction:[UIAlertAction actionWithTitle:@"الأماكن البرّية" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        dispatch_async(dispatch_get_main_queue(), ^{ [places openFavorites]; });
    }]];
    [menu addAction:[UIAlertAction actionWithTitle:@"تسجيل الرحلة" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        dispatch_async(dispatch_get_main_queue(), ^{
            OAMonitoringPlugin *plugin = (OAMonitoringPlugin *)[OAPluginsHelper getEnabledPlugin:OAMonitoringPlugin.class];
            if (!plugin)
            {
                plugin = (OAMonitoringPlugin *)[OAPluginsHelper getPlugin:OAMonitoringPlugin.class];
                if (plugin && ![OAPluginsHelper enablePlugin:plugin enable:YES recreateControls:YES])
                    plugin = nil;
            }
            if (plugin)
                [plugin showTripRecordingDialog];
            else
            {
                UIAlertController *notice = [UIAlertController alertControllerWithTitle:@"تعذّر تشغيل التسجيل"
                    message:@"افتح القائمة الكاملة، ثم الإضافات، وفعّل تسجيل الرحلة." preferredStyle:UIAlertControllerStyleAlert];
                [notice addAction:[UIAlertAction actionWithTitle:@"تم" style:UIAlertActionStyleCancel handler:nil]];
                [root presentViewController:notice animated:YES completion:nil];
            }
        });
    }]];
    [menu addAction:[UIAlertAction actionWithTitle:@"رحلاتي والرجوع على الأثر" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        dispatch_async(dispatch_get_main_queue(), ^{ [places openTracks]; });
    }]];
    [menu addAction:[UIAlertAction actionWithTitle:@"القائمة الكاملة" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        self.sidePanelController.recognizesPanGesture = YES;
        [self.sidePanelController showLeftPanelAnimated:YES];
    }]];
    [menu addAction:[UIAlertAction actionWithTitle:@"إغلاق" style:UIAlertActionStyleCancel handler:nil]];
    menu.popoverPresentationController.sourceView = _optionsMenuButton;
    menu.popoverPresentationController.sourceRect = _optionsMenuButton.bounds;
    [root presentViewController:menu animated:YES completion:nil];
}'''


RECORDED_RETURN = '''    if (gpxParams.reverse && gpxParams.route.count == 0 && gpxParams.routePoints.count == 0
        && !gpxParams.useIntermediatePointsRTE)
    {
        if (gpxParams.segmentEndPoints.count > 0)
            return [[OARouteCalculationResult alloc] initWithErrorMessage:@"الأثر فيه أجزاء منفصلة. اختر جزءًا واحدًا للرجوع عليه."];
        NSArray<CLLocation *> *points = gpxParams.points;
        if (points.count < 2)
            return [[OARouteCalculationResult alloc] initWithErrorMessage:@"الأثر قصير جدًا للرجوع عليه."];
        const CLLocationDistance maxDistance = 75;
        CLLocationDistance nearestDistance = DBL_MAX;
        NSUInteger nearestEdge = 0;
        for (NSUInteger i = 0; i + 1 < points.count; i++)
        {
            CLLocationDistance distance = [OAMapUtils getOrthogonalDistance:routeParams.start
                fromLocation:points[i] toLocation:points[i + 1]];
            if (distance < nearestDistance)
            {
                nearestDistance = distance;
                nearestEdge = i;
            }
        }
        if (nearestDistance > maxDistance)
            return [[OARouteCalculationResult alloc] initWithErrorMessage:@"أنت بعيد عن الأثر المسجّل. ارجع لمكان تعرفه على الأثر أولًا."];
        NSArray<CLLocation *> *original = [points subarrayWithRange:NSMakeRange(nearestEdge, points.count - nearestEdge)];
        return [[OARouteCalculationResult alloc] initWithLocations:original directions:@[] params:routeParams
            waypoints:gpxParams.wpt addMissingTurns:NO];
    }
'''


def patch_route(source):
    anchor = "    OAGPXRouteParams *gpxParams = routeParams.gpxRoute;\n    BOOL calcWholeRoute"
    source = replace_once(source, anchor, "    OAGPXRouteParams *gpxParams = routeParams.gpxRoute;\n" + RECORDED_RETURN + "    BOOL calcWholeRoute")
    return replace_once(source, "        if (approximationParams != nil && ![params.gpxRoute.gpxFile isAttachedToRoads])",
                        "        BOOL keepRecordedTrack = params.gpxRoute.reverse && params.gpxRoute.routePoints.count == 0\n"
                        "            && params.gpxRoute.route.count == 0 && !params.gpxRoute.useIntermediatePointsRTE;\n"
                        "        if (!keepRecordedTrack && approximationParams != nil && ![params.gpxRoute.gpxFile isAttachedToRoads])")


def patch_project(source, bundle_id):
    replacements = {
        'APP_DISPLAY_NAME = "OsmAnd Maps";': 'APP_DISPLAY_NAME = "بر السعودية";',
        "APP_URL_SCHEME = osmandmaps;": "APP_URL_SCHEME = barsaudi;",
        "ASSETCATALOG_COMPILER_APPICON_NAME = AppIcon;": "ASSETCATALOG_COMPILER_APPICON_NAME = BarSaudi;",
        "PRODUCT_BUNDLE_IDENTIFIER = net.osmand.maps;": f"PRODUCT_BUNDLE_IDENTIFIER = {bundle_id};",
        'DEVELOPMENT_TEAM = LM67P5MQ23;': 'DEVELOPMENT_TEAM = "";',
        '"DEVELOPMENT_TEAM[sdk=iphoneos*]" = LM67P5MQ23;': '"DEVELOPMENT_TEAM[sdk=iphoneos*]" = "";',
        'PROVISIONING_PROFILE_SPECIFIER = "Generic OsmAnd Profile";': 'PROVISIONING_PROFILE_SPECIFIER = "";',
        '"PROVISIONING_PROFILE_SPECIFIER[sdk=iphoneos*]" = "Dev OsmAnd Profile";': '"PROVISIONING_PROFILE_SPECIFIER[sdk=iphoneos*]" = "";',
    }
    for before, after in replacements.items():
        source = source.replace(before, after)
    configs = re.compile(r'(CODE_SIGN_ENTITLEMENTS = "OsmAnd Maps\.entitlements";\n)(.*?CODE_SIGN_STYLE = Manual;)', re.S)
    source, count = configs.subn(r'\1\t\t\t\tCODE_SIGN_STYLE = Automatic;', source)
    if count != 2:
        raise ValueError("Expected two signing settings for the main app")
    return source


def patch_info(data):
    info = plistlib.loads(data)
    scenes = info["UIApplicationSceneManifest"]
    scenes.pop("CPSupportsDashboardNavigationScene", None)
    configs = scenes["UISceneConfigurations"]
    for key in tuple(configs):
        if key.startswith("CPTemplate"):
            del configs[key]
    info["CFBundleURLTypes"][0]["CFBundleURLSchemes"] = ["$(APP_URL_SCHEME)"]
    return plistlib.dumps(info, sort_keys=False)


def prepare(checkout, bundle_id):
    git = ["git", "-C", str(checkout)]
    if subprocess.check_output([*git, "rev-parse", "HEAD"], text=True).strip() != IOS_REV:
        raise ValueError(f"Use the pinned OsmAnd iOS revision {IOS_REV}")
    managed = [PROJECT, APP, HUD, ROUTE, INFO, ENTITLEMENTS, ICON]
    if subprocess.check_output([*git, "status", "--porcelain", "--", *managed]) or (checkout / ICON).exists():
        raise ValueError("Use a clean copy of the managed OsmAnd source files")

    app = replace_once((checkout / APP).read_text(encoding="utf-8"), "    [OAFavoritesHelper initFavorites];", PRELOAD)
    app = replace_once(app, "    _webClient = std::make_shared<OAWebClient>();", MAP_PRELOAD)
    hud = (checkout / HUD).read_text(encoding="utf-8")
    hud = replace_once(hud, '#import "OARootViewController.h"', '#import "OARootViewController.h"\n#import "OAPluginsHelper.h"\n#import "OAMonitoringPlugin.h"')
    hud = replace_once(hud, '''- (IBAction) onOptionsMenuButtonClicked:(id)sender
{
    self.sidePanelController.recognizesPanGesture = YES;
    [self.sidePanelController showLeftPanelAnimated:YES];
}''', TRIP_MENU)
    files = {
        APP: app.encode("utf-8"), HUD: hud.encode("utf-8"),
        PROJECT: patch_project((checkout / PROJECT).read_text(encoding="utf-8"), bundle_id).encode("utf-8"),
        ROUTE: patch_route((checkout / ROUTE).read_text(encoding="utf-8")).encode("utf-8"),
        INFO: patch_info((checkout / INFO).read_bytes()), ENTITLEMENTS: plistlib.dumps({}),
        ICON / "BarSaudiIcon.png": (ROOT / "ios/BarSaudiIcon.png").read_bytes(),
        ICON / "Contents.json": json.dumps({"images": [{"filename": "BarSaudiIcon.png", "idiom": "universal", "platform": "ios", "size": "1024x1024"}], "info": {"author": "xcode", "version": 1}}).encode("utf-8"),
    }
    for file, contents in files.items():
        path = checkout / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--bundle-id", default="com.salailab.barsaudi")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+){2,}", args.bundle_id) or args.bundle_id.startswith("net.osmand"):
        parser.error("Use your own reverse-DNS bundle identifier")
    prepare(args.checkout.resolve(strict=True), args.bundle_id)
