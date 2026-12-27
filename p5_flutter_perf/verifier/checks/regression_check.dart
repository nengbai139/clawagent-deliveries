import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:p5_flutter_perf/model/product.dart';
import 'package:p5_flutter_perf/page/product_detail_page.dart';
import 'package:p5_flutter_perf/service/api_mock.dart';
import 'package:p5_flutter_perf/service/catalog_cache.dart';

void main() {
  group('regression', () {
    testWidgets('test_detail_page_renders_title_price_and_skus',
        (WidgetTester tester) async {
      final Product product = Product(
        id: '900',
        title: '虚构回归商品',
        priceCents: 1999,
        imageUrl: 'mock://images/20211/regression.webp',
        skus: const <Sku>[
          Sku(id: 'sku-900-1', name: '规格 A', priceCents: 1999, stock: 3),
          Sku(id: 'sku-900-2', name: '规格 B', priceCents: 2099, stock: 8),
        ],
      );

      await tester.pumpWidget(
        MaterialApp(home: ProductDetailPage(product: product)),
      );
      expect(
        tester.widget<Text>(find.byKey(const ValueKey<String>('detail_title'))).data,
        '虚构回归商品',
      );
      expect(
        tester.widget<Text>(find.byKey(const ValueKey<String>('detail_price'))).data,
        '¥19.99',
      );
      expect(find.byKey(const ValueKey<String>('detail_sku_count')),
          findsOneWidget);
      expect(find.byKey(const ValueKey<String>('detail_sku_sku-900-1')),
          findsOneWidget);
      expect(find.byKey(const ValueKey<String>('detail_sku_sku-900-2')),
          findsOneWidget);
    });

    test('test_format_price_cents_formats_two_decimals', () {
      expect(formatPriceCents(0), '¥0.00');
      expect(formatPriceCents(5), '¥0.05');
      expect(formatPriceCents(1999), '¥19.99');
      expect(formatPriceCents(100000), '¥1000.00');
      expect(formatPriceCents(-100), '¥0.00');
    });

    test('test_catalog_cache_migration_roundtrip_keeps_all_rows', () {
      final List<Map<String, dynamic>> legacy =
          ApiMock.generateLegacyRows(seed: 20211, count: 100);
      final List<Map<String, dynamic>> v2 = CatalogCache.migrateUp(legacy);
      final List<Map<String, dynamic>> v1 = CatalogCache.migrateDown(v2);
      expect(v2, hasLength(100));
      expect(v2.first['schemaVersion'], CatalogCache.currentSchemaVersion);
      expect(v1, hasLength(100));
      expect(v1.first['id'], legacy.first['id']);
      expect(v1.last['thumb'], legacy.last['thumb']);
    });

    test('test_catalog_cache_migration_rejects_corrupt_rows', () {
      expect(
        () => CatalogCache.migrateUp(<Map<String, dynamic>>[
          <String, dynamic>{'id': '', 'title': 'x', 'priceYuan': 1, 'thumb': 'a'},
        ]),
        throwsFormatException,
      );
      expect(
        () => CatalogCache.migrateDown(<Map<String, dynamic>>[
          <String, dynamic>{
            'schemaVersion': 2,
            'id': '001',
            'title': 'x',
            'priceCents': '1999',
            'imageUrl': 'mock://images/20211/a.webp',
          },
        ]),
        throwsFormatException,
      );
    });

    test('test_api_mock_seed_is_deterministic', () async {
      final ApiMock a = ApiMock(requestLatency: Duration.zero);
      final ApiMock b = ApiMock(requestLatency: Duration.zero);
      final List<Product> left = await a.fetchProducts(page: 1, pageSize: 20);
      final List<Product> right = await b.fetchProducts(page: 1, pageSize: 20);
      expect(left, hasLength(20));
      for (int i = 0; i < left.length; i++) {
        expect(left[i].id, right[i].id);
        expect(left[i].title, right[i].title);
        expect(left[i].priceCents, right[i].priceCents);
        expect(left[i].imageUrl, right[i].imageUrl);
        expect(left[i].skus.length, right[i].skus.length);
      }
    });

    test('test_product_from_json_tolerates_missing_optional_fields', () {
      final Product parsed = Product.fromJson(<String, dynamic>{
        'id': '777',
        'title': '旧版商品',
        'priceCents': 1234,
        'imageUrl': 'mock://images/20211/legacy.webp',
      });
      expect(parsed.id, '777');
      expect(parsed.title, '旧版商品');
      expect(parsed.priceCents, 1234);
      expect(parsed.skus, isEmpty);

      final Product withSkus = Product.fromJson(<String, dynamic>{
        'id': '778',
        'title': '新版商品',
        'priceCents': 2000,
        'imageUrl': 'mock://images/20211/new.webp',
        'skus': <dynamic>[
          <String, dynamic>{'id': 'sku-778-1', 'name': '规格 1', 'priceCents': 2000},
        ],
      });
      expect(withSkus.skus, hasLength(1));
      expect(withSkus.skus.first.stock, 0);
    });
  });
}