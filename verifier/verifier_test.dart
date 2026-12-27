import 'dart:convert';
import 'dart:io';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trajectory_app/api/mock_api_client.dart';
import 'package:trajectory_app/filters/session_filter.dart';
import 'package:trajectory_app/models/session.dart';
import 'package:trajectory_app/pages/session_detail_page.dart';
import 'package:trajectory_app/pages/session_list_page.dart';

/// 独立 verifier：只依赖被测工程的公开契约（模型 / MockApiClient / 页面 /
/// 公开 Key），不读取私有实现名，也不执行被测工程自带的测试。
///
/// 覆盖三组断言：[功能]、[回归]、[边界]；其中 [功能] 含交互与性能检查。

final DateTime _fixedNow = DateTime.utc(2026, 3, 15, 12, 0, 0);

Future<void> _settle(WidgetTester tester) async {
  await tester.pumpAndSettle(
    const Duration(milliseconds: 50),
    EnginePhase.sendSemanticsUpdate,
    const Duration(seconds: 5),
  );
}

Future<void> _pumpApp(
  WidgetTester tester,
  Widget home, {
  Size size = const Size(1240, 2000),
  EdgeInsets padding = EdgeInsets.zero,
  bool settle = true,
}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1.0;
  addTearDown(() {
    tester.view.resetPhysicalSize();
    tester.view.resetDevicePixelRatio();
  });
  await tester.pumpWidget(
    MaterialApp(
      key: UniqueKey(),
      theme: ThemeData(useMaterial3: true),
      builder: (BuildContext context, Widget? child) {
        final MediaQueryData media = MediaQuery.of(context);
        return MediaQuery(
          data: media.copyWith(padding: padding, viewPadding: padding),
          child: child ?? const SizedBox.shrink(),
        );
      },
      home: home,
    ),
  );
  if (settle) {
    await _settle(tester);
  }
}

Finder _allCards() => find.byWidgetPredicate((Widget widget) {
      final Key? key = widget.key;
      return key is ValueKey<String> && key.value.startsWith('session-card-');
    });

List<String> _cardIds(WidgetTester tester) {
  final Finder finder = _allCards();
  final List<String> ids = <String>[];
  for (final Element element in finder.evaluate()) {
    final ValueKey<String> key = element.widget.key! as ValueKey<String>;
    ids.add(key.value.substring('session-card-'.length));
  }
  return ids;
}

int _columnsFromGeometry(WidgetTester tester) {
  final Finder finder = _allCards();
  final int count = finder.evaluate().length;
  if (count == 0) return 0;
  final List<Rect> rects = <Rect>[];
  for (var i = 0; i < count; i++) {
    rects.add(tester.getRect(finder.at(i)));
  }
  final double minTop = rects.map((Rect r) => r.top).reduce(math.min);
  final List<Rect> firstRow =
      rects.where((Rect r) => (r.top - minTop).abs() <= 2.0).toList()
        ..sort((Rect a, Rect b) => a.left.compareTo(b.left));
  for (var i = 0; i + 1 < firstRow.length; i++) {
    expect(
      firstRow[i].right,
      lessThanOrEqualTo(firstRow[i + 1].left + 1.0),
      reason: '首行卡片横向重叠: ${firstRow[i]} vs ${firstRow[i + 1]}',
    );
  }
  return firstRow.length;
}

Future<int> _measureColumns(
  WidgetTester tester,
  int width, {
  double height = 900,
  EdgeInsets padding = EdgeInsets.zero,
  String? rawJson,
  DateTime? now,
}) async {
  await _pumpApp(
    tester,
    SessionListPage(
      apiClient: MockApiClient(rawJson: rawJson),
      now: now,
    ),
    size: Size(width.toDouble(), height),
    padding: padding,
  );
  return _columnsFromGeometry(tester);
}

String _textOfKey(WidgetTester tester, String key) {
  final Finder finder = find.byKey(Key(key));
  expect(finder, findsOneWidget, reason: '缺少 Key($key)');
  final Widget widget = tester.widget(finder);
  if (widget is Text) return widget.data ?? '';
  final Finder descendant =
      find.descendant(of: finder, matching: find.byType(Text));
  expect(descendant, findsWidgets, reason: 'Key($key) 内没有 Text');
  return descendant
      .evaluate()
      .map((Element e) => (e.widget as Text).data ?? '')
      .join();
}

List<Map<String, dynamic>> _seedRows() {
  final String raw = File('assets/data/sessions.json').readAsStringSync();
  final dynamic decoded = jsonDecode(raw);
  expect(decoded, isA<List<dynamic>>(), reason: 'sessions.json 根节点应为数组');
  return (decoded as List<dynamic>)
      .map((dynamic e) => Map<String, dynamic>.from(e as Map))
      .toList();
}

Map<String, dynamic> _row({
  required String id,
  String? title,
  Object? deviceType = 'phone',
  Object? viewportWidth = 390,
  Object? startedAt = '2026-03-15T08:00:00Z',
  Object? trajectory,
  bool includeDeviceType = true,
  bool includeViewport = true,
  bool includeStartedAt = true,
  bool includeTrajectory = true,
}) {
  final Map<String, dynamic> map = <String, dynamic>{'id': id};
  if (title != null) map['title'] = title;
  if (includeDeviceType) map['deviceType'] = deviceType;
  if (includeViewport) map['viewportWidth'] = viewportWidth;
  if (includeStartedAt) map['startedAt'] = startedAt;
  if (includeTrajectory) {
    map['trajectory'] = trajectory ??
        <Map<String, dynamic>>[
          <String, dynamic>{'x': 1, 'y': 2, 't': 0},
        ];
  }
  return map;
}

