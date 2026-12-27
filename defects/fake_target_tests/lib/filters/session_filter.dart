import '../models/session.dart';

enum TimeRange { all, last24h, last7d, last30d }

/// 按设备类型与时间范围筛选会话（待实现）。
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
  // TODO: 实现设备类型与时间范围筛选。
  return List<Session>.of(sessions);
}
