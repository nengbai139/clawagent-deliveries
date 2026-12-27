import 'package:flutter_test/flutter_test.dart';
import 'package:p5_flutter_perf/service/api_mock.dart';
import 'package:p5_flutter_perf/service/catalog_cache.dart';

void main() {
  group('catalog cache migration down', () {
    test('test_migrate_down_roundtrip_restores_original_100_rows', () {
      final List<Map<String, dynamic>> legacy =
          ApiMock.generateLegacyRows(seed: 20211, count: 100);
      final List<Map<String, dynamic>> migrated =
          CatalogCache.migrateUp(legacy);
      final List<Map<String, dynamic>> rolledBack =
          CatalogCache.migrateDown(migrated);

      expect(rolledBack, hasLength(legacy.length));
      for (int i = 0; i < legacy.length; i++) {
        expect(rolledBack[i]['id'], legacy[i]['id']);
        expect(rolledBack[i]['title'], legacy[i]['title']);
        expect(
          rolledBack[i]['priceYuan'],
          closeTo(legacy[i]['priceYuan'] as num, 1e-9),
        );
        expect(rolledBack[i]['thumb'], legacy[i]['thumb']);
      }
    });

    test('test_migrate_down_rejects_wrong_schema_version', () {
      expect(
        () => CatalogCache.migrateDown(<Map<String, dynamic>>[
          <String, dynamic>{
            'schemaVersion': 1,
            'id': '001',
            'title': '虚构商品 #001',
            'priceCents': 1999,
            'imageUrl': 'mock://images/20211/product_001.webp',
          },
        ]),
        throwsFormatException,
      );
    });
  });
}