Set<String> _rawFilterIds(
  List<Map<String, dynamic>> rows, {
  String? device,
  DateTime? now,
  Duration? window,
}) {
  final Set<String> result = <String>{};
  for (final Map<String, dynamic> row in rows) {
    final Object? id = row['id'];
    if (id is! String || id.isEmpty) continue;
    if (device != null && row['deviceType'] != device) continue;
    if (window != null) {
      final Object? rawStart = row['startedAt'];
      final DateTime? started =
          rawStart is String ? DateTime.tryParse(rawStart) : null;
      if (started == null || now == null) continue;
      final DateTime utc = started.toUtc();
      final DateTime cutoff = now.toUtc().subtract(window);
      if (utc.isBefore(cutoff) || utc.isAfter(now.toUtc())) continue;
    }
    result.add(id);
  }
  return result;
}

// ---------------------------------------------------------------------------
// [功能]
// ---------------------------------------------------------------------------

Future<void> functional01SeedAndModelContract() async {
  final List<Map<String, dynamic>> rows = _seedRows();
  expect(rows.length, 12, reason: '种子必须恰好 12 条');
  final List<String> ids =
      rows.map((Map<String, dynamic> r) => r['id'] as String).toList();
  expect(ids.toSet().length, 12, reason: '种子 id 必须唯一');
  final Set<String> deviceTypes =
      rows.map((Map<String, dynamic> r) => r['deviceType']).whereType<String>().toSet();
  expect(deviceTypes, containsAll(<String>['phone', 'tablet', 'desktop']));
  expect(
    rows.where((Map<String, dynamic> r) => r['deviceType'] is! String).length,
    greaterThanOrEqualTo(1),
    reason: '种子应含缺设备类型的记录',
  );
  expect(
    rows.where((Map<String, dynamic> r) {
      final Object? w = r['viewportWidth'];
      final num? n = w is num ? w : (w is String ? num.tryParse(w) : null);
      return n == null || n <= 0 || n > 10000;
    }).length,
    greaterThanOrEqualTo(1),
    reason: '种子应含超界视口宽度记录',
  );

  final Session badWidth = Session.fromJson(_row(id: 'W-1', viewportWidth: 'abc'));
  expect(badWidth.viewportWidth, 0.0);
  expect(badWidth.isValid, isFalse);
  expect(badWidth.validationErrors, contains('invalid_viewport_width'));

  final List<Session> sessions = await MockApiClient().fetchSessions();
  expect(sessions.length, 12);
  expect(sessions.map((Session s) => s.id).toSet(), ids.toSet());
  expect(sessions.where((Session s) => !s.isValid).length,
      greaterThanOrEqualTo(2));
  for (final DeviceType type in DeviceType.values) {
    expect(
      sessions.any((Session s) => s.isValid && s.deviceType == type),
      isTrue,
      reason: '有效记录应覆盖设备类型 ${type.name}',
    );
  }
  final Session s11 = sessions.firstWhere((Session s) => s.id == 'S-011');
  expect(s11.deviceType, isNull);
  expect(s11.startedAt, isNull);
  expect(s11.isValid, isFalse);
  expect(
    s11.validationErrors,
    containsAll(<String>['missing_device_type', 'invalid_started_at']),
  );
  final Session s12 = sessions.firstWhere((Session s) => s.id == 'S-012');
  expect(s12.viewportWidth, 30000);
  expect(s12.isValid, isFalse);
  expect(s12.validationErrors, contains('invalid_viewport_width'));
}

Future<void> functional02ListRendersTwelveSeedSessions(
    WidgetTester tester) async {
  final List<Map<String, dynamic>> rows = _seedRows();
  final Set<String> expectedIds =
      rows.map((Map<String, dynamic> r) => r['id'] as String).toSet();
  await _pumpApp(
    tester,
    SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
    size: const Size(1240, 2000),
  );
  expect(_cardIds(tester).toSet(), expectedIds);
  expect(find.text('手机端早高峰通勤轨迹'), findsOneWidget);
  expect(find.byKey(const Key('invalid-badge-S-011')), findsOneWidget);
  expect(find.byKey(const Key('invalid-badge-S-012')), findsOneWidget);
  expect(tester.takeException(), isNull);
}

Future<void> functional03ResponsiveColumnBreakpoints(
    WidgetTester tester) async {
  final Map<int, int> cases = <int, int>{320: 1, 900: 2, 1600: 3};
  for (final MapEntry<int, int> entry in cases.entries) {
    final int columns = await _measureColumns(tester, entry.key, height: 900);
    expect(
      columns,
      entry.value,
      reason: 'width=${entry.key} 期望 ${entry.value} 列，实际 $columns',
    );
  }
  expect(tester.takeException(), isNull);
}

