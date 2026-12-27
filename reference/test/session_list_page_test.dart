import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trajectory_app/api/mock_api_client.dart';
import 'package:trajectory_app/pages/session_detail_page.dart';
import 'package:trajectory_app/pages/session_list_page.dart';

final DateTime _fixedNow = DateTime.utc(2026, 3, 15, 12);

Future<void> _pump(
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
    await tester.pumpAndSettle(
      const Duration(milliseconds: 50),
      EnginePhase.sendSemanticsUpdate,
      const Duration(seconds: 5),
    );
  }
}

Finder _cards() => find.byWidgetPredicate((Widget w) {
      final Key? key = w.key;
      return key is ValueKey<String> && key.value.startsWith('session-card-');
    });

List<String> _cardIds(WidgetTester tester) => _cards()
    .evaluate()
    .map((Element e) =>
        (e.widget.key! as ValueKey<String>).value.substring('session-card-'.length))
    .toList();

int _columns(WidgetTester tester) {
  final Finder finder = _cards();
  final int count = finder.evaluate().length;
  final List<Rect> rects = <Rect>[
    for (var i = 0; i < count; i++) tester.getRect(finder.at(i)),
  ];
  final double minTop = rects.map((Rect r) => r.top).reduce((a, b) => a < b ? a : b);
  return rects.where((Rect r) => (r.top - minTop).abs() <= 2.0).length;
}

void main() {
  testWidgets('testListRendersTwelveSeeds', (WidgetTester tester) async {
    await _pump(
      tester,
      SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
    );
    expect(_cardIds(tester).length, 12);
    expect(find.text('手机端早高峰通勤轨迹'), findsOneWidget);
    expect(find.byKey(const Key('invalid-badge-S-011')), findsOneWidget);
    expect(find.byKey(const Key('invalid-badge-S-012')), findsOneWidget);
  });

  testWidgets('testResponsiveColumnsAtBreakpoints',
      (WidgetTester tester) async {
    for (final MapEntry<int, int> entry in <int, int>{
      600: 1,
      601: 2,
      1200: 2,
      1201: 3,
    }.entries) {
      await _pump(
        tester,
        SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
        size: Size(entry.key.toDouble(), 900),
      );
      expect(_columns(tester), entry.value, reason: 'width=${entry.key}');
    }
  });

  testWidgets('testDeviceFilterInteraction', (WidgetTester tester) async {
    await _pump(
      tester,
      SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
    );
    await tester.tap(find.byKey(const Key('device-filter-tablet')));
    await tester.pumpAndSettle();
    expect(
      _cardIds(tester).toSet(),
      <String>{'S-003', 'S-004', 'S-008'},
    );
    await tester.tap(find.byKey(const Key('device-filter-all')));
    await tester.pumpAndSettle();
    expect(_cardIds(tester).length, 12);
  });

  testWidgets('testNavigateToDetail', (WidgetTester tester) async {
    await _pump(
      tester,
      SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
    );
    await tester.tap(find.byKey(const Key('session-card-S-001')));
    await tester.pumpAndSettle();
    expect(find.byType(SessionDetailPage), findsOneWidget);
    expect(find.byKey(const Key('session-detail-S-001')), findsOneWidget);
    expect(
      tester.widget<Text>(find.byKey(const Key('detail-device-type'))).data,
      'phone',
    );
    expect(
      tester.widget<Text>(find.byKey(const Key('detail-trajectory-count'))).data,
      '3',
    );
  });

  testWidgets('testLoadingErrorRetry', (WidgetTester tester) async {
    final MockApiClient client = MockApiClient(
      delay: const Duration(milliseconds: 100),
      failTimes: 1,
    );
    await _pump(
      tester,
      SessionListPage(apiClient: client, now: _fixedNow),
      settle: false,
    );
    await tester.pump();
    expect(find.byKey(const Key('session-list-loading')), findsOneWidget);
    await tester.pump(const Duration(milliseconds: 150));
    await tester.pump();
    expect(find.byKey(const Key('session-list-error')), findsOneWidget);
    await tester.tap(find.byKey(const Key('session-list-retry')));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 150));
    await tester.pump();
    expect(_cardIds(tester).length, 12);
  });

  testWidgets('testSafeAreaWithPadding', (WidgetTester tester) async {
    await _pump(
      tester,
      SessionListPage(apiClient: MockApiClient(), now: _fixedNow),
      size: const Size(800, 400),
      padding: const EdgeInsets.fromLTRB(40, 24, 30, 34),
    );
    final Finder finder = _cards();
    final int count = finder.evaluate().length;
    expect(count, greaterThan(0));
    for (var i = 0; i < count; i++) {
      final Rect rect = tester.getRect(finder.at(i));
      expect(rect.left, greaterThanOrEqualTo(39.5));
      expect(rect.right, lessThanOrEqualTo(800 - 30 + 0.5));
      expect(rect.top, greaterThanOrEqualTo(23.5));
    }
  });
}
