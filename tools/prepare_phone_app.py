"""Prepare the private iPhone app with Desert Maps favorites and a trip menu."""

import argparse
import json
from pathlib import Path
import plistlib
import re
import subprocess
from phone_places_refresh import source as places_refresh_source

IOS_REV = "a58993e0dda61a775d0ebd6e590749d712f72cf7"
ROOT = Path(__file__).resolve().parents[1]
PROJECT = Path("OsmAnd.xcodeproj/project.pbxproj")
APP = Path("Sources/AppHost/OsmAndAppImpl.mm")
HUD = Path("Sources/Controllers/Map/OAMapHudViewController.mm")
ROUTE = Path("Sources/Router/OARouteProvider.mm")
CRASH_PROMPT = Path("Sources/Services/CrashDiagnostics/OACrashReportPromptViewController.swift")
PLAN_TOOLBARS = Path("Sources/Controllers/PlanRoute/PlanRouteToolbarsView.swift")
MAP_VIEW = Path("Sources/Controllers/Map/OAMapViewController.mm")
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
        NSURL *seed = [NSBundle.mainBundle URLForResource:@"favorites" withExtension:nil subdirectory:@"BarSaudiOffline"];
        NSError *readError = nil;
        NSArray<NSURL *> *files = seed ? [manager contentsOfDirectoryAtURL:seed includingPropertiesForKeys:nil options:0 error:&readError] : nil;
        NSArray<NSString *> *regions = @[@"الرياض", @"القصيم", @"مكة المكرمة", @"حائل", @"الحدود الشمالية",
            @"المدينة المنورة", @"عسير", @"الباحة", @"تبوك", @"الجوف", @"نجران", @"الشرقية", @"جازان"];
        BOOL finished = files.count == 13;
        for (NSURL *file in files)
        {
            NSString *name = file.lastPathComponent;
            NSInteger index = [[name.stringByDeletingPathExtension stringByReplacingOccurrencesOfString:@"favorites-" withString:@""] integerValue];
            if (![file.pathExtension isEqualToString:@"gpx"] || ![name hasPrefix:@"favorites-"] || index < 1 || index > regions.count)
            {
                finished = NO;
                continue;
            }
            NSString *destination = [self favoritesStorageFilename:[@"بر " stringByAppendingString:regions[index - 1]]];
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
                        resultingItemURL:nil error:&replaceError];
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


MAP_REFRESH = '''- (void)barCheckForSaudiMapUpdate
{
    if (!AFNetworkReachabilityManager.sharedManager.isReachableViaWiFi)
        return;
    NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
    NSDate *lastCheck = [defaults objectForKey:@"BarSaudiLastMapCheck"];
    if ([lastCheck isKindOfClass:NSDate.class] &&
        [NSDate.date timeIntervalSinceDate:lastCheck] < 72 * 60 * 60)
        return;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        // The publisher may release a new map less often than every 72 hours.
        BOOL repositoryReady = self.resourcesManager->updateRepository();
        if (!repositoryReady)
        {
            NSLog(@"Bar Saudi: map update check failed; will retry on next launch");
            return;
        }
        auto map = self.resourcesManager->getResourceInRepository(QStringLiteral("saudi-arabia_asia_2.obf"));
        BOOL outdated = map && self.resourcesManager->isInstalledResourceOutdated(map->id);
        dispatch_async(dispatch_get_main_queue(), ^{
            [defaults setObject:NSDate.date forKey:@"BarSaudiLastMapCheck"];
            if (outdated && !self.isInBackgroundOnDevice &&
                AFNetworkReachabilityManager.sharedManager.isReachableViaWiFi)
                [OAResourcesUIHelper startBackgroundDownloadOf:map resourceName:@"خريطة السعودية"];
        });
    });
}

'''