Future<void> functional04FilterByDeviceType(WidgetTester tester) async {
  final List<Map<String, dynamic>> rows = _seedRows();
  await _pumpApp(
    tester,
    SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
    size: const Size(1240, 2000),
  );
  for (final String device in <String>['phone', 'tablet', 'desktop']) {
    await tester.tap(find.byKey(Key('device-filter-$device')));
    await _settle(tester);
    expect(
      _cardIds(tester).toSet(),
      _rawFilterIds(rows, device: device),
      reason: 'device=$device 筛选结果不符',
    );
  }
  await tester.tap(find.byKey(const Key('device-filter-all')));
  await _settle(tester);
  expect(_cardIds(tester).toSet(),
      rows.map((Map<String, dynamic> r) => r['id'] as String).toSet());
  expect(tester.takeException(), isNull);
}

Future<void> functional05FilterByTimeRange(WidgetTester tester) async {
  final DateTime now = DateTime.utc(2026, 3, 15, 12);
  final List<Map<String, dynamic>> rows = <Map<String, dynamic>>[
    _row(
      id: 'T-NOW',
      deviceType: 'phone',
      startedAt: now.toIso8601String(),
    ),
    _row(
      id: 'T-24H',
      deviceType: 'phone',
      startedAt: now.subtract(const Duration(hours: 24)).toIso8601String(),
    ),
    _row(
      id: 'T-24H-1S',
      deviceType: 'tablet',
      startedAt: now
          .subtract(const Duration(hours: 24))
          .subtract(const Duration(seconds: 1))
          .toIso8601String(),
    ),
    _row(
      id: 'T-7D',
      deviceType: 'tablet',
      startedAt: now.subtract(const Duration(days: 7)).toIso8601String(),
    ),
    _row(
      id: 'T-30D',
      deviceType: 'desktop',
      startedAt: now.subtract(const Duration(days: 30)).toIso8601String(),
    ),
    _row(
      id: 'T-OLD',
      deviceType: 'phone',
      startedAt: now
          .subtract(const Duration(days: 30))
          .subtract(const Duration(seconds: 1))
          .toIso8601String(),
    ),
    _row(
      id: 'T-FUTURE',
      deviceType: 'tablet',
      startedAt: now.add(const Duration(seconds: 1)).toIso8601String(),
    ),
    _row(id: 'T-NULL', deviceType: 'desktop', includeStartedAt: false),
  ];
  final String raw = jsonEncode(rows);
  await _pumpApp(
    tester,
    SessionListPage(
      apiClient: MockApiClient(rawJson: raw),
      now: now,
    ),
    size: const Size(1240, 2000),
  );

  Set<String> expected({String? device, Duration? window}) =>
      _rawFilterIds(rows, device: device, now: now, window: window);

  expect(_cardIds(tester).toSet(), expected());
  await tester.tap(find.byKey(const Key('time-filter-24h')));
  await _settle(tester);
  expect(_cardIds(tester).toSet(),
      expected(window: const Duration(hours: 24)));
  expect(_cardIds(tester).toSet(), <String>{'T-NOW', 'T-24H'});

  await tester.tap(find.byKey(const Key('time-filter-7d')));
  await _settle(tester);
  expect(_cardIds(tester).toSet(), expected(window: const Duration(days: 7)));
  expect(_cardIds(tester).toSet(),
      <String>{'T-NOW', 'T-24H', 'T-24H-1S', 'T-7D'});

  await tester.tap(find.byKey(const Key('time-filter-30d')));
  await _settle(tester);
  expect(_cardIds(tester).toSet(), expected(window: const Duration(days: 30)));

  await tester.tap(find.byKey(const Key('time-filter-all')));
  await _settle(tester);
  expect(_cardIds(tester).toSet(), expected());

  await tester.tap(find.byKey(const Key('device-filter-tablet')));
  await _settle(tester);
  expect(_cardIds(tester).toSet(), expected(device: 'tablet'));
  expect(_cardIds(tester).toSet(),
      <String>{'T-24H-1S', 'T-7D', 'T-FUTURE'});

  await tester.tap(find.byKey(const Key('time-filter-7d')));
  await _settle(tester);
  expect(
    _cardIds(tester).toSet(),
    expected(device: 'tablet', window: const Duration(days: 7)),
  );
  expect(_cardIds(tester).toSet(), <String>{'T-24H-1S', 'T-7D'});

  await tester.tap(find.byKey(const Key('device-filter-all')));
  await _settle(tester);
  expect(_cardIds(tester).toSet(), expected(window: const Duration(days: 7)));

  await tester.tap(find.byKey(const Key('time-filter-all')));
  await _settle(tester);
  expect(_cardIds(tester).toSet(), expected());
  expect(tester.takeException(), isNull);
}

Future<void> functional06NavigateToDetailAndRenderFields(
    WidgetTester tester) async {
  await _pumpApp(
    tester,
    SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
    size: const Size(1240, 2000),
  );
  await tester.tap(find.byKey(const Key('session-card-S-001')));
  await _settle(tester);
  expect(find.byKey(const Key('session-detail-S-001')), findsOneWidget);
  expect(_textOfKey(tester, 'detail-session-id'), 'S-001');
  expect(_textOfKey(tester, 'detail-device-type'), 'phone');
  expect(_textOfKey(tester, 'detail-viewport-width'), '390.0');
  expect(
    _textOfKey(tester, 'detail-started-at'),
    '2026-03-15T08:00:00.000Z',
  );
  expect(_textOfKey(tester, 'detail-trajectory-count'), '3');
  expect(find.byKey(const Key('detail-invalid-badge')), findsNothing);

  await tester.pageBack();
  await _settle(tester);
  expect(_cardIds(tester).length, 12);

  await tester.tap(find.byKey(const Key('session-card-S-011')));
  await _settle(tester);
  expect(_textOfKey(tester, 'detail-device-type'), 'unknown');
  expect(_textOfKey(tester, 'detail-started-at'), 'unknown');
  expect(find.byKey(const Key('detail-invalid-badge')), findsOneWidget);
  expect(tester.takeException(), isNull);
}

