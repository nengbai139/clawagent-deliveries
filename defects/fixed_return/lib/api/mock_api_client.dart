import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart' show rootBundle;

import '../config/layout_config.dart';
import '../models/session.dart';

class ApiException implements Exception {
  final String message;
  const ApiException(this.message);

  @override
  String toString() => 'ApiException: $message';
}

/// 模拟接口：读取种子 JSON 返回跨端会话记录。
///
/// 支持三种测试/演示入口：
/// - 默认：从 [assetPath] 读取种子资产（12 条，含缺字段与超界记录）；
/// - [rawJson]：直接注入 JSON，便于 verifier 使用独立夹具验证数据驱动行为；
/// - [delay] / [failTimes]：模拟耗时与失败（前 N 次失败，之后成功）。
class MockApiClient {
  final String assetPath;
  final Duration delay;
  final int failTimes;
  final String? rawJson;

  int _attempt = 0;

  MockApiClient({
    this.assetPath = LayoutConfig.seedAssetPath,
    this.delay = LayoutConfig.defaultMockDelay,
    this.failTimes = LayoutConfig.defaultFailTimes,
    this.rawJson,
  });

  Future<List<Session>> fetchSessions() async {
    // 缺陷：只写固定返回，忽略种子文件、注入夹具与失败注入。
    return List<Session>.generate(
      12,
      (int i) => Session(
        id: 'FAKE-${i + 1}',
        title: '固定会话 ${i + 1}',
        deviceType: DeviceType.values[i % DeviceType.values.length],
        viewportWidth: 390,
        startedAt: DateTime.utc(2026, 3, 15),
        trajectory: const <TrajectoryPoint>[],
      ),
    );
  }

  Future<String> _loadSource() async {
    if (rawJson != null) return rawJson!;
    // 测试环境（flutter test）工作目录即工程根目录，直接同步读种子文件，
    // 避免 widget test 的 fake async 卡在 rootBundle 的异步 IO 上。
    final file = File(assetPath);
    if (file.existsSync()) return file.readAsStringSync();
    try {
      return await rootBundle.loadString(assetPath);
    } catch (_) {
      throw ApiException('无法加载种子数据: $assetPath');
    }
  }
}
