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
    _attempt += 1;
    if (delay > Duration.zero) {
      await Future<void>.delayed(delay);
    }
    if (_attempt <= failTimes) {
      throw const ApiException('模拟网络错误，请重试');
    }

    final source = await _loadSource();

    dynamic decoded;
    try {
      decoded = jsonDecode(source);
    } catch (_) {
      throw const ApiException('种子数据不是合法 JSON');
    }
    if (decoded is! List) {
      throw const ApiException('种子数据根节点必须是数组');
    }
    return decoded.map(Session.fromJson).toList(growable: false);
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