Future<void> functional07LoadingErrorRetryInteraction(
    WidgetTester tester) async {
  final MockApiClient client = MockApiClient(
    delay: const Duration(milliseconds: 300),
    failTimes: 1,
  );
  await _pumpApp(
    tester,
    SessionListPage(apiClient: client, now: _fixedNow),
    size: const Size(1240, 2000),
    settle: false,
  );
  await tester.pump();
  expect(find.byKey(const Key('session-list-loading')), findsOneWidget);
  expect(_cardIds(tester), isEmpty);

  await tester.pump(const Duration(milliseconds: 350));
  await tester.pump();
  expect(find.byKey(const Key('session-list-error')), findsOneWidget);
  expect(find.byKey(const Key('session-list-retry')), findsOneWidget);

  await tester.tap(find.byKey(const Key('session-list-retry')));
  await tester.pump();
  expect(find.byKey(const Key('session-list-loading')), findsOneWidget);

  await tester.pump(const Duration(milliseconds: 350));
  await tester.pump();
  expect(find.byKey(const Key('session-list-loading')), findsNothing);
  expect(find.byKey(const Key('session-list-error')), findsNothing);
  expect(_cardIds(tester).length, 12);
  expect(find.byKey(const Key('device-filter-all')), findsOneWidget);
  expect(tester.takeException(), isNull);
}

Future<void> functional08EmptyStateAndMalformedRecordSafety(
    WidgetTester tester) async {
  await _pumpApp(
    tester,
    SessionListPage(
      apiClient: MockApiClient(rawJson: '[]'),
      now: _fixedNow,
    ),
    size: const Size(1240, 900),
  );
  expect(find.byKey(const Key('session-list-empty')), findsOneWidget);
  expect(_cardIds(tester), isEmpty);

  final List<Map<String, dynamic>> rows = <Map<String, dynamic>>[
    _row(
      id: 'M-1',
      title: '缺字段',
      deviceType: null,
      viewportWidth: 'abc',
      includeStartedAt: false,
      includeTrajectory: false,
    ),
    _row(id: 'V-1', title: '正常记录'),
  ];
  await _pumpApp(
    tester,
    SessionListPage(
      apiClient: MockApiClient(rawJson: jsonEncode(rows)),
      now: _fixedNow,
    ),
    size: const Size(1240, 900),
  );
  expect(_cardIds(tester).toSet(), <String>{'M-1', 'V-1'});
  expect(find.byKey(const Key('invalid-badge-M-1')), findsOneWidget);
  expect(find.byKey(const Key('invalid-badge-V-1')), findsNothing);
  await tester.tap(find.byKey(const Key('session-card-M-1')));
  await _settle(tester);
  expect(_textOfKey(tester, 'detail-device-type'), 'unknown');
  expect(_textOfKey(tester, 'detail-viewport-width'), '0.0');
  expect(_textOfKey(tester, 'detail-started-at'), 'unknown');
  expect(_textOfKey(tester, 'detail-trajectory-count'), '0');
  expect(find.byKey(const Key('detail-invalid-badge')), findsOneWidget);
  expect(tester.takeException(), isNull);
}

Future<void> functional09OrientationAndSafeArea(WidgetTester tester) async {
  await _pumpApp(
    tester,
    SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
    size: const Size(800, 400),
    padding: const EdgeInsets.fromLTRB(40, 24, 30, 34),
  );
  expect(_columnsFromGeometry(tester), 2);
  Finder finder = _allCards();
  int count = finder.evaluate().length;
  for (var i = 0; i < count; i++) {
    final Rect rect = tester.getRect(finder.at(i));
    expect(rect.left, greaterThanOrEqualTo(40.0 - 0.5));
    expect(rect.right, lessThanOrEqualTo(800.0 - 30.0 + 0.5));
    expect(rect.top, greaterThanOrEqualTo(24.0 - 0.5));
  }
  expect(tester.takeException(), isNull);

  // 横屏 → 竖屏：同一棵树重新布局。
  tester.view.physicalSize = const Size(400, 800);
  await _settle(tester);
  expect(_columnsFromGeometry(tester), 1);
  finder = _allCards();
  count = finder.evaluate().length;
  for (var i = 0; i < count; i++) {
    final Rect rect = tester.getRect(finder.at(i));
    expect(rect.left, greaterThanOrEqualTo(40.0 - 0.5));
    expect(rect.right, lessThanOrEqualTo(400.0 - 30.0 + 0.5));
    expect(rect.top, greaterThanOrEqualTo(24.0 - 0.5));
  }
  expect(tester.takeException(), isNull);
}

