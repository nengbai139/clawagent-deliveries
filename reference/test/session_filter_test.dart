import 'package:flutter_test/flutter_test.dart';
import 'package:trajectory_app/filters/session_filter.dart';
import 'package:trajectory_app/models/session.dart';

Session _session(
  String id, {
  DeviceType? deviceType = DeviceType.phone,
  String? startedAt = '2026-03-15T08:00:00Z',
}) {
  final Map<String, dynamic> json = <String, dynamic>{
    'id': id,
    'title': id,
    'deviceType': deviceType?.name,
    'viewportWidth': 390,
    'trajectory': <Map<String, dynamic>>[],
  };
  if (startedAt != null) json['startedAt'] = startedAt;
  return Session.fromJson(json);
}

void main() {
  test('testFilterByDeviceType', () {
    final List<Session> sessions = <Session>[
      _session('P-1', deviceType: DeviceType.phone),
      _session('T-1', deviceType: DeviceType.tablet),
      _session('D-1', deviceType: DeviceType.desktop),
      _session('U-1', deviceType: null),
    ];
    expect(
      filterSessions(sessions, deviceType: DeviceType.tablet)
          .map((Session s) => s.id)
          .toList(),
      <String>['T-1'],
    );
    expect(filterSessions(sessions).length, 4);
  });

  test('testFilterByTimeRangeInclusiveBoundaries', () {
    final DateTime now = DateTime.utc(2026, 3, 15, 12);
    final List<Session> sessions = <Session>[
      _session('now', startedAt: now.toIso8601String()),
      _session(
        'cut24',
        startedAt: now.subtract(const Duration(hours: 24)).toIso8601String(),
      ),
      _session(
        'before24',
        startedAt: now
            .subtract(const Duration(hours: 24))
            .subtract(const Duration(seconds: 1))
            .toIso8601String(),
      ),
      _session(
        'future',
        startedAt: now.add(const Duration(seconds: 1)).toIso8601String(),
      ),
      _session('null', startedAt: null),
    ];
    expect(
      filterSessions(sessions, timeRange: TimeRange.last24h, now: now)
          .map((Session s) => s.id)
          .toSet(),
      <String>{'now', 'cut24'},
    );
    expect(
      filterSessions(sessions, timeRange: TimeRange.last24h, now: now)
          .any((Session s) => s.id == 'future'),
      isFalse,
    );
    expect(
      filterSessions(sessions, timeRange: TimeRange.all, now: now).length,
      5,
    );
  });
}
