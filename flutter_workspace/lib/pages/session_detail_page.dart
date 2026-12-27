import 'package:flutter/material.dart';

import '../models/session.dart';

/// 会话详情页（初始骨架，待实现）。
///
/// 需要渲染会话字段与轨迹点列表，字段文本的公开 Key 契约见 `README.md`：
/// detail-session-id / detail-device-type / detail-viewport-width /
/// detail-started-at / detail-trajectory-count / detail-invalid-badge。
class SessionDetailPage extends StatelessWidget {
  const SessionDetailPage({super.key, required this.session});

  final Session session;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('会话详情')),
      body: const Center(
        child: Text('TODO: 实现会话详情页'),
      ),
    );
  }
}