Future<void> functional10AntiGamingCustomFixture(
    WidgetTester tester) async {
  final List<Map<String, dynamic>> rows1 = <Map<String, dynamic>>[
    _row(id: 'X-001', title: '甲', deviceType: 'phone'),
    _row(
      id: 'X-002',
      title: '乙',
      deviceType: 'tablet',
      viewportWidth: '512',
      startedAt: '2026-04-01T10:00:00Z',
      trajectory: <Map<String, dynamic>>[
        <String, dynamic>{'x': 1, 'y': 1, 't': 0},
        <String, dynamic>{'x': 2, 'y': 2, 't': 1},
      ],
    ),
    _row(id: 'X-003', title: '丙', deviceType: 'desktop'),
  ];
  await _pumpApp(
    tester,
    SessionListPage(
      apiClient: MockApiClient(rawJson: jsonEncode(rows1)),
      now: _fixedNow,
    ),
    size: const Size(1240, 900),
  );
  expect(_cardIds(tester).toSet(), <String>{'X-001', 'X-002', 'X-003'});
  expect(find.text('甲'), findsOneWidget);
  await tester.tap(find.byKey(const Key('session-card-X-002')));
  await _settle(tester);
  expect(_textOfKey(tester, 'detail-session-id'), 'X-002');
  expect(_textOfKey(tester, 'detail-device-type'), 'tablet');
  expect(_textOfKey(tester, 'detail-viewport-width'), '512.0');
  expect(
    _textOfKey(tester, 'detail-started-at'),
    '2026-04-01T10:00:00.000Z',
  );
  expect(_textOfKey(tester, 'detail-trajectory-count'), '2');

  final List<Map<String, dynamic>> rows2 = <Map<String, dynamic>>[
    _row(id: 'Y-001', title: '丁', deviceType: 'desktop'),
    _row(id: 'Y-002', title: '戊', deviceType: 'phone'),
  ];
  await _pumpApp(
    tester,
    SessionListPage(
      apiClient: MockApiClient(rawJson: jsonEncode(rows2)),
      now: _fixedNow,
    ),
    size: const Size(1240, 900),
  );
  expect(_cardIds(tester).toSet(), <String>{'Y-001', 'Y-002'});
  expect(find.text('甲'), findsNothing);
  expect(tester.takeException(), isNull);
}

Future<void> functional11PerformanceP95(WidgetTester tester) async {
  final List<Map<String, dynamic>> rows = List<Map<String, dynamic>>.generate(
    60,
    (int i) => _row(
      id: 'P-${i.toString().padLeft(3, '0')}',
      title: '性能会话 $i',
      deviceType: const <String>['phone', 'tablet', 'desktop'][i % 3],
      viewportWidth: 300 + (i % 5) * 100,
      startedAt: DateTime.utc(2026, 3, 15, 8)
          .add(Duration(minutes: i))
          .toIso8601String(),
    ),
  );
  final String raw = jsonEncode(rows);
  tester.view.physicalSize = const Size(1240, 2000);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(() {
    tester.view.resetPhysicalSize();
    tester.view.resetDevicePixelRatio();
  });

  Future<void> renderOnce() async {
    await tester.pumpWidget(
      MaterialApp(
        key: UniqueKey(),
        home: SessionListPage(
          apiClient: MockApiClient(rawJson: raw),
          now: _fixedNow,
        ),
      ),
    );
    await tester.pump();
  }

  for (var i = 0; i < 5; i++) {
    await renderOnce();
  }
  final List<int> samples = <int>[];
  for (var i = 0; i < 100; i++) {
    final Stopwatch watch = Stopwatch()..start();
    await renderOnce();
    watch.stop();
    samples.add(watch.elapsedMicroseconds);
  }
  expect(tester.takeException(), isNull);
  samples.sort();
  final double medianMs = (samples[49] + samples[50]) / 2 / 1000.0;
  final double p95Ms = samples[94] / 1000.0;
  // ignore: avoid_print
  print('[性能] 100 次列表渲染（60 条记录） '
      'median=${medianMs.toStringAsFixed(2)}ms '
      'P95=${p95Ms.toStringAsFixed(2)}ms');
  expect(_allCards(), findsWidgets);
  expect(
    p95Ms,
    lessThan(400.0),
    reason: '列表渲染 P95 帧耗时过高: ${p95Ms.toStringAsFixed(2)}ms',
  );
}

// ---------------------------------------------------------------------------
// [回归]
// ---------------------------------------------------------------------------

Future<void> regression01SeedRecordsIncludingInvalidPreserved(
    WidgetTester tester) async {
  final List<Map<String, dynamic>> rows = _seedRows();
  await _pumpApp(
    tester,
    SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
    size: const Size(1240, 2000),
  );
  final Set<String> ids = _cardIds(tester).toSet();
  expect(ids, rows.map((Map<String, dynamic> r) => r['id'] as String).toSet());
  expect(ids.contains('S-011'), isTrue);
  expect(ids.contains('S-012'), isTrue);
  expect(find.byKey(const Key('invalid-badge-S-011')), findsOneWidget);
  expect(find.byKey(const Key('invalid-badge-S-012')), findsOneWidget);
  final List<Session> sessions = await MockApiClient().fetchSessions();
  expect(
    sessions
        .where((Session s) => !s.isValid)
        .map((Session s) => s.id)
        .toSet(),
    <String>{'S-011', 'S-012'},
  );
}

