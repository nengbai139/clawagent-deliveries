import 'package:flutter_test/flutter_test.dart';
import 'package:trajectory_app/api/mock_api_client.dart';
import 'package:trajectory_app/models/session.dart';

Map<String, dynamic> _validJson({String id = 'S-1'}) => <String, dynamic>{
      'id': id,
      'title': '示例轨迹',
      'deviceType': 'phone',
      'viewportWidth': 390,
      'startedAt': '2026-03-15T08:00:00Z',
      'trajectory': <Map<String, dynamic>>[
        <String, dynamic>{'x': 1, 'y': 2, 't': 0},
      ],
    };

void main() {
  test('testSessionFromJsonValidAndInvalid', () {
    final Session valid = Session.fromJson(_validJson());
    expect(valid.isValid, isTrue);
    expect(valid.deviceType, DeviceType.phone);
    expect(valid.viewportWidth, 390);
    expect(valid.trajectory.length, 1);

    final Session badWidth = Session.fromJson(_validJson()..['viewportWidth'] = 'abc');
    expect(badWidth.viewportWidth, 0.0);
    expect(badWidth.isValid, isFalse);
    expect(badWidth.validationErrors, contains('invalid_viewport_width'));

    final Session outOfRange = Session.fromJson(_validJson()..['viewportWidth'] = 30000);
    expect(outOfRange.viewportWidth, 30000);
    expect(outOfRange.isValid, isFalse);
    expect(outOfRange.validationErrors, contains('invalid_viewport_width'));
  });

  test('testSessionFromJsonMissingFields', () {
    final Session session = Session.fromJson(<String, dynamic>{});
    expect(session.id, '');
    expect(session.deviceType, isNull);
    expect(session.viewportWidth, 0.0);
    expect(session.startedAt, isNull);
    expect(session.trajectory, isEmpty);
    expect(session.isValid, isFalse);
    expect(
      session.validationErrors,
      containsAll(<String>[
        'missing_id',
        'missing_device_type',
        'invalid_viewport_width',
        'invalid_started_at',
        'invalid_trajectory',
      ]),
    );
  });

  test('testMockApiClientSeedAndErrors', () async {
    final List<Session> seeds = await MockApiClient().fetchSessions();
    expect(seeds.length, 12);
    expect(seeds.where((Session s) => !s.isValid).map((Session s) => s.id),
        <String>{'S-011', 'S-012'});

    final List<Session> custom = await MockApiClient(
      rawJson: '[{"id":"C-1","title":"x","deviceType":"desktop",'
          '"viewportWidth":1440,"startedAt":"2026-03-15T08:00:00Z",'
          '"trajectory":[]}]',
    ).fetchSessions();
    expect(custom.single.id, 'C-1');
    expect(custom.single.deviceType, DeviceType.desktop);

    await expectLater(
      MockApiClient(rawJson: '{bad').fetchSessions(),
      throwsA(isA<ApiException>()),
    );
    final MockApiClient flaky = MockApiClient(failTimes: 1, rawJson: '[]');
    await expectLater(flaky.fetchSessions(), throwsA(isA<ApiException>()));
    expect(await flaky.fetchSessions(), isEmpty);
  });
}