ROUTING_PRELOAD = '''    NSString *routingSource = [NSBundle.mainBundle pathForResource:@"bar-saudi"
        ofType:@"xml" inDirectory:@"BarSaudiOffline/routing"];
    if (routingSource)
    {
        NSFileManager *manager = NSFileManager.defaultManager;
        NSString *routingDir = [self.documentsPath stringByAppendingPathComponent:ROUTING_PROFILES_DIR];
        NSString *routingTarget = [routingDir stringByAppendingPathComponent:@"bar-saudi.xml"];
        NSError *routingError = nil;
        BOOL ready = [manager fileExistsAtPath:routingTarget];
        if (!ready && [manager createDirectoryAtPath:routingDir withIntermediateDirectories:YES
            attributes:nil error:&routingError])
            ready = [manager copyItemAtPath:routingSource toPath:routingTarget error:&routingError];
        if (ready && ![NSUserDefaults.standardUserDefaults boolForKey:@"BarSaudiRoutingV1"])
        {
            [OAApplicationMode.CAR setRoutingProfile:@"bar-saudi.xml/bar_saudi"];
            [OAAppSettings.sharedManager setApplicationModePref:OAApplicationMode.CAR];
            [NSUserDefaults.standardUserDefaults setBool:YES forKey:@"BarSaudiRoutingV1"];
        }
        if (!ready) NSLog(@"Bar Saudi: could not preload routing profile: %@", routingError);
    }
    else NSLog(@"Bar Saudi: routing profile missing from app bundle");
    [self loadRoutingFiles];'''


