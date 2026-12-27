import 'dart:async';
import 'dart:math';

import '../model/product.dart';

/// 商品接口公开契约（workspace 与参考解保持一致）。
abstract class ProductApi {
  Future<List<Product>> fetchProducts({int page = 1, int pageSize = 20});
}

/// 单次请求超时。
class ApiTimeoutException implements Exception {
  ApiTimeoutException(this.message);

  final String message;

  @override
  String toString() => 'ApiTimeoutException: $message';
}

/// 重试次数用尽后的最终失败。
class ApiRetryExhaustedException implements Exception {
  ApiRetryExhaustedException(this.message, this.lastError);

  final String message;
  final Object lastError;

  @override
  String toString() => 'ApiRetryExhaustedException: $message ($lastError)';
}

/// 请求统计（用于观测并发度、重试与最终错误率）。
class RequestStats {
  int requests = 0;
  int attempts = 0;
  int retries = 0;
  int transientFailures = 0;
  int failedRequests = 0;
  int timeouts = 0;

  /// 最终失败率 = 最终失败的逻辑请求 / 逻辑请求总数。
  double get errorRate => requests == 0 ? 0.0 : failedRequests / requests;

  @override
  String toString() =>
      'requests=$requests attempts=$attempts retries=$retries '
      'transientFailures=$transientFailures failedRequests=$failedRequests '
      'timeouts=$timeouts errorRate=$errorRate';
}

/// 离线商品接口桩：固定种子生成 [totalProducts] 件虚构商品；每个分片请求
/// `requestLatency`（默认 120ms，与投标口径一致）。
///
/// workspace 版本为**待优化的故障实现**：
/// - 分片请求严格串行（一次只发一个，忽略 [maxConcurrency]）；
/// - 不做超时控制（忽略 [timeout]）；
/// - 失败不重试（忽略 [maxRetries]）。
class ApiMock implements ProductApi {
  ApiMock({
    this.requestLatency = const Duration(milliseconds: 120),
    this.chunkSize = 10,
    this.maxConcurrency = 1,
    this.timeout,
    this.maxRetries = 0,
    this.seed = 20211,
    this.totalProducts = 100,
    this.transientFailureEvery = 0,
    this.slowChunkIndices = const <int>{},
    RequestStats? stats,
  }) : stats = stats ?? RequestStats();

  final Duration requestLatency;
  final int chunkSize;

  /// 允许的最大并发请求数（workspace 尚未使用）。
  final int maxConcurrency;

  /// 单次请求超时；null 表示不设超时。
  final Duration? timeout;

  /// 失败后的重试次数；0 表示不重试。
  final int maxRetries;

  final int seed;
  final int totalProducts;

  /// 每第 N 个逻辑分片在首次尝试时注入一次瞬时失败（0 表示不注入）。
  final int transientFailureEvery;

  /// 指定逻辑分片索引在首次尝试时人为变慢（用于超时验证）。
  final Set<int> slowChunkIndices;

  final RequestStats stats;

  late final List<Product> _allProducts = _generateProducts();

  List<Product> _generateProducts() {
    final Random random = Random(seed);
    const List<String> categories = <String>[
      '运动',
      '家居',
      '数码',
      '文具',
      '服饰',
      '厨具',
      '户外',
      '图书',
    ];
    final List<Product> items = <Product>[];
    for (int i = 1; i <= totalProducts; i++) {
      final String id = i.toString().padLeft(3, '0');
      final int categoryIndex = random.nextInt(categories.length);
      final int baseCents = 500 + random.nextInt(20000);
      final List<Sku> skus = <Sku>[];
      for (int s = 1; s <= 8; s++) {
        final int skuCents = baseCents + s * 100;
        skus.add(
          Sku(
            id: 'sku-$id-$s',
            name: '${categories[categoryIndex]}规格 $s',
            priceCents: skuCents,
            stock: 5 + random.nextInt(95),
          ),
        );
      }
      items.add(
        Product(
          id: id,
          title: '虚构商品 #$id · ${categories[categoryIndex]}',
          priceCents: baseCents,
          imageUrl: 'mock://images/20211/product_$id.webp',
          skus: skus,
        ),
      );
    }
    return List<Product>.unmodifiable(items);
  }

  /// 生成 v1 目录缓存行（迁移测试用）。
  static List<Map<String, dynamic>> generateLegacyRows({
    int seed = 20211,
    int count = 100,
  }) {
    final Random random = Random(seed);
    final List<Map<String, dynamic>> rows = <Map<String, dynamic>>[];
    for (int i = 1; i <= count; i++) {
      final String id = i.toString().padLeft(3, '0');
      rows.add(<String, dynamic>{
        'id': id,
        'title': '虚构商品 #$id',
        'priceYuan': (5 + random.nextInt(200)) / 10.0,
        'thumb': 'product_$id.webp',
      });
    }
    return rows;
  }

  @override
  Future<List<Product>> fetchProducts({int page = 1, int pageSize = 20}) async {
    if (page < 1 || pageSize < 1) {
      throw ArgumentError('page and pageSize must be >= 1');
    }
    final int start = (page - 1) * pageSize;
    if (start >= _allProducts.length) {
      return <Product>[];
    }
    final int end = min(start + pageSize, _allProducts.length);
    final List<int> indices =
        List<int>.generate(end - start, (int i) => start + i);
    final List<List<int>> chunks = <List<int>>[];
    for (int i = 0; i < indices.length; i += chunkSize) {
      chunks.add(indices.sublist(i, min(i + chunkSize, indices.length)));
    }
    final List<Map<String, dynamic>> raw = <Map<String, dynamic>>[];
    for (int chunkIndex = 0; chunkIndex < chunks.length; chunkIndex++) {
      stats.requests++;
      try {
        raw.addAll(await _fetchChunk(chunkIndex, chunks[chunkIndex], 0));
      } catch (_) {
        stats.failedRequests++;
        rethrow;
      }
    }
    return raw.map(Product.fromJson).toList(growable: false);
  }

  Future<List<Map<String, dynamic>>> _fetchChunk(
    int chunkIndex,
    List<int> indices,
    int attempt,
  ) async {
    stats.attempts++;
    Duration delay = requestLatency;
    if (attempt == 0 && slowChunkIndices.contains(chunkIndex)) {
      delay = requestLatency + const Duration(milliseconds: 500);
    }
    await Future<void>.delayed(delay);
    if (attempt == 0 &&
        transientFailureEvery > 0 &&
        (chunkIndex + 1) % transientFailureEvery == 0) {
      stats.transientFailures++;
      throw StateError('transient mock failure on chunk $chunkIndex');
    }
    return indices
        .map((int i) => _allProducts[i].toJson())
        .toList(growable: false);
  }
}