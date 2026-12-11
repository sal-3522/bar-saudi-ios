import java.io.File;
import java.io.RandomAccessFile;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;

import net.osmand.binary.BinaryMapIndexReader;
import net.osmand.data.LatLon;
import net.osmand.router.RoutePlannerFrontEnd;
import net.osmand.router.RoutingConfiguration;
import net.osmand.util.MapUtils;

// Run OsmAnd's open-source Java planner against a local map, with no native or
// network service. Report endpoint offsets so a snap is visible in the result.
public class OfflineRoute {
    private static final double MAX_SNAP_METERS = 35;

    public static void main(String[] args) throws Exception {
        if (args.length != 7) {
            throw new IllegalArgumentException("OBF XML PROFILE START_LAT START_LON END_LAT END_LON");
        }
        var map = new File(args[0]);
        var start = new LatLon(Double.parseDouble(args[3]), Double.parseDouble(args[4]));
        var end = new LatLon(Double.parseDouble(args[5]), Double.parseDouble(args[6]));
        try (var input = Files.newInputStream(Path.of(args[1]));
             var bytes = new RandomAccessFile(map, "r")) {
            var builder = RoutingConfiguration.parseFromInputStream(input);
            if (builder.getRouter(args[2]) == null) {
                throw new IllegalArgumentException("Unrecognized router: " + args[2]);
            }
            var configuration = builder.build(args[2],
                new RoutingConfiguration.RoutingMemoryLimits(512, 512), Map.of());
            var planner = new RoutePlannerFrontEnd();
            RoutePlannerFrontEnd.CALCULATE_MISSING_MAPS = false;
            var reader = new BinaryMapIndexReader(bytes, map);
            var context = planner.buildRoutingContext(configuration, null,
                new BinaryMapIndexReader[]{reader}, RoutePlannerFrontEnd.RouteCalculationMode.NORMAL);
            var result = planner.searchRoute(context, start, end, List.of());
            if (!result.isCorrect() || result.getList().isEmpty()) {
                System.out.println("NO_ROUTE " + result.getError());
                return;
            }
            var segments = result.getList();
            double startOffset = MapUtils.getDistance(start, segments.getFirst().getStartPoint());
            double endOffset = MapUtils.getDistance(end, segments.getLast().getEndPoint());
            if (startOffset > MAX_SNAP_METERS || endOffset > MAX_SNAP_METERS) {
                System.out.printf(java.util.Locale.ROOT, "REJECTED_SNAP start offset %.1f m; end offset %.1f m%n",
                    startOffset, endOffset);
                return;
            }
            System.out.printf(java.util.Locale.ROOT, "ROUTE %.0f m; start offset %.1f m; end offset %.1f m%n",
                segments.stream().mapToDouble(segment -> segment.getDistance()).sum(),
                startOffset, endOffset);
            for (var segment : segments) {
                var way = segment.getObject();
                System.out.printf(java.util.Locale.ROOT, "WAY %d %s surface=%s grade=%s %.0f m%n",
                    way.getId() >> 6, way.getHighway(), way.getValue("surface"),
                    way.getValue("tracktype"), segment.getDistance());
            }
        }
    }
}
