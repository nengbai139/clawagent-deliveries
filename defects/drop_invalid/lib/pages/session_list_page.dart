import 'package:flutter/material.dart';

import '../api/mock_api_client.dart';
import '../config/layout_config.dart';
import '../filters/session_filter.dart';
import '../models/session.dart';
import 'session_detail_page.dart';

class SessionListPage extends StatefulWidget {
  const SessionListPage({super.key, required this.apiClient, this.now});

  final MockApiClient apiClient;
  final DateTime? now;

  @override
  State<SessionListPage> createState() => _SessionListPageState();
}

class _SessionListPageState extends State<SessionListPage> {
  List<Session> _sessions = const <Session>[];
  bool _loading = true;
  String? _error;
  DeviceType? _deviceFilter;
  TimeRange _timeRange = TimeRange.all;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final sessions = await widget.apiClient.fetchSessions();
      if (!mounted) return;
      setState(() {
        _sessions = sessions;
        _loading = false;
      });
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _error = error.toString();
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('用户轨迹 · 跨端采集')),
      body: SafeArea(
        child: OrientationBuilder(
          builder: (context, orientation) {
            if (_loading) {
              return const Center(
                child: CircularProgressIndicator(
                  key: Key('session-list-loading'),
                ),
              );
            }
            if (_error != null) {
              return Center(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        '加载失败：$_error',
                        key: const Key('session-list-error'),
                        textAlign: TextAlign.center,
                      ),
                      const SizedBox(height: 12),
                      ElevatedButton(
                        key: const Key('session-list-retry'),
                        onPressed: _load,
                        child: const Text('重试'),
                      ),
                    ],
                  ),
                ),
              );
            }

            final filtered = filterSessions(
              _sessions,
              deviceType: _deviceFilter,
              timeRange: _timeRange,
              now: widget.now,
            ).where((Session s) => s.isValid).toList();

            return Column(
              children: [
                _buildFilters(),
                Expanded(
                  child: filtered.isEmpty
                      ? const Center(
                          child: Text(
                            '暂无匹配的会话',
                            key: Key('session-list-empty'),
                          ),
                        )
                      : _buildGrid(filtered, orientation),
                ),
              ],
            );
          },
        ),
      ),
    );
  }

  Widget _buildFilters() {
    return Padding(
      padding: const EdgeInsets.fromLTRB(8, 8, 8, 0),
      child: Wrap(
        spacing: 6,
        runSpacing: 4,
        children: [
          for (final entry in <String, DeviceType?>{
            'device-filter-all': null,
            'device-filter-phone': DeviceType.phone,
            'device-filter-tablet': DeviceType.tablet,
            'device-filter-desktop': DeviceType.desktop,
          }.entries)
            ChoiceChip(
              key: Key(entry.key),
              label: Text(_deviceLabel(entry.value)),
              selected: _deviceFilter == entry.value,
              onSelected: (_) => setState(() => _deviceFilter = entry.value),
            ),
          for (final entry in <String, TimeRange>{
            'time-filter-all': TimeRange.all,
            'time-filter-24h': TimeRange.last24h,
            'time-filter-7d': TimeRange.last7d,
            'time-filter-30d': TimeRange.last30d,
          }.entries)
            ChoiceChip(
              key: Key(entry.key),
              label: Text(_timeRangeLabel(entry.value)),
              selected: _timeRange == entry.value,
              onSelected: (_) => setState(() => _timeRange = entry.value),
            ),
        ],
      ),
    );
  }

  Widget _buildGrid(List<Session> sessions, Orientation orientation) {
    return LayoutBuilder(
      builder: (context, constraints) {
        final width = constraints.maxWidth;
        final int columns;
        if (width <= LayoutConfig.singleColumnMaxWidth) {
          columns = 1;
        } else if (width <= LayoutConfig.twoColumnMaxWidth) {
          columns = 2;
        } else {
          columns = 3;
        }
        return GridView.builder(
          key: const Key('session-list-grid'),
          padding: const EdgeInsets.all(8),
          gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
            crossAxisCount: columns,
            mainAxisSpacing: 8,
            crossAxisSpacing: 8,
            mainAxisExtent: orientation == Orientation.landscape ? 116 : 132,
          ),
          itemCount: sessions.length,
          itemBuilder: (context, index) {
            final session = sessions[index];
            return _SessionCard(
              session: session,
              onTap: () {
                Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => SessionDetailPage(session: session),
                  ),
                );
              },
            );
          },
        );
      },
    );
  }

  static String _deviceLabel(DeviceType? type) {
    switch (type) {
      case null:
        return '全部设备';
      case DeviceType.phone:
        return '手机';
      case DeviceType.tablet:
        return '平板';
      case DeviceType.desktop:
        return '桌面';
    }
  }

  static String _timeRangeLabel(TimeRange range) {
    switch (range) {
      case TimeRange.all:
        return '全部时间';
      case TimeRange.last24h:
        return '近24小时';
      case TimeRange.last7d:
        return '近7天';
      case TimeRange.last30d:
        return '近30天';
    }
  }
}

class _SessionCard extends StatelessWidget {
  const _SessionCard({required this.session, required this.onTap});

  final Session session;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final title = session.title.isEmpty ? '未命名会话' : session.title;
    final device = session.deviceType?.name ?? 'unknown';
    final started = session.startedAt?.toUtc().toIso8601String() ?? 'unknown';
    return Card(
      margin: EdgeInsets.zero,
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        key: Key('session-card-${session.id}'),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Text(
                      title,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.titleSmall,
                    ),
                  ),
                  if (!session.isValid)
                    Container(
                      key: Key('invalid-badge-${session.id}'),
                      margin: const EdgeInsets.only(left: 4),
                      padding: const EdgeInsets.symmetric(
                        horizontal: 4,
                        vertical: 1,
                      ),
                      decoration: BoxDecoration(
                        color: Theme.of(context).colorScheme.errorContainer,
                        borderRadius: BorderRadius.circular(4),
                      ),
                      child: const Text('invalid', style: TextStyle(fontSize: 10)),
                    ),
                ],
              ),
              Text(
                session.id,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.bodySmall,
              ),
              Text(
                '$device · ${session.viewportWidth.toStringAsFixed(1)}px',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.bodySmall,
              ),
              Text(
                started,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.bodySmall,
              ),
              Text(
                '轨迹点 ${session.trajectory.length}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.bodySmall,
              ),
            ],
          ),
        ),
      ),
    );
  }
}
