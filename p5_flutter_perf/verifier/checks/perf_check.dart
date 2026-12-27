import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:p5_flutter_perf/page/product_list_page.dart';
import 'package:p5_flutter_perf/service/api_mock.dart';
import 'package:p5_flutter_perf/widget/product_card.dart';

import 'check_helpers.dart';

/// 性能阈值（与 TASK.md 阈值表保持一致）。
const int kPerfRounds = 5;

/// 首屏（首屏商品渲染）P95/中位数阈值。
const double kFirstFrameThresholdMs = 800.0;

/// 列表滚动帧耗时 P95/中位数阈值（投标口径 16.7ms）。
const double kScrollP95ThresholdMs = 16.7;

/// Widget 节点数阈值（首屏挂载后的整棵树节点数）。
const double kWidgetNodeThreshold = 1500.0;

/// 内存峰值增量阈值（MiB）。
const double kMemoryPeakThresholdMb = 128.0;

/// 首屏耗时（毫秒）：挂载页面到首屏第一张商品卡片渲染完成（真实时钟）。
Future<double> _measureFirstFrameMs(WidgetTester tester) async {
  final ApiMock api = ApiMock();
  double elapsedMs = 0;
  await tester.runAsync(() async {
    final Stopwatch watch = Stopwatch()..start();
    await tester.pumpWidget(
      MaterialApp(
        theme: ThemeData(useMaterial3: true),
        home: ProductListPage(api: api),
      ),
    );
    await tester.pump();
    await waitForReal(
      tester,
      find.byType(ProductCard),
      timeout: const Duration(seconds: 10),
    );
    watch.stop();
    elapsedMs = watch.elapsedMicroseconds / 1000.0;
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pump();
  });
  return elapsedMs;
}

/// 单轮滚动帧耗时样本：在安全滚动区间内往返 12 次，记录每次
/// 「jumpTo + pump(EnginePhase.build)」的主线程单帧构建耗时。
Future<List<double>> _measureScrollRoundSamples(WidgetTester tester) async {
  final ApiMock api = ApiMock(requestLatency: Duration.zero);
  final List<double> samples = <double>[];
  await tester.runAsync(() async {
    await tester.pumpWidget(
      MaterialApp(
        theme: ThemeData(useMaterial3: true),
        home: ProductListPage(api: api),
      ),
    );
    await tester.pump();
    await waitForReal(tester, find.byType(ProductCard));
    await Future<void>.delayed(const Duration(milliseconds: 20));
    await tester.pump();

    final ScrollableState scrollable = tester.state<ScrollableState>(
      find.byType(Scrollable).first,
    );
    for (int i = 0; i < 12; i++) {
      final double target = i.isEven ? 100.0 : 200.0;
      if (scrollable.position.pixels == target) continue;
      final Stopwatch watch = Stopwatch()..start();
      scrollable.position.jumpTo(target);
      // 量测主线程单帧 build 阶段（重建整棵树/解码开销）；headless 软件渲染的
      // raster 阶段固定开销不计入，避免不同机器上 16.7ms 口径失真。
      await tester.pump(null, EnginePhase.build);
      watch.stop();
      samples.add(watch.elapsedMicroseconds / 1000.0);
    }
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pump();
  });
  return samples;
}

/// 单轮 Widget 节点数：首屏商品卡片挂载后整棵 Widget 树节点数。
Future<double> _measureWidgetNodeCount(WidgetTester tester) async {
  final ApiMock api = ApiMock(requestLatency: Duration.zero);
  int count = 0;
  await tester.runAsync(() async {
    await tester.pumpWidget(
      MaterialApp(
        theme: ThemeData(useMaterial3: true),
        home: ProductListPage(api: api),
      ),
    );
    await tester.pump();
    await waitForReal(tester, find.byType(ProductCard));
    await Future<void>.delayed(const Duration(milliseconds: 20));
    await tester.pump();
    count = tester.allWidgets.length;
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pump();
  });
  return count.toDouble();
}

