import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trajectory_app/api/mock_api_client.dart';
import 'package:trajectory_app/filters/session_filter.dart';
import 'package:trajectory_app/models/session.dart';
import 'package:trajectory_app/pages/session_list_page.dart';

void main() {
  test('testModelParsesSeedRecord', () {
    final session = Session.fromJson({
      'id': 'S-001',
      'title': '手机端轨迹',
      'deviceType': 'phone',
      'viewportWidth': 390,
      'startedAt': '2026-03-15T08:00:00Z',
      'trajectory': [
        {'x': 1, 'y': 2, 't': 0},
      ],
    });
    expect(session.isValid, isTrue);
    expect(session.deviceType, DeviceType.phone);
    expect(session.viewportWidth, 390);
    expect(session.trajectory.length, 1);
  });

  testWidgets('testSkeletonPageRenders', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: SessionListPage(apiClient: MockApiClient()),
      ),
    );
    expect(find.text('用户轨迹 · 跨端采集'), findsOneWidget);
    expect(find.textContaining('TODO'), findsOneWidget);
    // 保证公开符号可被引用（初始骨架尚未实现筛选）。
    expect(TimeRange.values.length, 4);
    expect(filterSessions(const <Session>[]), isEmpty);
  });
}