BAR_FEATURES = '''@interface BarTrackParser : NSObject <NSXMLParserDelegate>
@property (nonatomic) NSMutableArray<NSArray<NSValue *> *> *paths;
@property (nonatomic) NSMutableArray<NSValue *> *currentPath;
@end

@implementation BarTrackParser
- (instancetype)init
{
    if (self = [super init]) _paths = [NSMutableArray array];
    return self;
}
- (void)parser:(NSXMLParser *)parser didStartElement:(NSString *)name namespaceURI:(NSString *)namespaceURI
    qualifiedName:(NSString *)qualifiedName attributes:(NSDictionary<NSString *, NSString *> *)attributes
{
    if ([name isEqualToString:@"trkseg"])
        _currentPath = [NSMutableArray array];
    else if ([name isEqualToString:@"trkpt"] && _currentPath)
    {
        double lat = [attributes[@"lat"] doubleValue];
        double lon = [attributes[@"lon"] doubleValue];
        if (CLLocationCoordinate2DIsValid(CLLocationCoordinate2DMake(lat, lon)))
            [_currentPath addObject:[NSValue valueWithMKCoordinate:CLLocationCoordinate2DMake(lat, lon)]];
    }
}
- (void)parser:(NSXMLParser *)parser didEndElement:(NSString *)name namespaceURI:(NSString *)namespaceURI
    qualifiedName:(NSString *)qualifiedName
{
    if ([name isEqualToString:@"trkseg"])
    {
        if (_currentPath.count > 1) [_paths addObject:_currentPath.copy];
        _currentPath = nil;
    }
}
@end

@interface BarSatelliteController : UIViewController <MKMapViewDelegate>
- (instancetype)initWithLocation:(CLLocation *)location;
@end

@implementation BarSatelliteController
{
    MKMapView *_map;
    CLLocation *_initialLocation;
    NSArray<NSArray<NSValue *> *> *_tracks;
}
- (instancetype)initWithLocation:(CLLocation *)location
{
    if (self = [super init]) _initialLocation = location;
    return self;
}
- (void)viewDidLoad
{
    [super viewDidLoad];
    self.title = @"الأقمار الصناعية";
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    self.navigationItem.leftBarButtonItem = [[UIBarButtonItem alloc] initWithTitle:@"عودة"
        style:UIBarButtonItemStylePlain target:self action:@selector(closeMap)];
    _map = [[MKMapView alloc] initWithFrame:self.view.bounds];
    _map.autoresizingMask = UIViewAutoresizingFlexibleWidth | UIViewAutoresizingFlexibleHeight;
    _map.mapType = MKMapTypeSatellite;
    _map.showsUserLocation = YES;
    _map.showsCompass = YES;
    _map.delegate = self;
    [self.view addSubview:_map];
    CLLocationCoordinate2D center = _initialLocation ? _initialLocation.coordinate
        : CLLocationCoordinate2DMake(24.7136, 46.6753);
    [_map setRegion:MKCoordinateRegionMakeWithDistance(center, 30000, 30000) animated:NO];
    UILabel *note = [[UILabel alloc] initWithFrame:CGRectZero];
    note.text = @"تحتاج الصور إلى إنترنت • خطوط الدروب مرجع غير مفحوص ميدانيًا";
    note.textAlignment = NSTextAlignmentCenter;
    note.numberOfLines = 2;
    note.font = [UIFont systemFontOfSize:12 weight:UIFontWeightMedium];
    note.textColor = UIColor.labelColor;
    note.backgroundColor = [UIColor.systemBackgroundColor colorWithAlphaComponent:0.9];
    note.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:note];
    [NSLayoutConstraint activateConstraints:@[
        [note.leadingAnchor constraintEqualToAnchor:self.view.leadingAnchor constant:12],
        [note.trailingAnchor constraintEqualToAnchor:self.view.trailingAnchor constant:-12],
        [note.bottomAnchor constraintEqualToAnchor:self.view.safeAreaLayoutGuide.bottomAnchor constant:-10],
        [note.heightAnchor constraintGreaterThanOrEqualToConstant:38]
    ]];
    NSString *path = [NSBundle.mainBundle pathForResource:@"Saudi Desert Roads" ofType:@"gpx"
        inDirectory:@"BarSaudiOffline/tracks"];
    if (!path) return;
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
        BarTrackParser *reader = [[BarTrackParser alloc] init];
        NSXMLParser *xml = [[NSXMLParser alloc] initWithContentsOfURL:[NSURL fileURLWithPath:path]];
        xml.delegate = reader;
        BOOL parsed = [xml parse];
        dispatch_async(dispatch_get_main_queue(), ^{
            if (!parsed) NSLog(@"Bar Saudi: roads GPX parse failed: %@", xml.parserError);
            else { self->_tracks = reader.paths.copy; [self updateVisibleTracks]; }
        });
    });
}
- (void)closeMap { [self dismissViewControllerAnimated:YES completion:nil]; }
- (void)updateVisibleTracks
{
    if (!_tracks) return;
    [_map removeOverlays:_map.overlays];
    MKMapRect visible = _map.visibleMapRect;
    for (NSArray<NSValue *> *path in _tracks)
    {
        BOOL nearby = NO;
        for (NSValue *value in path)
        {
            if (MKMapRectContainsPoint(visible, MKMapPointForCoordinate(value.MKCoordinateValue)))
            { nearby = YES; break; }
        }
        if (!nearby) continue;
        NSUInteger count = path.count;
        CLLocationCoordinate2D *coordinates = (CLLocationCoordinate2D *)malloc(count * sizeof(CLLocationCoordinate2D));
        if (!coordinates) break;
        for (NSUInteger i = 0; i < count; i++) coordinates[i] = path[i].MKCoordinateValue;
        [_map addOverlay:[MKPolyline polylineWithCoordinates:coordinates count:count]];
        free(coordinates);
    }
}
- (void)mapView:(MKMapView *)mapView regionDidChangeAnimated:(BOOL)animated
{
    [self updateVisibleTracks];
}
- (MKOverlayRenderer *)mapView:(MKMapView *)mapView rendererForOverlay:(id<MKOverlay>)overlay
{
    MKPolylineRenderer *renderer = [[MKPolylineRenderer alloc] initWithPolyline:overlay];
    renderer.strokeColor = [UIColor colorWithRed:0.98 green:0.42 blue:0.13 alpha:0.9];
    renderer.lineWidth = 3;
    return renderer;
}
@end

static NSString *BarPlaceKind(NSString *name)
{
    NSArray<NSString *> *kinds = @[@"روضة", @"نفود", @"جبل", @"وادي", @"شعيب", @"بحيرة", @"غار", @"مطل", @"عيون"];
    for (NSString *kind in kinds)
        if ([name containsString:kind]) return kind;
    return nil;
}

'''


