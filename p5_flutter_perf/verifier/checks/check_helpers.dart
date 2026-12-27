import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:p5_flutter_perf/page/product_list_page.dart';

/// 在 `tester.runAsync` 的真实异步区里轮询等待 [finder] 出现。
/// 调用方必须已经处于 `tester.runAsync` 回调中（参考解会用真实 isolate）。
Future<void> waitForReal(
  WidgetTester tester,
  Finder finder, {
  Duration timeout = const Duration(seconds: 12),
}) async {
  final Stopwatch watch = Stopwatch()..start();
  while (watch.elapsed < timeout) {
    await tester.pump();
    if (finder.evaluate().isNotEmpty) return;
    await Future<void>.delayed(const Duration(milliseconds: 5));
  }
  fail('Timed out waiting for $finder after ${timeout.inMilliseconds}ms');
}

/// 在真实异步区挂载 `ProductListPage` 并等待 [until] 出现。
/// 返回这次 `runAsync` 内部的真实异步工作。
Future<void> pumpListPageReal(
  WidgetTester tester, {
  required dynamic api,
  int pageSize = 20,
  required Finder until,
  Duration timeout = const Duration(seconds: 12),
}) async {
  await tester.runAsync(() async {
    await tester.pumpWidget(
      MaterialApp(
        theme: ThemeData(useMaterial3: true),
        home: ProductListPage(api: api, pageSize: pageSize),
      ),
    );
    await tester.pump();
    await waitForReal(tester, until, timeout: timeout);
  });
}

/// 升序第 95 百分位（nearest-rank）。
double percentile95(List<double> values) {
  if (values.isEmpty) return 0;
  final List<double> sorted = List<double>.from(values)..sort();
  final int index = (0.95 * sorted.length).ceil() - 1;
  return sorted[index.clamp(0, sorted.length - 1)];
}

double medianValue(List<double> values) {
  if (values.isEmpty) return 0;
  final List<double> sorted = List<double>.from(values)..sort();
  final int mid = sorted.length ~/ 2;
  if (sorted.length.isOdd) return sorted[mid];
  return (sorted[mid - 1] + sorted[mid]) / 2.0;
}

void emitPerfMetric(
  String metric,
  double actual,
  double threshold,
  String unit, {
  double? median,
  double? p95,
}) {
  final bool pass = actual <= threshold;
  print(
    'PERF_METRIC ${jsonEncode(<String, dynamic>{
      'metric': metric,
      'actual': double.parse(actual.toStringAsFixed(3)),
      'median': median == null ? null : double.parse(median.toStringAsFixed(3)),
      'p95': p95 == null ? null : double.parse(p95.toStringAsFixed(3)),
      'threshold': threshold,
      'unit': unit,
      'pass': pass,
    })}',
  );
}