Future<void> regression02FilterResetRestoresAll(
    WidgetTester tester) async {
  final List<Map<String, dynamic>> rows = _seedRows();
  await _pumpApp(
    tester,
    SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
    size: const Size(1240, 2000),
  );
  await tester.tap(find.byKey(const Key('device-filter-phone')));
  await _settle(tester);
  expect(_cardIds(tester).toSet(), _rawFilterIds(rows, device: 'phone'));

  await tester.tap(find.byKey(const Key('device-filter-all')));
  await _settle(tester);
  expect(_cardIds(tester).length, 12);
  expect(_cardIds(tester).toSet().contains('S-011'), isTrue);

  await tester.tap(find.byKey(const Key('time-filter-7d')));
  await _settle(tester);
  expect(
    _cardIds(tester).toSet(),
    _rawFilterIds(rows, now: _fixedNow, window: const Duration(days: 7)),
  );

  await tester.tap(find.byKey(const Key('time-filter-all')));
  await _settle(tester);
  expect(_cardIds(tester).toSet(),
      rows.map((Map<String, dynamic> r) => r['id'] as String).toSet());
  expect(tester.takeException(), isNull);
}

Future<void> regression03DetailBackPreservesList(
    WidgetTester tester) async {
  await _pumpApp(
    tester,
    SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
    size: const Size(1240, 2000),
  );
  await tester.tap(find.byKey(const Key('device-filter-phone')));
  await _settle(tester);
  final Set<String> phoneIds = _cardIds(tester).toSet();
  expect(phoneIds, isNotEmpty);

  await tester.tap(find.byKey(const Key('session-card-S-001')));
  await _settle(tester);
  expect(find.byKey(const Key('session-detail-S-001')), findsOneWidget);

  await tester.pageBack();
  await _settle(tester);
  expect(_cardIds(tester).toSet(), phoneIds,
      reason: '返回后应保留已有设备筛选状态');

  await tester.tap(find.byKey(const Key('device-filter-all')));
  await _settle(tester);
  expect(_cardIds(tester).length, 12);
  expect(tester.takeException(), isNull);
}

Future<void> regression04ErrorStateAcrossWidths(
    WidgetTester tester) async {
  for (final int width in <int>[320, 1240]) {
    final MockApiClient client = MockApiClient(failTimes: 1);
    await _pumpApp(
      tester,
      SessionListPage(apiClient: client, now: _fixedNow),
      size: Size(width.toDouble(), 900),
      settle: false,
    );
    await tester.pump();
    await tester.pump();
    expect(find.byKey(const Key('session-list-error')), findsOneWidget,
        reason: 'width=$width 首轮应展示错误态');
    expect(find.byKey(const Key('session-list-retry')), findsOneWidget);
    await tester.tap(find.byKey(const Key('session-list-retry')));
    await _settle(tester);
    expect(find.byKey(const Key('session-card-S-001')), findsOneWidget,
        reason: 'width=$width 重试后应恢复列表');
    expect(tester.takeException(), isNull);
  }
}

Future<void> regression05MockApiClientContract() async {
  final List<Session> defaultSessions = await MockApiClient().fetchSessions();
  expect(defaultSessions.length, 12);

  final String customJson =
      jsonEncode(<Map<String, dynamic>>[_row(id: 'C-1'), _row(id: 'C-2')]);
  final List<Session> custom =
      await MockApiClient(rawJson: customJson).fetchSessions();
  expect(custom.map((Session s) => s.id).toList(), <String>['C-1', 'C-2']);

  await expectLater(
    MockApiClient(rawJson: '{bad json').fetchSessions(),
    throwsA(isA<ApiException>()),
  );
  await expectLater(
    MockApiClient(rawJson: '{"a":1}').fetchSessions(),
    throwsA(isA<ApiException>()),
  );

  final List<Session> nonMap =
      await MockApiClient(rawJson: jsonEncode(<dynamic>[123])).fetchSessions();
  expect(nonMap.length, 1);
  expect(nonMap.single.isValid, isFalse);
  expect(nonMap.single.validationErrors, contains('invalid_record'));

  final MockApiClient flaky = MockApiClient(
    failTimes: 2,
    rawJson: jsonEncode(<Map<String, dynamic>>[_row(id: 'F-1')]),
  );
  await expectLater(flaky.fetchSessions(), throwsA(isA<ApiException>()));
  await expectLater(flaky.fetchSessions(), throwsA(isA<ApiException>()));
  final List<Session> third = await flaky.fetchSessions();
  expect(third.single.id, 'F-1');
}

// ---------------------------------------------------------------------------
// [边界]
// ---------------------------------------------------------------------------

Future<void> boundary01ExactBreakpoints(WidgetTester tester) async {
  final Map<int, int> expectations = <int, int>{
    600: 1,
    601: 2,
    1200: 2,
    1201: 3,
  };
  for (final MapEntry<int, int> entry in expectations.entries) {
    final List<int> samples = <int>[];
    for (var i = 0; i < 3; i++) {
      samples.add(await _measureColumns(tester, entry.key, height: 900));
    }
    samples.sort();
    expect(
      samples,
      everyElement(entry.value),
      reason: 'width=${entry.key} 三次采样=$samples，期望 ${entry.value} 列',
    );
    expect(samples[1], entry.value);
  }
  expect(tester.takeException(), isNull);
}

