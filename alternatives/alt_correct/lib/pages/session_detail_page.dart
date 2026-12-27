import 'package:flutter/material.dart';

import '../models/session.dart';

/// 替代正确实现：使用 ListView + 列表项组织详情信息。
class SessionDetailPage extends StatelessWidget {
  const SessionDetailPage({super.key, required this.session});

  final Session session;

  @override
  Widget build(BuildContext context) {
    final List<MapEntry<String, String>> fields =
        <MapEntry<String, String>>[
      MapEntry<String, String>('detail-session-id', session.id),
      MapEntry<String, String>(
        'detail-device-type',
        session.deviceType?.name ?? 'unknown',
      ),
      MapEntry<String, String>(
        'detail-viewport-width',
        session.viewportWidth.toStringAsFixed(1),
      ),
      MapEntry<String, String>(
        'detail-started-at',
        session.startedAt?.toUtc().toIso8601String() ?? 'unknown',
      ),
      MapEntry<String, String>(
        'detail-trajectory-count',
        '${session.trajectory.length}',
      ),
    ];
    return Scaffold(
      appBar: AppBar(title: const Text('会话详情')),
      body: SafeArea(
        child: ListView(
          key: Key('session-detail-${session.id}'),
          padding: const EdgeInsets.all(16),
          children: <Widget>[
            Text(
              session.title.isEmpty ? '未命名会话' : session.title,
              style: Theme.of(context).textTheme.titleLarge,
            ),
            const SizedBox(height: 8),
            for (final MapEntry<String, String> entry in fields)
              ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(entry.key),
                subtitle: Text(entry.value, key: Key(entry.key)),
              ),
            if (!session.isValid)
              Text(
                'invalid: ${session.validationErrors.join(', ')}',
                key: const Key('detail-invalid-badge'),
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
            const SizedBox(height: 12),
            Text('轨迹点',
                style: Theme.of(context).textTheme.titleMedium),
            for (var i = 0; i < session.trajectory.length; i++)
              Text(
                '记录 $i: '
                '(${session.trajectory[i].x.toStringAsFixed(1)}, '
                '${session.trajectory[i].y.toStringAsFixed(1)}, '
                '${session.trajectory[i].t.toStringAsFixed(1)})',
              ),
          ],
        ),
      ),
    );
  }
}
