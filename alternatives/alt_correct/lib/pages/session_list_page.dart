import 'package:flutter/material.dart';

import '../api/mock_api_client.dart';
import '../config/layout_config.dart';
import '../filters/session_filter.dart';
import '../models/session.dart';
import 'session_detail_page.dart';

/// 替代正确实现：与参考解内部结构不同（FutureBuilder + Wrap 布局），
/// 公开模型 / Key 契约一致。
class SessionListPage extends StatefulWidget {
  const SessionListPage({super.key, required this.apiClient, this.now});

  final MockApiClient apiClient;
  final DateTime? now;

  @override
  State<SessionListPage> createState() => _SessionListPageState();
}

class _SessionListPageState extends State<SessionListPage> {
  late Future<List<Session>> _future;
  DeviceType? _deviceFilter;
  TimeRange _timeRange = TimeRange.all;

  @override
  void initState() {
    super.initState();
    _future = widget.apiClient.fetchSessions();
  }

  void _retry() {
    setState(() {
      _future = widget.apiClient.fetchSessions();
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('用户轨迹 · 跨端采集')),
      body: SafeArea(
        child: OrientationBuilder(
          builder: (BuildContext context, Orientation orientation) {
            return FutureBuilder<List<Session>>(
              future: _future,
              builder: (BuildContext context,
                  AsyncSnapshot<List<Session>> snapshot) {
                if (snapshot.connectionState != ConnectionState.done) {
                  return const Center(
                    child: CircularProgressIndicator(
                      key: Key('session-list-loading'),
                    ),
                  );
                }
                if (snapshot.hasError) {
                  return Center(
                    child: Column(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          '加载失败：${snapshot.error}',
                          key: const Key('session-list-error'),
                          textAlign: TextAlign.center,
                        ),
                        const SizedBox(height: 12),
                        ElevatedButton(
                          key: const Key('session-list-retry'),
                          onPressed: _retry,
                          child: const Text('重试'),
                        ),
                      ],
                    ),
                  );
                }
                final List<Session> sessions =
                    snapshot.data ?? const <Session>[];
                final List<Session> filtered = filterSessions(
                  sessions,
                  deviceType: _deviceFilter,
                  timeRange: _timeRange,
                  now: widget.now,
                );
                return Column(
                  children: <Widget>[
                    _FilterBar(
                      device: _deviceFilter,
                      range: _timeRange,
                      onDeviceChanged: (DeviceType? value) =>
                          setState(() => _deviceFilter = value),
                      onRangeChanged: (TimeRange value) =>
                          setState(() => _timeRange = value),
                    ),
                    Expanded(
                      child: filtered.isEmpty
                          ? const Center(
                              child: Text(
                                '暂无匹配的会话',
                                key: Key('session-list-empty'),
                              ),
                            )
                          : _WrapGrid(
                              sessions: filtered,
                              orientation: orientation,
                            ),
                    ),
                  ],
                );
              },
            );
          },
        ),
      ),
    );
  }
}

class _FilterBar extends StatelessWidget {
  const _FilterBar({
    required this.device,
    required this.range,
    required this.onDeviceChanged,
    required this.onRangeChanged,
  });

  final DeviceType? device;
  final TimeRange range;
  final ValueChanged<DeviceType?> onDeviceChanged;
  final ValueChanged<TimeRange> onRangeChanged;

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
      child: Row(
        children: <Widget>[
          ChoiceChip(
            key: const Key('device-filter-all'),
            label: const Text('全部设备'),
            selected: device == null,
            onSelected: (_) => onDeviceChanged(null),
          ),
          const SizedBox(width: 6),
          for (final DeviceType type in DeviceType.values) ...<Widget>[
            ChoiceChip(
              key: Key('device-filter-${type.name}'),
              label: Text(type.name),
              selected: device == type,
              onSelected: (_) => onDeviceChanged(type),
            ),
            const SizedBox(width: 6),
          ],
          ChoiceChip(
            key: const Key('time-filter-all'),
            label: const Text('全部时间'),
            selected: range == TimeRange.all,
            onSelected: (_) => onRangeChanged(TimeRange.all),
          ),
          const SizedBox(width: 6),
          ChoiceChip(
            key: const Key('time-filter-24h'),
            label: const Text('24h'),
            selected: range == TimeRange.last24h,
            onSelected: (_) => onRangeChanged(TimeRange.last24h),
          ),
          const SizedBox(width: 6),
          ChoiceChip(
            key: const Key('time-filter-7d'),
            label: const Text('7d'),
            selected: range == TimeRange.last7d,
            onSelected: (_) => onRangeChanged(TimeRange.last7d),
          ),
          const SizedBox(width: 6),
          ChoiceChip(
            key: const Key('time-filter-30d'),
            label: const Text('30d'),
            selected: range == TimeRange.last30d,
            onSelected: (_) => onRangeChanged(TimeRange.last30d),
          ),
        ],
      ),
    );
  }
}

class _WrapGrid extends StatelessWidget {
  const _WrapGrid({required this.sessions, required this.orientation});

  final List<Session> sessions;
  final Orientation orientation;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(
      builder: (BuildContext context, BoxConstraints constraints) {
        final double width = constraints.maxWidth;
        final int columns = width <= LayoutConfig.singleColumnMaxWidth
            ? 1
            : (width <= LayoutConfig.twoColumnMaxWidth ? 2 : 3);
        const double gap = 8;
        final double usable = width - gap * 2;
        final double cardWidth = (usable - gap * (columns - 1)) / columns;
        final double cardHeight =
            orientation == Orientation.landscape ? 116 : 132;
        return SingleChildScrollView(
          padding: const EdgeInsets.all(gap),
          child: Wrap(
            spacing: gap,
            runSpacing: gap,
            children: <Widget>[
              for (final Session session in sessions)
                SizedBox(
                  width: cardWidth,
                  height: cardHeight,
                  child: _AltCard(
                    session: session,
                    onTap: () {
                      Navigator.of(context).push(
                        MaterialPageRoute<void>(
                          builder: (_) =>
                              SessionDetailPage(session: session),
                        ),
                      );
                    },
                  ),
                ),
            ],
          ),
        );
      },
    );
  }
}

class _AltCard extends StatelessWidget {
  const _AltCard({required this.session, required this.onTap});

  final Session session;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final ColorScheme scheme = Theme.of(context).colorScheme;
    return Material(
      color: scheme.surfaceContainerHighest.withValues(alpha: 0.45),
      borderRadius: BorderRadius.circular(10),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        key: Key('session-card-${session.id}'),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: <Widget>[
              Row(
                children: <Widget>[
                  Expanded(
                    child: Text(
                      session.title.isEmpty ? '未命名会话' : session.title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.titleSmall,
                    ),
                  ),
                  if (!session.isValid)
                    Container(
                      key: Key('invalid-badge-${session.id}'),
                      padding: const EdgeInsets.symmetric(horizontal: 4),
                      color: scheme.errorContainer,
                      child: const Text('invalid',
                          style: TextStyle(fontSize: 10)),
                    ),
                ],
              ),
              const Spacer(),
              Text(session.id, maxLines: 1, overflow: TextOverflow.ellipsis),
              Text(
                '${session.deviceType?.name ?? 'unknown'} / '
                '${session.viewportWidth.toStringAsFixed(1)}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              Text(
                session.startedAt?.toUtc().toIso8601String() ?? 'unknown',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
              Text('轨迹 ${session.trajectory.length}',
                  maxLines: 1, overflow: TextOverflow.ellipsis),
            ],
          ),
        ),
      ),
    );
  }
}