TRIP_MENU = '''- (IBAction) onOptionsMenuButtonClicked:(id)sender
{
    OARootViewController *root = OARootViewController.instance;
    if (!root || root.presentedViewController || root.navigationController.presentedViewController)
        return;
    MyPlacesNavigator *places = [[MyPlacesNavigator alloc] initWithRootViewController:root];
    UIAlertController *menu = [UIAlertController alertControllerWithTitle:@"بر السعودية"
                                                                    message:nil
                                                             preferredStyle:UIAlertControllerStyleActionSheet];
    [menu addAction:[UIAlertAction actionWithTitle:@"وين أطلع هالويكند؟" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        if (!self->_app.locationServices.lastKnownLocation && !self->_app.locationServices.denied)
            [self->_app.locationServices start];
        CLLocation *origin = self->_app.locationServices.lastKnownLocation;
        if (!origin)
        {
            UIAlertController *needLocation = [UIAlertController alertControllerWithTitle:@"نحتاج موقعك"
                message:@"فعّل الموقع الدقيق ثم افتح الاقتراحات مرة ثانية." preferredStyle:UIAlertControllerStyleAlert];
            [needLocation addAction:[UIAlertAction actionWithTitle:@"تم" style:UIAlertActionStyleCancel handler:nil]];
            dispatch_async(dispatch_get_main_queue(), ^{ [root presentViewController:needLocation animated:YES completion:nil]; });
            return;
        }
        NSArray<OAFavoriteItem *> *allPlaces = [OAFavoritesHelper getFavoriteItems];
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            NSMutableArray<NSDictionary *> *nearby = [NSMutableArray array];
            for (OAFavoriteItem *item in allPlaces)
            {
                NSString *name = [item getName];
                NSString *kind = BarPlaceKind(name);
                if (!kind || ![[item getCategory] hasPrefix:@"بر "]) continue;
                CLLocation *point = [[CLLocation alloc] initWithLatitude:[item getLatitude] longitude:[item getLongitude]];
                double km = [origin distanceFromLocation:point] / 1000.0;
                if (km >= 5 && km <= 250)
                    [nearby addObject:@{@"item": item, @"kind": kind, @"km": @(km)}];
            }
            [nearby sortUsingComparator:^NSComparisonResult(NSDictionary *a, NSDictionary *b) {
                return [a[@"km"] compare:b[@"km"]];
            }];
            NSMutableArray<NSDictionary *> *chosen = [NSMutableArray array];
            NSMutableDictionary<NSString *, NSNumber *> *counts = [NSMutableDictionary dictionary];
            NSMutableSet<NSString *> *seen = [NSMutableSet set];
            for (NSDictionary *place in nearby)
            {
                NSString *kind = place[@"kind"];
                OAFavoriteItem *item = place[@"item"];
                NSString *key = [NSString stringWithFormat:@"%@|%.3f|%.3f", [item getName],
                    [item getLatitude], [item getLongitude]];
                if ([seen containsObject:key]) continue;
                if (counts[kind].integerValue >= 2) continue;
                [chosen addObject:place];
                [seen addObject:key];
                counts[kind] = @(counts[kind].integerValue + 1);
                if (chosen.count == 8) break;
            }
            dispatch_async(dispatch_get_main_queue(), ^{
                UIAlertController *suggestions = [UIAlertController alertControllerWithTitle:@"طلعات قريبة"
                    message:chosen.count ? @"المسافة خط مستقيم؛ تأكد من حالة الدرب قبل الرحلة."
                        : @"ما لقيت معالم طبيعية ضمن 250 كم من موقعك." preferredStyle:UIAlertControllerStyleActionSheet];
                for (NSDictionary *place in chosen)
                {
                    OAFavoriteItem *item = place[@"item"];
                    NSString *title = [NSString stringWithFormat:@"%@ · %.0f كم", [item getName], [place[@"km"] doubleValue]];
                    [suggestions addAction:[UIAlertAction actionWithTitle:title style:UIAlertActionStyleDefault handler:^(UIAlertAction *selected) {
                        [root.mapPanel moveMapToLat:[item getLatitude] lon:[item getLongitude] zoom:13 withTitle:[item getName]];
                    }]];
                }
                [suggestions addAction:[UIAlertAction actionWithTitle:@"إغلاق" style:UIAlertActionStyleCancel handler:nil]];
                suggestions.popoverPresentationController.sourceView = self->_optionsMenuButton;
                suggestions.popoverPresentationController.sourceRect = self->_optionsMenuButton.bounds;
                [root presentViewController:suggestions animated:YES completion:nil];
            });
        });
    }]];
    [menu addAction:[UIAlertAction actionWithTitle:@"الأقمار الصناعية والدروب" style:UIAlertActionStyleDefault handler:^(UIAlertAction *action) {
        BarSatelliteController *satellite = [[BarSatelliteController alloc] initWithLocation:self->_app.locationServices.lastKnownLocation];
        UINavigationController *navigation = [[UINavigationController alloc] initWithRootViewController:satellite];
        navigation.modalPresentationStyle = UIModalPresentationFullScreen;
        dispatch_async(dispatch_get_main_queue(), ^{ [root presentViewController:navigation animated:YES completion:nil]; });
    }]];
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
    managed = [PROJECT, APP, HUD, ROUTE, CRASH_PROMPT, PLAN_TOOLBARS, MAP_VIEW, INFO, ENTITLEMENTS, ICON]
    if subprocess.check_output([*git, "status", "--porcelain", "--", *managed]) or (checkout / ICON).exists():
        raise ValueError("Use a clean copy of the managed OsmAnd source files")

    app = replace_once((checkout / APP).read_text(encoding="utf-8"), "    [OAFavoritesHelper initFavorites];", PRELOAD)
    app = replace_once(app, "    _webClient = std::make_shared<OAWebClient>();", MAP_PRELOAD)
    app = replace_once(app, '#import "OAResourcesInstaller.h"', '#import "OAResourcesInstaller.h"\n#import "OAResourcesUIHelper.h"')
    app = replace_once(app, '#import "OAResourcesUIHelper.h"',
                       '#import "OAResourcesUIHelper.h"\n#import <CommonCrypto/CommonDigest.h>')
    app = replace_once(app, '@implementation OsmAndAppImpl', places_refresh_source() + '@implementation OsmAndAppImpl')
    app = replace_once(app, '- (void)startRepositoryUpdateAsync:(BOOL)async', MAP_REFRESH + '- (void)startRepositoryUpdateAsync:(BOOL)async')
    app = replace_once(app, '    [OAFavoritesHelper initFavorites];\n    LogStartup(@"favorites initialized");',
                       '    [OAFavoritesHelper initFavorites];\n    LogStartup(@"favorites initialized");\n'
                       '    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 5 * NSEC_PER_SEC), dispatch_get_main_queue(), ^{\n'
                       '        [self barCheckForSaudiMapUpdate];\n'
                       '        [BarPlacesUpdater checkAtPath:self.favoritesPath];\n    });')
    app = replace_once(app, '    [self loadRoutingFiles];', ROUTING_PRELOAD)
    hud = (checkout / HUD).read_text(encoding="utf-8")
    hud = replace_once(hud, '#import "OARootViewController.h"', '#import "OARootViewController.h"\n#import "OAPluginsHelper.h"\n#import "OAMonitoringPlugin.h"')
    hud = replace_once(hud, '#import "OAPluginsHelper.h"', '#import "OAPluginsHelper.h"\n#import "OAFavoritesHelper.h"\n#import "OAFavoriteItem.h"\n#import <MapKit/MapKit.h>')
    hud = replace_once(hud, '@interface OAMapHudViewController ()', BAR_FEATURES + '@interface OAMapHudViewController ()')
    hud = replace_once(hud, '''- (IBAction) onOptionsMenuButtonClicked:(id)sender
{
    self.sidePanelController.recognizesPanGesture = YES;
    [self.sidePanelController showLeftPanelAnimated:YES];
}''', TRIP_MENU)
    crash_prompt = replace_once((checkout / CRASH_PROMPT).read_text(encoding="utf-8"),
        '''    @available(iOS 27.1, *)
    override var preferredVerticalBarBehavior: UIVerticalBarBehavior {
        .disabled
    }

''', "")
    plan_toolbars = replace_once((checkout / PLAN_TOOLBARS).read_text(encoding="utf-8"),
        '''        if #available(iOS 27.1, *) {
            addInteraction(UIHingeInteraction { [weak self] _, update in
                guard let self else { return }
                hasHinge = update.hinge != nil
                updateBackgroundLayers()
            })
        }
''', "")
    map_view = (checkout / MAP_VIEW).read_text(encoding="utf-8")
    unsupported_slope = "        elevationConfiguration.setSlopeAlgorithm(OsmAnd::ElevationConfiguration::SlopeAlgorithm::None);\n"
    if map_view.count(unsupported_slope) != 2:
        raise ValueError("Expected two unsupported terrain slope calls")
    map_view = map_view.replace(unsupported_slope, "")
    files = {
        APP: app.encode("utf-8"), HUD: hud.encode("utf-8"),
        CRASH_PROMPT: crash_prompt.encode("utf-8"),
        PLAN_TOOLBARS: plan_toolbars.encode("utf-8"),
        MAP_VIEW: map_view.encode("utf-8"),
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