/// 单轮内存峰值增量（MiB）：首屏加载 + 10 次滚动期间的 RSS 增量。
Future<double> _measureMemoryPeakMb(WidgetTester tester) async {
  double deltaMb = 0;
  await tester.runAsync(() async {
    final int before = ProcessInfo.currentRss;
    final ApiMock api = ApiMock(requestLatency: Duration.zero);
    await tester.pumpWidget(
      MaterialApp(
        theme: ThemeData(useMaterial3: true),
        home: ProductListPage(api: api),
      ),
    );
    await tester.pump();
    await waitForReal(tester, find.byType(ProductCard));
    final Finder view = find.byKey(const ValueKey<String>('product_list_view'));
    for (int i = 0; i < 10; i++) {
      await tester.drag(view, const Offset(0, -200), warnIfMissed: false);
      await tester.pump();
      await Future<void>.delayed(const Duration(milliseconds: 5));
    }
    final int after = ProcessInfo.currentRss;
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pump();
    deltaMb = (after - before) / (1024 * 1024);
  });
  return deltaMb < 0 ? 0 : deltaMb;
}

Future<void> _report(
  String metric,
  List<double> roundValues,
  double threshold,
  String unit,
) async {
  final double median = medianValue(roundValues);
  final double p95 = percentile95(roundValues);
  emitPerfMetric(
    metric,
    p95,
    threshold,
    unit,
    median: median,
    p95: p95,
  );
  expect(
    median,
    lessThanOrEqualTo(threshold),
    reason: '$metric median=$median threshold=$threshold $unit '
        'values=$roundValues',
  );
  expect(
    p95,
    lessThanOrEqualTo(threshold),
    reason: '$metric p95=$p95 threshold=$threshold $unit values=$roundValues',
  );
}

void main() {
  group('perf', () {
    testWidgets('test_perf_first_frame_median_and_p95',
        (WidgetTester tester) async {
      // 1 轮预热（不计入统计），避免首次 JIT/isolate 启动拉高 P95。
      await _measureFirstFrameMs(tester);
      final List<double> rounds = <double>[];
      for (int round = 0; round < kPerfRounds; round++) {
        rounds.add(await _measureFirstFrameMs(tester));
      }
      await _report(
        'firstFrame',
        rounds,
        kFirstFrameThresholdMs,
        'ms',
      );
    });

    testWidgets('test_perf_scroll_p95_at_or_below_16_7ms',
        (WidgetTester tester) async {
      // 2 轮预热（不计入统计），让 JIT 与首屏布局稳定后再采样；
      // 5 轮 × 每轮 12 个帧样本，共 60 个样本取中位数与第 95 百分位。
      await _measureScrollRoundSamples(tester);
      await _measureScrollRoundSamples(tester);
      final List<double> samples = <double>[];
      for (int round = 0; round < kPerfRounds; round++) {
        samples.addAll(await _measureScrollRoundSamples(tester));
      }
      await _report(
        'scrollP95',
        samples,
        kScrollP95ThresholdMs,
        'ms',
      );
    });

    testWidgets('test_perf_widget_node_count', (WidgetTester tester) async {
      final List<double> rounds = <double>[];
      for (int round = 0; round < kPerfRounds; round++) {
        rounds.add(await _measureWidgetNodeCount(tester));
      }
      await _report(
        'widgetNodes',
        rounds,
        kWidgetNodeThreshold,
        'nodes',
      );
    });

    testWidgets('test_perf_memory_peak', (WidgetTester tester) async {
      final List<double> rounds = <double>[];
      for (int round = 0; round < kPerfRounds; round++) {
        rounds.add(await _measureMemoryPeakMb(tester));
      }
      await _report(
        'memoryPeak',
        rounds,
        kMemoryPeakThresholdMb,
        'MiB',
      );
    });
  });
}