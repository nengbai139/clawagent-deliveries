import '../models/session.dart';

enum TimeRange { all, last24h, last7d, last30d }

Duration? timeRangeDuration(TimeRange range) =>
    switch (range) {
      TimeRange.all => null,
      TimeRange.last24h => const Duration(hours: 24),
      TimeRange.last7d => const Duration(days: 7),
      TimeRange.last30d => const Duration(days: 30),
    };

/// 替代正确实现：先用候选列表，再按窗口过滤。
List<Session> filterSessions(
  List<Session> sessions, {
  DeviceType? deviceType,
  TimeRange timeRange = TimeRange.all,
  DateTime? now,
}) {
  final List<Session> byDevice = deviceType == null
      ? List<Session>.of(sessions)
      : sessions.where((Session s) => s.deviceType == deviceType).toList();
  final Duration? window = timeRangeDuration(timeRange);
  if (window == null) return byDevice;
  final DateTime end = (now ?? DateTime.now()).toUtc();
  final DateTime start = end.subtract(window);
  return byDevice.where((Session s) {
    final DateTime? at = s.startedAt?.toUtc();
    if (at == null) return false;
    return !at.isBefore(start) && !at.isAfter(end);
  }).toList(growable: false);
}