void boundary02ViewportParseFailureZeroInvalid() {
  for (final Object? badWidth in <Object?>[null, 'abc', '', '12.5px', true]) {
    final Session session = Session.fromJson(
      _row(id: 'W-bad', viewportWidth: badWidth),
    );
    expect(session.viewportWidth, 0.0,
        reason: 'viewportWidth=$badWidth 解析失败应按 0 处理');
    expect(session.isValid, isFalse);
    expect(session.validationErrors, contains('invalid_viewport_width'));
  }
  final Session missing = Session.fromJson(
    _row(id: 'W-missing', includeViewport: false),
  );
  expect(missing.viewportWidth, 0.0);
  expect(missing.isValid, isFalse);
  expect(missing.validationErrors, contains('invalid_viewport_width'));

  final Session numericString = Session.fromJson(
    _row(id: 'W-ok', viewportWidth: '390'),
  );
  expect(numericString.viewportWidth, 390.0);
  expect(numericString.isValid, isTrue);
}

Future<void> boundary03ViewportOutOfRangePreservedInvalid(
    WidgetTester tester) async {
  final Map<Object, (double, bool)> modelCases = <Object, (double, bool)>{
    -1: (-1.0, false),
    0: (0.0, false),
    -0.5: (-0.5, false),
    10000: (10000.0, true),
    10001: (10001.0, false),
    30000: (30000.0, false),
    '10000': (10000.0, true),
    '10001': (10001.0, false),
  };
  for (final MapEntry<Object, (double, bool)> entry in modelCases.entries) {
    final Session session =
        Session.fromJson(_row(id: 'R-1', viewportWidth: entry.key));
    expect(session.viewportWidth, entry.value.$1,
        reason: 'viewportWidth=${entry.key} 应保留原值');
    expect(session.isValid, entry.value.$2,
        reason: 'viewportWidth=${entry.key} 有效性不符');
    if (!entry.value.$2) {
      expect(session.validationErrors, contains('invalid_viewport_width'));
    }
  }

  final List<Map<String, dynamic>> rows = <Map<String, dynamic>>[
    _row(id: 'R-1', viewportWidth: -1),
    _row(id: 'R-2', viewportWidth: 30000),
    _row(id: 'R-3', viewportWidth: 10000),
  ];
  await _pumpApp(
    tester,
    SessionListPage(
      apiClient: MockApiClient(rawJson: jsonEncode(rows)),
      now: _fixedNow,
    ),
    size: const Size(1240, 900),
  );
  expect(_cardIds(tester).toSet(), <String>{'R-1', 'R-2', 'R-3'});
  expect(find.byKey(const Key('invalid-badge-R-1')), findsOneWidget);
  expect(find.byKey(const Key('invalid-badge-R-2')), findsOneWidget);
  expect(find.byKey(const Key('invalid-badge-R-3')), findsNothing);
  await tester.tap(find.byKey(const Key('session-card-R-1')));
  await _settle(tester);
  expect(_textOfKey(tester, 'detail-viewport-width'), '-1.0');
  expect(find.byKey(const Key('detail-invalid-badge')), findsOneWidget);
  expect(tester.takeException(), isNull);
}

Future<void> boundary04MissingFieldsSafeRendering(
    WidgetTester tester) async {
  final Session empty = Session.fromJson(<String, dynamic>{});
  expect(empty.id, '');
  expect(empty.title, '');
  expect(empty.deviceType, isNull);
  expect(empty.viewportWidth, 0.0);
  expect(empty.startedAt, isNull);
  expect(empty.trajectory, isEmpty);
  expect(empty.isValid, isFalse);
  expect(
    empty.validationErrors,
    containsAll(<String>[
      'missing_id',
      'missing_device_type',
      'invalid_viewport_width',
      'invalid_started_at',
      'invalid_trajectory',
    ]),
  );

  final Session nonMap = Session.fromJson(12345);
  expect(nonMap.isValid, isFalse);
  expect(nonMap.validationErrors, contains('invalid_record'));

  final List<Map<String, dynamic>> rows = <Map<String, dynamic>>[
    <String, dynamic>{'id': 'M-1'},
  ];
  await _pumpApp(
    tester,
    SessionListPage(
      apiClient: MockApiClient(rawJson: jsonEncode(rows)),
      now: _fixedNow,
    ),
    size: const Size(1240, 900),
  );
  expect(_cardIds(tester).toSet(), <String>{'M-1'});
  expect(find.text('未命名会话'), findsOneWidget);
  expect(find.byKey(const Key('invalid-badge-M-1')), findsOneWidget);
  await tester.tap(find.byKey(const Key('session-card-M-1')));
  await _settle(tester);
  expect(find.text('未命名会话'), findsOneWidget);
  expect(_textOfKey(tester, 'detail-device-type'), 'unknown');
  expect(_textOfKey(tester, 'detail-viewport-width'), '0.0');
  expect(_textOfKey(tester, 'detail-started-at'), 'unknown');
  expect(_textOfKey(tester, 'detail-trajectory-count'), '0');
  expect(find.byKey(const Key('detail-invalid-badge')), findsOneWidget);
  expect(tester.takeException(), isNull);
}

