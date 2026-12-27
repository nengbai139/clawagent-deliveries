import 'package:flutter_test/flutter_test.dart';
import 'package:p5_flutter_perf/service/api_mock.dart';

void main() {
  group('api mock concurrency and resilience', () {
    test('test_concurrent_fetch_is_faster_than_serial', () async {
      // 100 条 / 10 条一片 = 10 个请求；40ms/请求：
      // 串行 ≈ 400ms，4 路并发 ≈ 120ms。
      final ApiMock serial = ApiMock(
        requestLatency: const Duration(milliseconds: 40),
        maxConcurrency: 1,
        timeout: const Duration(seconds: 5),
        maxRetries: 0,
      );
      final ApiMock concurrent = ApiMock(
        requestLatency: const Duration(milliseconds: 40),
        maxConcurrency: 4,
        timeout: const Duration(seconds: 5),
        maxRetries: 0,
      );

      final Stopwatch serialWatch = Stopwatch()..start();
      await serial.fetchProducts(page: 1, pageSize: 100);
      serialWatch.stop();

      final Stopwatch concurrentWatch = Stopwatch()..start();
      await concurrent.fetchProducts(page: 1, pageSize: 100);
      concurrentWatch.stop();

      expect(
        concurrentWatch.elapsedMilliseconds,
        lessThan(serialWatch.elapsedMilliseconds),
        reason: 'concurrent=${concurrentWatch.elapsedMilliseconds}ms '
            'serial=${serialWatch.elapsedMilliseconds}ms',
      );
      // 并发必须带来至少 35% 的墙钟时间下降。
      expect(
        concurrentWatch.elapsedMilliseconds,
        lessThanOrEqualTo(
          (serialWatch.elapsedMilliseconds * 0.65).round(),
        ),
      );
    });

    test('test_retry_recovers_transient_failures_and_error_rate_below_half_percent',
        () async {
      final RequestStats stats = RequestStats();
      final ApiMock api = ApiMock(
        requestLatency: const Duration(milliseconds: 5),
        maxConcurrency: 4,
        timeout: const Duration(seconds: 3),
        maxRetries: 1,
        transientFailureEvery: 3,
        stats: stats,
      );

      final List<dynamic> products =
          await api.fetchProducts(page: 1, pageSize: 100);

      expect(products, hasLength(100));
      expect(stats.requests, 10);
      expect(stats.transientFailures, greaterThanOrEqualTo(3));
      expect(stats.retries, equals(stats.transientFailures));
      expect(stats.failedRequests, 0);
      expect(stats.errorRate, lessThanOrEqualTo(0.005));
      expect(stats.timeouts, 0);
    });

    test('test_timeout_triggers_retry_then_retry_exhausted', () async {
      final RequestStats stats = RequestStats();
      final ApiMock api = ApiMock(
        requestLatency: const Duration(milliseconds: 60),
        maxConcurrency: 1,
        timeout: const Duration(milliseconds: 20),
        maxRetries: 1,
        stats: stats,
      );

      await expectLater(
        () => api.fetchProducts(page: 1, pageSize: 20),
        throwsA(
          isA<ApiRetryExhaustedException>().having(
            (ApiRetryExhaustedException e) => e.lastError,
            'lastError',
            isA<ApiTimeoutException>(),
          ),
        ),
      );
      expect(stats.timeouts, 2);
      expect(stats.retries, 1);
      expect(stats.failedRequests, 1);
      expect(stats.errorRate, greaterThan(0.005));
    });

    test('test_error_rate_is_observable_when_retry_disabled', () async {
      final RequestStats stats = RequestStats();
      final ApiMock api = ApiMock(
        requestLatency: const Duration(milliseconds: 1),
        maxConcurrency: 4,
        timeout: const Duration(seconds: 3),
        maxRetries: 0,
        transientFailureEvery: 4,
        stats: stats,
      );

      await expectLater(
        () => api.fetchProducts(page: 1, pageSize: 100),
        throwsA(anything),
      );
      expect(stats.requests, greaterThan(0));
      expect(stats.failedRequests, greaterThan(0));
      expect(stats.errorRate, greaterThan(0.005));
    });
  });
}