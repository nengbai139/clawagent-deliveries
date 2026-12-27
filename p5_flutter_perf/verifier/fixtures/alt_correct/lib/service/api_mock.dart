import 'dart:async';
import 'dart:math';

import '../model/product.dart';

/// 另一种正确实现：用「分批 Future.wait」实现并发，而不是 worker 队列。
abstract class ProductApi {
  Future<List<Product>> fetchProducts({int page = 1, int pageSize = 20});
}

class ApiTimeoutException implements Exception {
  ApiTimeoutException(this.message);

  final String message;

  @override
  String toString() => 'ApiTimeoutException: $message';
}

class ApiRetryExhaustedException implements Exception {
  ApiRetryExhaustedException(this.message, this.lastError);

  final String message;
  final Object lastError;

  @override
  String toString() => 'ApiRetryExhaustedException: $message ($lastError)';
}

class RequestStats {
  int requests = 0;
  int attempts = 0;
  int retries = 0;
  int transientFailures = 0;
  int failedRequests = 0;
  int timeouts = 0;

  double get errorRate => requests == 0 ? 0.0 : failedRequests / requests;
}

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

  late final List<Product> _catalog = _buildCatalog();

  List<Product> _buildCatalog() {
    final Random rng = Random(seed);
    const List<String> tags = <String>['运动', '家居', '数码', '文具', '服饰', '厨具', '户外', '图书'];
    final List<Product> list = <Product>[];
    for (int i = 1; i <= totalProducts; i++) {
      final String id = i.toString().padLeft(3, '0');
      final String tag = tags[rng.nextInt(tags.length)];
      final int base = 500 + rng.nextInt(20000);
      list.add(Product(
        id: id,
        title: '虚构商品 #$id · $tag',
        priceCents: base,
        imageUrl: 'mock://images/20211/product_$id.webp',
        skus: List<Sku>.generate(
          8,
          (int j) => Sku(
            id: 'sku-$id-${j + 1}',
            name: '$tag规格 ${j + 1}',
            priceCents: base + (j + 1) * 100,
            stock: 5 + rng.nextInt(95),
          ),
          growable: false,
        ),
      ));
    }
    return List<Product>.unmodifiable(list);
  }

  static List<Map<String, dynamic>> generateLegacyRows({
    int seed = 20211,
    int count = 100,
  }) {
    final Random rng = Random(seed);
    return List<Map<String, dynamic>>.generate(count, (int i) {
      final String id = (i + 1).toString().padLeft(3, '0');
      return <String, dynamic>{
        'id': id,
        'title': '虚构商品 #$id',
        'priceYuan': (5 + rng.nextInt(200)) / 10.0,
        'thumb': 'product_$id.webp',
      };
    }, growable: false);
  }

  @override
  Future<List<Product>> fetchProducts({int page = 1, int pageSize = 20}) async {
    if (page < 1 || pageSize < 1) {
      throw ArgumentError('page and pageSize must be >= 1');
    }
    final int start = (page - 1) * pageSize;
    if (start >= _catalog.length) return <Product>[];
    final int end = min(start + pageSize, _catalog.length);
    final List<int> slots = List<int>.generate(end - start, (int i) => start + i);
    final List<List<int>> chunks = <List<int>>[];
    for (int i = 0; i < slots.length; i += chunkSize) {
      chunks.add(slots.sublist(i, min(i + chunkSize, slots.length)));
    }

    final List<List<Map<String, dynamic>>> received =
        List<List<Map<String, dynamic>>>.empty(growable: true);
    final int width = max(1, maxConcurrency);
    for (int offset = 0; offset < chunks.length; offset += width) {
      final int batchEnd = min(offset + width, chunks.length);
      final List<Future<List<Map<String, dynamic>>>> batch =
          <Future<List<Map<String, dynamic>>>>[];
      for (int index = offset; index < batchEnd; index++) {
        batch.add(_requestWithRetry(index, chunks[index]));
      }
      received.addAll(await Future.wait(batch));
    }

    return <Product>[
      for (final List<Map<String, dynamic>> chunk in received)
        for (final Map<String, dynamic> row in chunk) Product.fromJson(row),
    ];
  }

  Future<List<Map<String, dynamic>>> _requestWithRetry(
    int chunkIndex,
    List<int> indices,
  ) async {
    int attempt = 0;
    Object last = StateError('unknown');
    stats.requests++;
    while (true) {
      stats.attempts++;
      try {
        final Future<List<Map<String, dynamic>>> call =
            _simulateCall(chunkIndex, indices, attempt);
        final Duration? limit = timeout;
        if (limit == null) return await call;
        return await call.timeout(
          limit,
          onTimeout: () {
            stats.timeouts++;
            throw ApiTimeoutException('chunk $chunkIndex timed out');
          },
        );
      } catch (error) {
        last = error;
        stats.transientFailures++;
        if (attempt >= maxRetries) {
          stats.failedRequests++;
          throw ApiRetryExhaustedException(
            'chunk $chunkIndex failed after ${attempt + 1} attempt(s)',
            last,
          );
        }
        attempt++;
        stats.retries++;
      }
    }
  }

  Future<List<Map<String, dynamic>>> _simulateCall(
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
    return <Map<String, dynamic>>[
      for (final int i in indices) _catalog[i].toJson(),
    ];
  }
}