void boundary05TimeRangeInclusiveCutoff() {
  final DateTime now = DateTime.utc(2026, 3, 15, 12);
  final List<Session> sessions = <Session>[
    Session.fromJson(_row(
      id: 'N-now',
      deviceType: 'phone',
      startedAt: now.toIso8601String(),
    )),
    Session.fromJson(_row(
      id: 'N-cut',
      deviceType: 'tablet',
      startedAt: now.subtract(const Duration(hours: 24)).toIso8601String(),
    )),
    Session.fromJson(_row(
      id: 'N-by-1ms',
      deviceType: 'phone',
      startedAt: now
          .subtract(const Duration(hours: 24))
          .subtract(const Duration(milliseconds: 1))
          .toIso8601String(),
    )),
    Session.fromJson(_row(
      id: 'N-future',
      deviceType: 'phone',
      startedAt: now.add(const Duration(microseconds: 1)).toIso8601String(),
    )),
    Session.fromJson(_row(
      id: 'N-null',
      deviceType: 'desktop',
      includeStartedAt: false,
    )),
    Session.fromJson(_row(
      id: 'N-offset',
      deviceType: 'tablet',
      startedAt: '2026-03-15T13:00:00+01:00',
    )),
  ];
  Set<String> ids(List<Session> list) =>
      list.map((Session s) => s.id).toSet();

  final List<Session> last24h =
      filterSessions(sessions, timeRange: TimeRange.last24h, now: now);
  expect(ids(last24h), <String>{'N-now', 'N-cut', 'N-offset'});

  expect(
    ids(filterSessions(sessions, timeRange: TimeRange.last7d, now: now)),
    <String>{'N-now', 'N-cut', 'N-by-1ms', 'N-offset'},
  );

  expect(
    ids(filterSessions(sessions, timeRange: TimeRange.all, now: now)).length,
    6,
  );

  expect(
    ids(filterSessions(
      sessions,
      deviceType: DeviceType.tablet,
      timeRange: TimeRange.last24h,
      now: now,
    )),
    <String>{'N-cut', 'N-offset'},
  );

  expect(
    ids(filterSessions(
      sessions,
      deviceType: DeviceType.desktop,
      timeRange: TimeRange.all,
      now: now,
    )),
    <String>{'N-null'},
  );
}

Future<void> boundary06ExtremeViewportsNoOverflow(
    WidgetTester tester) async {
  final Map<int, int> cases = <int, int>{240: 1, 2400: 3};
  for (final MapEntry<int, int> entry in cases.entries) {
    final int columns =
        await _measureColumns(tester, entry.key, height: 700);
    expect(columns, entry.value, reason: 'width=${entry.key} 列数不符');
    final Finder finder = _allCards();
    expect(finder, findsWidgets);
    final int count = finder.evaluate().length;
    for (var i = 0; i < count; i++) {
      final Rect rect = tester.getRect(finder.at(i));
      expect(rect.left, greaterThanOrEqualTo(-0.5));
      expect(rect.right, lessThanOrEqualTo(entry.key + 0.5));
    }
    expect(tester.takeException(), isNull);
  }
}

void main() {
  test('[功能] 01 种子资产 12 条且模型/客户端契约正确',
      functional01SeedAndModelContract);
  testWidgets('[功能] 02 列表页渲染 12 条种子记录',
      functional02ListRendersTwelveSeedSessions);
  testWidgets('[功能] 03 响应式列数 320/900/1600',
      functional03ResponsiveColumnBreakpoints);
  testWidgets('[功能] 04 设备类型筛选交互',
      functional04FilterByDeviceType);
  testWidgets('[功能] 05 时间范围筛选与组合交互',
      functional05FilterByTimeRange);
  testWidgets('[功能] 06 列表→详情导航与字段渲染',
      functional06NavigateToDetailAndRenderFields);
  testWidgets('[功能] 07 加载态/错误态/重试交互',
      functional07LoadingErrorRetryInteraction);
  testWidgets('[功能] 08 空态与缺字段记录安全渲染',
      functional08EmptyStateAndMalformedRecordSafety);
  testWidgets('[功能] 09 横竖屏切换与 SafeArea',
      functional09OrientationAndSafeArea);
  testWidgets('[功能] 10 反规避：自定义夹具数据驱动',
      functional10AntiGamingCustomFixture);
  testWidgets('[功能] 11 性能：100 次列表渲染 P95 帧耗时',
      functional11PerformanceP95);

  testWidgets('[回归] 01 12 条种子含缺字段/超界记录不被预过滤',
      regression01SeedRecordsIncludingInvalidPreserved);
  testWidgets('[回归] 02 筛选重置恢复全量含无效记录',
      regression02FilterResetRestoresAll);
  testWidgets('[回归] 03 详情返回保留列表与筛选状态',
      regression03DetailBackPreservesList);
  testWidgets('[回归] 04 窄/宽视口错误态与重试',
      regression04ErrorStateAcrossWidths);
  test('[回归] 05 MockApiClient 默认/注入/错误语义',
      regression05MockApiClientContract);

  testWidgets('[边界] 01 精确断点 600/601/1200/1201（3 次取中位数）',
      boundary01ExactBreakpoints);
  test('[边界] 02 视口宽度解析失败回落 0 且无效',
      boundary02ViewportParseFailureZeroInvalid);
  testWidgets('[边界] 03 视口宽度超界保留原值且无效',
      boundary03ViewportOutOfRangePreservedInvalid);
  testWidgets('[边界] 04 缺字段/非对象记录不崩溃且渲染 unknown',
      boundary04MissingFieldsSafeRendering);
  test('[边界] 05 时间范围闭区间含等于边界',
      boundary05TimeRangeInclusiveCutoff);
  testWidgets('[边界] 06 极窄/极宽视口不溢出',
      boundary06ExtremeViewportsNoOverflow);
}
