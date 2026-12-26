import 'package:flutter/material.dart';
import 'package:provider/provider.dart';
import '../providers/attendance_provider.dart';

class RadarGaugeCard extends StatelessWidget {
  const RadarGaugeCard({Key? key}) : super(key: key);

  @override
  Widget build(BuildContext context) {
    final attProvider = context.watch<AttendanceProvider>();
    final isInside = attProvider.isInsideGeofence;
    final dist = attProvider.distanceToCampus;
    final maxRadius = attProvider.geofenceConfig?.geoRadiusMeters ?? 150.0;
    final accuracy = attProvider.userCoordinates?.accuracy;

    Color statusColor;
    String statusText;
    IconData statusIcon;

    final isGeofenceEnabled = attProvider.geofenceConfig?.enableSelfAttendance ?? false;
    final officeName = attProvider.geofenceConfig?.locationName;

    if (attProvider.userCoordinates == null) {
      statusColor = Colors.amber;
      statusText = 'Locating GPS...';
      statusIcon = Icons.satellite_alt_rounded;
    } else if (!isGeofenceEnabled) {
      statusColor = const Color(0xFF10B981);
      statusText = officeName != null
          ? 'Geofence disabled by admin ($officeName)'
          : 'Geofence disabled by admin';
      statusIcon = Icons.public_rounded;
    } else if (isInside) {
      statusColor = const Color(0xFF10B981);
      statusText = officeName != null ? 'Inside $officeName Perimeter' : 'Inside Campus Perimeter';
      statusIcon = Icons.check_circle_rounded;
    } else {
      statusColor = const Color(0xFFEF4444);
      statusText = officeName != null ? 'Outside $officeName Perimeter' : 'Outside Campus Perimeter';
      statusIcon = Icons.cancel_rounded;
    }

    final isDark = Theme.of(context).brightness == Brightness.dark;

    return Container(
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: isDark ? const Color(0xFF161B22) : Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(
          color: statusColor.withOpacity(isDark ? 0.35 : 0.45),
          width: 1.5,
        ),
        boxShadow: [
          BoxShadow(
            color: statusColor.withOpacity(0.08),
            blurRadius: 16,
            offset: const Offset(0, 4),
          ),
        ],
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.radar_rounded, color: statusColor, size: 20),
                  const SizedBox(width: 8),
                  Text(
                    'Campus Geofence Radar',
                    style: TextStyle(
                      color: isDark ? Colors.white : const Color(0xFF0F172A),
                      fontWeight: FontWeight.w700,
                      fontSize: 14.5,
                    ),
                  ),
                ],
              ),
              const SizedBox(width: 8),
              Flexible(
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                  decoration: BoxDecoration(
                    color: statusColor.withOpacity(0.15),
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: statusColor.withOpacity(0.4)),
                  ),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(statusIcon, color: statusColor, size: 14),
                      const SizedBox(width: 5),
                      Flexible(
                        child: Text(
                          statusText,
                          overflow: TextOverflow.ellipsis,
                          maxLines: 1,
                          style: TextStyle(
                            color: statusColor,
                            fontWeight: FontWeight.w700,
                            fontSize: 11.5,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          Row(
            children: [
              Expanded(
                child: _buildMetricTile(
                  isDark: isDark,
                  label: 'CAMPUS DISTANCE',
                  value: dist != null ? '${dist.toStringAsFixed(1)} m' : '-- m',
                  subLabel: 'Max allowed: ${maxRadius.toStringAsFixed(0)}m',
                  valueColor: isInside ? const Color(0xFF10B981) : (isDark ? Colors.white : const Color(0xFF0F172A)),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: _buildMetricTile(
                  isDark: isDark,
                  label: 'GPS ACCURACY',
                  value: accuracy != null ? '± ${accuracy.toStringAsFixed(1)} m' : '± -- m',
                  subLabel: 'Native Hardware GPS',
                  valueColor: (accuracy != null && accuracy <= 50.0)
                      ? const Color(0xFF10B981)
                      : const Color(0xFFF59E0B),
                ),
              ),
            ],
          ),
          if (attProvider.geofenceStatusMessage != null) ...[
            const SizedBox(height: 10),
            Text(
              attProvider.geofenceStatusMessage!,
              style: TextStyle(
                color: isDark ? Colors.white.withOpacity(0.7) : const Color(0xFF475569),
                fontSize: 12,
                height: 1.3,
              ),
            ),
          ],
          const SizedBox(height: 10),
          Row(
            mainAxisAlignment: MainAxisAlignment.end,
            children: [
              OutlinedButton.icon(
                style: OutlinedButton.styleFrom(
                  foregroundColor: isDark ? const Color(0xFF818CF8) : const Color(0xFF4F46E5),
                  side: BorderSide(
                    color: (isDark ? const Color(0xFF818CF8) : const Color(0xFF4F46E5)).withOpacity(0.35),
                  ),
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
                  minimumSize: const Size(0, 32),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
                ),
                onPressed: attProvider.isRefreshingLocation
                    ? null
                    : () async {
                        final res = await attProvider.refreshLocationManual();
                        if (!context.mounted) return;
                        final ok = res['success'] == true;
                        final msg = (res['message'] ?? '').toString();
                        ScaffoldMessenger.of(context).showSnackBar(
                          SnackBar(
                            content: Text(msg),
                            backgroundColor: ok ? const Color(0xFF059669) : const Color(0xFFD97706),
                            duration: const Duration(seconds: 3),
                          ),
                        );
                      },
                icon: attProvider.isRefreshingLocation
                    ? const SizedBox(
                        width: 13,
                        height: 13,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : const Icon(Icons.my_location_rounded, size: 15),
                label: Text(
                  attProvider.isRefreshingLocation ? 'Refreshing GPS...' : 'Refresh Location',
                  style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildMetricTile({
    required bool isDark,
    required String label,
    required String value,
    required String subLabel,
    required Color valueColor,
  }) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: isDark ? const Color(0xFF0D1117) : const Color(0xFFF1F5F9),
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: isDark ? Colors.white.withOpacity(0.06) : const Color(0xFFE2E8F0)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            label,
            style: TextStyle(
              color: isDark ? Colors.white.withOpacity(0.5) : const Color(0xFF64748B),
              fontSize: 10.5,
              fontWeight: FontWeight.w600,
              letterSpacing: 0.5,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            value,
            style: TextStyle(
              color: valueColor,
              fontSize: 16,
              fontWeight: FontWeight.w800,
            ),
          ),
          const SizedBox(height: 2),
          Text(
            subLabel,
            style: TextStyle(
              color: isDark ? Colors.white.withOpacity(0.4) : const Color(0xFF94A3B8),
              fontSize: 10.5,
            ),
          ),
        ],
      ),
    );
  }
}
