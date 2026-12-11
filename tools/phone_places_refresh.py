"""Objective-C source for a bounded, Wi-Fi-only refresh of public place exports."""

from build_desert_places import REGIONS


def objc_string(value):
    return '@"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'


def source():
    entries = ",\n        ".join(
        "@{ @\"region\": %s, @\"id\": %s, @\"file\": %s, @\"bundleFile\": @\"favorites-%02d.gpx\" }"
        % (objc_string(region), objc_string(map_id), objc_string("favorites-بر " + region + ".gpx"), number)
        for number, (region, map_id) in enumerate(REGIONS.items(), 1)
    )
    return SOURCE.replace("__SOURCES__", entries)


SOURCE = r'''@interface BarKMLPoints : NSObject <NSXMLParserDelegate>
@property (nonatomic) NSMutableArray<NSDictionary<NSString *, NSString *> *> *points;
@property (nonatomic) NSMutableString *text;
@property (nonatomic) NSString *name;
@property (nonatomic) NSString *coordinates;
@property (nonatomic) NSInteger depth;
@property (nonatomic) NSInteger placemarkDepth;
@property (nonatomic) NSInteger pointDepth;
@property (nonatomic) NSInteger nameDepth;
@property (nonatomic) NSInteger coordinateDepth;
@end

@implementation BarKMLPoints
- (instancetype)init
{
    if (self = [super init]) _points = [NSMutableArray array];
    return self;
}
- (void)parser:(NSXMLParser *)parser didStartElement:(NSString *)element namespaceURI:(NSString *)namespaceURI
    qualifiedName:(NSString *)qualifiedName attributes:(NSDictionary<NSString *, NSString *> *)attributes
{
    _depth++;
    if ([element isEqualToString:@"Placemark"])
    {
        _placemarkDepth = _depth; _pointDepth = 0; _name = nil; _coordinates = nil;
    }
    else if (_placemarkDepth && [element isEqualToString:@"Point"])
        _pointDepth = _depth;
    else if (_placemarkDepth && [element isEqualToString:@"name"] && _depth == _placemarkDepth + 1)
    {
        _nameDepth = _depth; _text = [NSMutableString string];
    }
    else if (_pointDepth && [element isEqualToString:@"coordinates"])
    {
        _coordinateDepth = _depth; _text = [NSMutableString string];
    }
}
- (void)parser:(NSXMLParser *)parser foundCharacters:(NSString *)string
{
    if (_text) [_text appendString:string];
}
- (void)parser:(NSXMLParser *)parser didEndElement:(NSString *)element namespaceURI:(NSString *)namespaceURI
    qualifiedName:(NSString *)qualifiedName
{
    if (_nameDepth == _depth && [element isEqualToString:@"name"])
    { _name = [_text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        _nameDepth = 0; _text = nil; }
    else if (_coordinateDepth == _depth && [element isEqualToString:@"coordinates"])
    { _coordinates = [_text stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        _coordinateDepth = 0; _text = nil; }
    else if (_pointDepth == _depth && [element isEqualToString:@"Point"])
        _pointDepth = 0;
    else if (_placemarkDepth == _depth && [element isEqualToString:@"Placemark"])
    {
        NSArray<NSString *> *parts = [_coordinates componentsSeparatedByString:@","];
        if (_name.length && parts.count >= 2 && _points.count < 50000)
        {
            double lon = [parts[0] doubleValue], lat = [parts[1] doubleValue];
            if (isfinite(lat) && isfinite(lon) && lat >= 15 && lat <= 34 && lon >= 34 && lon <= 56)
                [_points addObject:@{@"name": _name, @"lat": [@(lat) stringValue], @"lon": [@(lon) stringValue]}];
        }
        _placemarkDepth = 0; _pointDepth = 0; _text = nil;
    }
    _depth--;
}
@end

static NSString *BarXML(NSString *value)
{
    NSString *escaped = [value stringByReplacingOccurrencesOfString:@"&" withString:@"&amp;"];
    escaped = [escaped stringByReplacingOccurrencesOfString:@"<" withString:@"&lt;"];
    escaped = [escaped stringByReplacingOccurrencesOfString:@">" withString:@"&gt;"];
    escaped = [escaped stringByReplacingOccurrencesOfString:@"\"" withString:@"&quot;"];
    return [escaped stringByReplacingOccurrencesOfString:@"'" withString:@"&apos;"];
}

static NSString *BarDigest(NSData *data)
{
    if (!data) return nil;
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(data.bytes, (CC_LONG)data.length, digest);
    NSMutableString *result = [NSMutableString string];
    for (int i = 0; i < CC_SHA256_DIGEST_LENGTH; i++) [result appendFormat:@"%02x", digest[i]];
    return result;
}

@interface BarPlacesUpdater : NSObject
+ (void)checkAtPath:(NSString *)favoritesPath;
@end

@implementation BarPlacesUpdater
+ (NSArray<NSDictionary<NSString *, NSString *> *> *)sources
{
    return @[
        __SOURCES__
    ];
}
+ (NSData *)gpxFor:(BarKMLPoints *)kml source:(NSDictionary<NSString *, NSString *> *)source
{
    NSString *group = [@"بر " stringByAppendingString:source[@"region"]];
    NSMutableString *xml = [NSMutableString stringWithFormat:
        @"<?xml version=\"1.0\" encoding=\"utf-8\"?><gpx version=\"1.1\" creator=\"Bar Saudi\" xmlns=\"http://www.topografix.com/GPX/1/1\" xmlns:osmand=\"https://osmand.net\"><metadata><name>%@</name><desc>الخرائط البرية © تطبيق الخرائط السياحية 2022</desc><link href=\"https://www.google.com/maps/d/viewer?mid=%@\"/></metadata>",
        BarXML(group), BarXML(source[@"id"])];
    for (NSDictionary<NSString *, NSString *> *point in kml.points)
        [xml appendFormat:@"<wpt lat=\"%@\" lon=\"%@\"><name>%@</name><type>%@</type><extensions><osmand:hidden>true</osmand:hidden></extensions></wpt>",
            point[@"lat"], point[@"lon"], BarXML(point[@"name"]), BarXML(group)];
    [xml appendFormat:@"<extensions><osmand:points_groups><osmand:group name=\"%@\" hidden=\"true\"/></osmand:points_groups></extensions></gpx>", BarXML(group)];
    return [xml dataUsingEncoding:NSUTF8StringEncoding];
}
+ (void)refresh:(NSArray<NSDictionary<NSString *, NSString *> *> *)sources index:(NSUInteger)index
    path:(NSString *)path session:(NSURLSession *)session changed:(BOOL)changed
{
    if (index >= sources.count)
    {
        [session finishTasksAndInvalidate];
        if (changed) dispatch_async(dispatch_get_main_queue(), ^{ [OAFavoritesHelper loadFavorites]; });
        return;
    }
    NSDictionary<NSString *, NSString *> *entry = sources[index];
    NSString *destination = [path stringByAppendingPathComponent:entry[@"file"]];
    NSString *digestKey = [@"BarSaudiFavDigest-" stringByAppendingString:entry[@"file"]];
    NSString *dateKey = [@"BarSaudiFavCheck-" stringByAppendingString:entry[@"file"]];
    NSUserDefaults *defaults = NSUserDefaults.standardUserDefaults;
    NSDate *last = [defaults objectForKey:dateKey];
    if ([last isKindOfClass:NSDate.class] && [NSDate.date timeIntervalSinceDate:last] < 72 * 60 * 60)
    { [self refresh:sources index:index + 1 path:path session:session changed:changed]; return; }
    NSData *current = [NSData dataWithContentsOfFile:destination];
    if (!current)
    { NSLog(@"Bar Saudi: missing favorites %@", destination); [self refresh:sources index:index + 1 path:path session:session changed:changed]; return; }
    NSString *knownDigest = [defaults stringForKey:digestKey];
    if (!knownDigest)
    {
        NSString *seed = [NSBundle.mainBundle pathForResource:entry[@"bundleFile"].stringByDeletingPathExtension
            ofType:@"gpx" inDirectory:@"BarSaudiOffline/favorites"];
        if ([BarDigest([NSData dataWithContentsOfFile:seed]) isEqualToString:BarDigest(current)])
        { knownDigest = BarDigest(current); [defaults setObject:knownDigest forKey:digestKey]; }
    }
    if (!knownDigest || ![knownDigest isEqualToString:BarDigest(current)])
    {
        NSLog(@"Bar Saudi: kept locally changed favorites %@", entry[@"file"]);
        [defaults setObject:NSDate.date forKey:dateKey];
        [self refresh:sources index:index + 1 path:path session:session changed:changed];
        return;
    }
    NSURLComponents *url = [NSURLComponents componentsWithString:@"https://www.google.com/maps/d/kml"];
    url.queryItems = @[[NSURLQueryItem queryItemWithName:@"mid" value:entry[@"id"]],
        [NSURLQueryItem queryItemWithName:@"forcekml" value:@"1"]];
    [[session dataTaskWithURL:url.URL completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
        NSInteger code = [(NSHTTPURLResponse *)response statusCode];
        if (error || code != 200 || data.length == 0 || data.length > 16 * 1024 * 1024)
        {
            NSLog(@"Bar Saudi: place refresh failed for %@: %@ (%ld)", entry[@"region"], error, (long)code);
            [self refresh:sources index:index + 1 path:path session:session changed:changed];
            return;
        }
        BarKMLPoints *places = [[BarKMLPoints alloc] init];
        NSXMLParser *parser = [[NSXMLParser alloc] initWithData:data];
        parser.delegate = places;
        if (![parser parse] || places.points.count < 20 || places.points.count >= 50000)
        {
            NSLog(@"Bar Saudi: invalid place export for %@: %@", entry[@"region"], parser.parserError);
            [self refresh:sources index:index + 1 path:path session:session changed:changed];
            return;
        }
        NSData *fresh = [self gpxFor:places source:entry];
        NSData *latestLocal = [NSData dataWithContentsOfFile:destination];
        if (![BarDigest(latestLocal) isEqualToString:knownDigest])
        {
            NSLog(@"Bar Saudi: favorites changed during refresh; kept local copy %@", entry[@"file"]);
            [self refresh:sources index:index + 1 path:path session:session changed:changed];
            return;
        }
        if ([BarDigest(fresh) isEqualToString:knownDigest])
        {
            [defaults setObject:NSDate.date forKey:dateKey];
            [self refresh:sources index:index + 1 path:path session:session changed:changed];
            return;
        }
        NSString *pending = [destination stringByAppendingString:@".pending"];
        NSError *writeError = nil;
        if (![fresh writeToFile:pending options:NSDataWritingAtomic error:&writeError])
        {
            NSLog(@"Bar Saudi: could not stage places: %@", writeError);
            [self refresh:sources index:index + 1 path:path session:session changed:changed];
            return;
        }
        NSError *replaceError = nil;
        BOOL replaced = [[NSFileManager.defaultManager replaceItemAtURL:[NSURL fileURLWithPath:destination]
            withItemAtURL:[NSURL fileURLWithPath:pending] backupItemName:nil options:0
            resultingItemURL:nil error:&replaceError] != nil;
        [NSFileManager.defaultManager removeItemAtPath:pending error:nil];
        if (!replaced)
        {
            NSLog(@"Bar Saudi: could not replace places: %@", replaceError);
            [self refresh:sources index:index + 1 path:path session:session changed:changed];
            return;
        }
        [defaults setObject:BarDigest(fresh) forKey:digestKey];
        [defaults setObject:NSDate.date forKey:dateKey];
        [self refresh:sources index:index + 1 path:path session:session changed:YES];
    }] resume];
}
+ (void)checkAtPath:(NSString *)favoritesPath
{
    if (!AFNetworkReachabilityManager.sharedManager.isReachableViaWiFi) return;
    NSURLSessionConfiguration *configuration = NSURLSessionConfiguration.defaultSessionConfiguration;
    configuration.allowsCellularAccess = NO;
    configuration.timeoutIntervalForRequest = 40;
    [self refresh:self.sources index:0 path:favoritesPath
        session:[NSURLSession sessionWithConfiguration:configuration] changed:NO];
}
@end

'''
