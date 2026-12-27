import '../models/session.dart';

enum TimeRange { all, last24h, last7d, last30d }

Duration? timeRangeDuration(TimeRange range) {
  switch (range) {
    case TimeRange.all:
      return null;
    case TimeRange.last24h:
      return const Duration(hours: 24);
    case TimeRange.last7d:
      return const Duration(days: 7);
    case TimeRange.last30d:
      return const Duration(days: 30);
  }
}

/// 按设备类型与时间范围筛选会话。
///
/// 时间范围采用闭区间 `[now - duration, now]`（含等于边界）；
/// `startedAt` 为空（缺字段/非法）的记录不匹配任何时间范围，
/// 但在 [TimeRange.all] 下仍保留。
List<Session> filterSessions(
  List<Session> sessions, {
  DeviceType? deviceType,
  TimeRange timeRange = TimeRange.all,
  DateTime? now,
}) {
  final effectiveNow = (now ?? DateTime.now()).toUtc();
  final duration = timeRangeDuration(timeRange);
  final cutoff = duration == null ? null : effectiveNow.subtract(duration);

  return sessions.where((session) {
    if (deviceType != null && session.deviceType != deviceType) {
      return false;
    }
    if (cutoff != null) {
      final startedAt = session.startedAt?.toUtc();
      if (startedAt == null) return false;
      if (startedAt.isBefore(cutoff) || startedAt.isAfter(effectiveNow)) {
        return false;
      }
    }
    return true;
  }).toList(growable: false);
}
