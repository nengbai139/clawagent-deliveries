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
/// 参考解版本：
/// - 分片请求并发化（最多 [maxConcurrency] 路，默认 4）；
/// - 单次请求超时 [timeout]（默认 3000ms），超时抛 [ApiTimeoutException]；
/// - 失败自动重试 [maxRetries] 次（默认 1），用尽后抛
///   [ApiRetryExhaustedException]；
/// - [stats] 可观测请求数、重试数、超时数与最终错误率。
class ApiMock implements ProductApi {
  ApiMock({
    this.requestLatency = const Duration(milliseconds: 120),
    this.chunkSize = 10,
    this.maxConcurrency = 4,
    this.timeout = const Duration(milliseconds: 3000),
    this.maxRetries = 1,
    this.seed = 20211,
    this.totalProducts = 100,
    this.transientFailureEvery = 0,
    this.slowChunkIndices = const <int>{},
    RequestStats? stats,
  }) : stats = stats ?? RequestStats();

  final Duration requestLatency;
  final int chunkSize;
  final int maxConcurrency;
  final Duration? timeout;
  final int maxRetries;
  final int seed;
  final int totalProducts;
  final int transientFailureEvery;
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
    final List<List<Map<String, dynamic>>> results =
        List<List<Map<String, dynamic>>>.generate(
      chunks.length,
      (_) => const <Map<String, dynamic>>[],
    );
    int nextChunk = 0;
    final int workerCount = maxConcurrency < 1
        ? 1
        : min(maxConcurrency, chunks.length == 0 ? 1 : chunks.length);
    Future<void> worker() async {
      while (true) {
        if (nextChunk >= chunks.length) return;
        final int chunkIndex = nextChunk++;
        stats.requests++;
        try {
          results[chunkIndex] =
              await _fetchChunkWithRetry(chunkIndex, chunks[chunkIndex]);
        } catch (_) {
          stats.failedRequests++;
          rethrow;
        }
      }
    }

    await Future.wait<void>(
      List<Future<void>>.generate(workerCount, (_) => worker()),
    );
    final List<Map<String, dynamic>> raw = <Map<String, dynamic>>[];
    for (final List<Map<String, dynamic>> chunk in results) {
      raw.addAll(chunk);
    }
    return raw.map(Product.fromJson).toList(growable: false);
  }

  Future<List<Map<String, dynamic>>> _fetchChunkWithRetry(
    int chunkIndex,
    List<int> indices,
  ) async {
    int attempt = 0;
    Object lastError = StateError('unknown');
    while (true) {
      stats.attempts++;
      try {
        final Future<List<Map<String, dynamic>>> request =
            _performChunk(chunkIndex, indices, attempt);
        final Duration? limit = timeout;
        if (limit == null) {
          return await request;
        }
        return await request.timeout(
          limit,
          onTimeout: () {
            stats.timeouts++;
            throw ApiTimeoutException(
              'chunk $chunkIndex exceeded ${limit.inMilliseconds}ms',
            );
          },
        );
      } on ApiTimeoutException catch (error) {
        lastError = error;
        stats.transientFailures++;
      } catch (error) {
        lastError = error;
        stats.transientFailures++;
      }
      if (attempt >= maxRetries) {
        throw ApiRetryExhaustedException(
          'chunk $chunkIndex failed after ${attempt + 1} attempt(s)',
          lastError,
        );
      }
      attempt++;
      stats.retries++;
    }
  }

  Future<List<Map<String, dynamic>>> _performChunk(
    int chunkIndex,
    List<int> indices,
    int attempt,
  ) async {
    Duration delay = requestLatency;
    if (attempt == 0 && slowChunkIndices.contains(chunkIndex)) {
      delay = requestLatency + const Duration(milliseconds: 500);
    }
    await Future<void>.delayed(delay);
    if (attempt == 0 &&
        transientFailureEvery > 0 &&
        (chunkIndex + 1) % transientFailureEvery == 0) {
      throw StateError('transient mock failure on chunk $chunkIndex');
    }
    return indices
        .map((int i) => _allProducts[i].toJson())
        .toList(growable: false);
  }
}