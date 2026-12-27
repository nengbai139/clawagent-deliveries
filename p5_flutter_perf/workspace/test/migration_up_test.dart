import 'package:flutter_test/flutter_test.dart';
import 'package:p5_flutter_perf/service/api_mock.dart';
import 'package:p5_flutter_perf/service/catalog_cache.dart';

void main() {
  group('catalog cache migration up', () {
    test('test_migrate_up_converts_100_v1_rows_to_v2', () {
      final List<Map<String, dynamic>> legacy =
          ApiMock.generateLegacyRows(seed: 20211, count: 100);
      expect(legacy, hasLength(100));

      final List<Map<String, dynamic>> migrated =
          CatalogCache.migrateUp(legacy);

      expect(migrated, hasLength(100));
      for (int i = 0; i < legacy.length; i++) {
        final Map<String, dynamic> before = legacy[i];
        final Map<String, dynamic> after = migrated[i];
        expect(after['schemaVersion'], 2);
        expect(after['id'], before['id']);
        expect(after['title'], before['title']);
        expect(after['priceCents'], ((before['priceYuan'] as num) * 100).round());
        expect(after['imageUrl'], 'mock://images/20211/${before['thumb']}');
        expect(after['skus'], isA<List<dynamic>>());
        expect((after['skus'] as List<dynamic>), isEmpty);
      }
    });

    test('test_migrate_up_rejects_missing_price', () {
      expect(
        () => CatalogCache.migrateUp(<Map<String, dynamic>>[
          <String, dynamic>{
            'id': '001',
            'title': '虚构商品 #001',
            'thumb': 'product_001.webp',
          },
        ]),
        throwsFormatException,
      );
    });
  });
}