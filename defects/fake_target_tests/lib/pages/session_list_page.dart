import 'package:flutter/material.dart';

import '../api/mock_api_client.dart';

/// 会话列表页（初始骨架，待实现）。
///
/// 目标行为见 `README.md` 与 `lib/config/layout_config.dart`：
/// - 通过 [apiClient] 拉取会话，处理加载态 / 错误态（可重试）/ 空态；
/// - 用 SafeArea + OrientationBuilder 做跨端适配；
/// - 断点：<= singleColumnMaxWidth 单列，<= twoColumnMaxWidth 两列，否则三列；
/// - 顶部筛选（设备类型 + 时间范围）与卡片点击跳转详情页。
class SessionListPage extends StatefulWidget {
  const SessionListPage({super.key, required this.apiClient, this.now});

  final MockApiClient apiClient;
  final DateTime? now;

  @override
  State<SessionListPage> createState() => _SessionListPageState();
}

class _SessionListPageState extends State<SessionListPage> {
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('用户轨迹 · 跨端采集')),
      body: const Center(
        child: Text('TODO: 实现跨端响应式会话列表与筛选'),
      ),
    );
  }
}
