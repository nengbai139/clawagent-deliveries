import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:p5_flutter_perf/model/product.dart';
import 'package:p5_flutter_perf/service/api_mock.dart';
import 'package:p5_flutter_perf/widget/product_card.dart';

import 'check_helpers.dart';

class _FlakyApi implements ProductApi {
  _FlakyApi(this._inner);

  final ProductApi _inner;
  int calls = 0;

  @override
  Future<List<Product>> fetchProducts({int page = 1, int pageSize = 20}) {
    calls++;
    if (calls == 1) {
      return Future<List<Product>>.error(StateError('injected first failure'));
    }
    return _inner.fetchProducts(page: page, pageSize: pageSize);
  }
}

void main() {
  group('functional', () {
    test('test_api_fetch_products_paginates_by_page_and_size', () async {
      final ApiMock api = ApiMock(requestLatency: Duration.zero);
      final List<Product> page1 =
          await api.fetchProducts(page: 1, pageSize: 20);
      expect(page1, hasLength(20));
      expect(page1.first.id, '001');
      expect(page1.last.id, '020');

      final List<Product> page2 =
          await api.fetchProducts(page: 2, pageSize: 20);
      expect(page2, hasLength(20));
      expect(page2.first.id, '021');
      expect(page2.last.id, '040');

      final List<Product> page5 =
          await api.fetchProducts(page: 5, pageSize: 20);
      expect(page5.last.id, '100');

      final List<Product> page6 =
          await api.fetchProducts(page: 6, pageSize: 20);
      expect(page6, isEmpty);

      final List<Product> small =
          await api.fetchProducts(page: 1, pageSize: 7);
      expect(small, hasLength(7));
    });


    test('test_api_fetch_is_concurrent_and_retries_transient_failures',
        () async {
      final ApiMock serial = ApiMock(
        requestLatency: const Duration(milliseconds: 80),
        maxConcurrency: 1,
        maxRetries: 0,
      );
      final Stopwatch serialWatch = Stopwatch()..start();
      await serial.fetchProducts(page: 1, pageSize: 100);
      serialWatch.stop();

      final RequestStats stats = RequestStats();
      final ApiMock concurrent = ApiMock(
        requestLatency: const Duration(milliseconds: 80),
        maxConcurrency: 4,
        timeout: const Duration(seconds: 3),
        maxRetries: 1,
        transientFailureEvery: 3,
        stats: stats,
      );
      final Stopwatch concurrentWatch = Stopwatch()..start();
      final List<Product> products =
          await concurrent.fetchProducts(page: 1, pageSize: 100);
      concurrentWatch.stop();

      expect(products, hasLength(100));
      expect(stats.retries, greaterThanOrEqualTo(3));
      expect(stats.failedRequests, 0);
      expect(stats.errorRate, lessThanOrEqualTo(0.005));
      expect(
        concurrentWatch.elapsedMilliseconds,
        lessThan(serialWatch.elapsedMilliseconds * 0.75),
        reason: 'concurrent=${concurrentWatch.elapsedMilliseconds}ms '
            'serial=${serialWatch.elapsedMilliseconds}ms retries=${stats.retries}',
      );
    });

    testWidgets('test_list_renders_first_screen_product_fields',
        (WidgetTester tester) async {
      final ApiMock expectedApi = ApiMock(requestLatency: Duration.zero);
      final List<Product> all = (await tester.runAsync(
          () => expectedApi.fetchProducts(page: 1, pageSize: 100)))!;
      final Product first = all.first;

      final ApiMock api = ApiMock(requestLatency: Duration.zero);
      await pumpListPageReal(tester, api: api, until: find.byType(ProductCard));

      expect(find.byKey(const ValueKey<String>('product_list_view')),
          findsOneWidget);
      final Finder title =
          find.byKey(ValueKey<String>('product_title_${first.id}'));
      expect(title, findsOneWidget);
      expect(tester.widget<Text>(title).data, first.title);

      final Finder price =
          find.byKey(ValueKey<String>('product_price_${first.id}'));
      expect(price, findsOneWidget);
      expect(
          tester.widget<Text>(price).data, formatPriceCents(first.priceCents));

      final Finder image =
          find.byKey(ValueKey<String>('product_image_${first.id}'));
      expect(image, findsOneWidget);
      expect(tester.widget<Tooltip>(image).message, first.imageUrl);

      final Finder countLabel =
          find.byKey(const ValueKey<String>('product_count_label'));
      expect(countLabel, findsOneWidget);
      expect(tester.widget<Text>(countLabel).data, contains('件'));
    });

    testWidgets('test_list_loads_first_page_of_20_not_all_100',
        (WidgetTester tester) async {
      final ApiMock api = ApiMock(requestLatency: Duration.zero);
      await pumpListPageReal(tester, api: api, until: find.byType(ProductCard));

      final Finder countLabel =
          find.byKey(const ValueKey<String>('product_count_label'));
      expect(tester.widget<Text>(countLabel).data, '已加载 20 件');
      expect(
        api.stats.requests,
        lessThanOrEqualTo(4),
        reason: 'first screen must fetch only pageSize=20 (2 chunks), not all 100',
      );
    });

    testWidgets('test_tapping_product_opens_detail_and_preserves_back_stack',
        (WidgetTester tester) async {
      final ApiMock expectedApi = ApiMock(requestLatency: Duration.zero);
      final List<Product>? page = await tester
          .runAsync(() => expectedApi.fetchProducts(page: 1, pageSize: 1));
      final Product first = page!.first;
      final ApiMock api = ApiMock(requestLatency: Duration.zero);

      await pumpListPageReal(
        tester,
        api: api,
        until: find.byKey(ValueKey<String>('product_card_${first.id}')),
      );

      await tester.runAsync(() async {
        await tester.tap(
            find.byKey(ValueKey<String>('product_card_${first.id}')));
        await tester.pump();
        await waitForReal(
            tester, find.byKey(const ValueKey<String>('product_detail_page')));
        expect(
          tester
              .widget<Text>(
                  find.byKey(const ValueKey<String>('detail_title')))
              .data,
          first.title,
        );
        expect(
          tester
              .widget<Text>(
                  find.byKey(const ValueKey<String>('detail_price')))
              .data,
          formatPriceCents(first.priceCents),
        );
        expect(
          tester
              .widget<Text>(
                  find.byKey(const ValueKey<String>('detail_sku_count')))
              .data,
          'SKU 规格（${first.skus.length}）',
        );
        expect(
          find.byKey(const ValueKey<String>('detail_sku_sku-001-1')),
          findsOneWidget,
        );

        await tester.pageBack();
        await tester.pump();
        await waitForReal(tester,
            find.byKey(const ValueKey<String>('product_list_view')));
      });
    });

    testWidgets('test_error_state_and_retry_recovers',
        (WidgetTester tester) async {
      final _FlakyApi api =
          _FlakyApi(ApiMock(requestLatency: Duration.zero));

      await pumpListPageReal(
        tester,
        api: api,
        until: find.byWidgetPredicate((Widget widget) {
          final Key? key = widget.key;
          return key == const ValueKey<String>('product_list_error') ||
              key == const ValueKey<String>('product_list_empty');
        }),
        timeout: const Duration(seconds: 6),
      );
      expect(
        tester
            .widget<Text>(
                find.byKey(const ValueKey<String>('product_list_error')))
            .data,
        isNotEmpty,
      );

      await tester.runAsync(() async {
        await tester
            .tap(find.byKey(const ValueKey<String>('product_list_retry')));
        await tester.pump();
        await waitForReal(tester, find.byType(ProductCard));
      });
      expect(find.byKey(const ValueKey<String>('product_list_error')),
          findsNothing);
      expect(api.calls, greaterThanOrEqualTo(2));
    });

    testWidgets('test_scrolling_reaches_last_product_and_total_is_100',
        (WidgetTester tester) async {
      final ApiMock api = ApiMock(requestLatency: Duration.zero);
      await pumpListPageReal(tester, api: api, until: find.byType(ProductCard));

      final Finder view =
          find.byKey(const ValueKey<String>('product_list_view'));
      final Finder lastCard =
          find.byKey(const ValueKey<String>('product_card_100'));

      await tester.runAsync(() async {
        int steps = 0;
        while (lastCard.evaluate().isEmpty && steps < 80) {
          await tester.drag(view, const Offset(0, -700), warnIfMissed: false);
          await tester.pump();
          await Future<void>.delayed(const Duration(milliseconds: 30));
          await tester.pump();
          steps++;
        }
      });

      expect(lastCard, findsOneWidget);
      expect(
        tester
            .widget<Text>(
                find.byKey(const ValueKey<String>('product_count_label')))
            .data,
        contains('100'),
      );
    });

    testWidgets('test_empty_catalog_renders_empty_state',
        (WidgetTester tester) async {
      final ApiMock api =
          ApiMock(requestLatency: Duration.zero, totalProducts: 0);
      await pumpListPageReal(
        tester,
        api: api,
        until: find.byKey(const ValueKey<String>('product_list_empty')),
      );
      expect(find.byType(ProductCard), findsNothing);
    });
  });
}