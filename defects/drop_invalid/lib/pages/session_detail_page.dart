import 'package:flutter/material.dart';

import '../models/session.dart';

class SessionDetailPage extends StatelessWidget {
  const SessionDetailPage({super.key, required this.session});

  final Session session;

  @override
  Widget build(BuildContext context) {
    final title = session.title.isEmpty ? '未命名会话' : session.title;
    return Scaffold(
      appBar: AppBar(title: const Text('会话详情')),
      body: SafeArea(
        child: SingleChildScrollView(
          key: Key('session-detail-${session.id}'),
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: Theme.of(context).textTheme.titleLarge),
              const SizedBox(height: 12),
              _row('会话 ID', session.id, const Key('detail-session-id')),
              _row(
                '设备类型',
                session.deviceType?.name ?? 'unknown',
                const Key('detail-device-type'),
              ),
              _row(
                '视口宽度',
                session.viewportWidth.toStringAsFixed(1),
                const Key('detail-viewport-width'),
              ),
              _row(
                '开始时间',
                session.startedAt?.toUtc().toIso8601String() ?? 'unknown',
                const Key('detail-started-at'),
              ),
              _row(
                '轨迹点数',
                '${session.trajectory.length}',
                const Key('detail-trajectory-count'),
              ),
              if (!session.isValid)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: Text(
                    'invalid: ${session.validationErrors.join(', ')}',
                    key: const Key('detail-invalid-badge'),
                    style: TextStyle(color: Theme.of(context).colorScheme.error),
                  ),
                ),
              const SizedBox(height: 16),
              Text('轨迹点', style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 8),
              for (var i = 0; i < session.trajectory.length; i++)
                Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Text(
                    '[$i] x=${session.trajectory[i].x.toStringAsFixed(1)}, '
                    'y=${session.trajectory[i].y.toStringAsFixed(1)}, '
                    't=${session.trajectory[i].t.toStringAsFixed(1)}',
                  ),
                ),
            ],
          ),
        ),
      ),
    );
  }

  Widget _row(String label, String value, Key valueKey) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(width: 88, child: Text(label)),
          Expanded(child: Text(value, key: valueKey)),
        ],
      ),
    );
  }
}
