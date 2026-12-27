import '../config/layout_config.dart';

/// 设备类型枚举限定为手机、平板、桌面三类；缺字段/未知值用 null 表示。
enum DeviceType { phone, tablet, desktop }

class TrajectoryPoint {
  final double x;
  final double y;
  final double t;

  const TrajectoryPoint({required this.x, required this.y, required this.t});

  factory TrajectoryPoint.fromJson(dynamic raw) {
    final map = raw is Map ? raw : const <String, dynamic>{};
    return TrajectoryPoint(
      x: _toDouble(map['x']) ?? 0,
      y: _toDouble(map['y']) ?? 0,
      t: _toDouble(map['t']) ?? 0,
    );
  }

  Map<String, dynamic> toJson() => {'x': x, 'y': y, 't': t};
}

double? _toDouble(dynamic value) {
  if (value is num) return value.toDouble();
  if (value is String) return double.tryParse(value.trim());
  return null;
}

/// 轨迹会话模型。
///
/// 解析采用容错策略：缺字段/超界记录不抛异常，而是保留原始值并写入
/// [validationErrors]，由 UI 标识为 invalid，保证种子数据不被预先过滤。
class Session {
  final String id;
  final String title;
  final DeviceType? deviceType;
  final double viewportWidth;
  final DateTime? startedAt;
  final List<TrajectoryPoint> trajectory;
  final List<String> validationErrors;

  const Session({
    required this.id,
    required this.title,
    required this.deviceType,
    required this.viewportWidth,
    required this.startedAt,
    required this.trajectory,
    this.validationErrors = const <String>[],
  });

  bool get isValid => validationErrors.isEmpty;

  factory Session.fromJson(dynamic raw) {
    final errors = <String>[];
    if (raw is! Map) {
      errors.add('invalid_record');
    }
    final map = raw is Map ? raw : const <String, dynamic>{};

    final idRaw = map['id'];
    final id = idRaw is String ? idRaw.trim() : '';
    if (id.isEmpty) errors.add('missing_id');

    final titleRaw = map['title'];
    final title = titleRaw is String ? titleRaw : '';

    DeviceType? deviceType;
    final deviceRaw = map['deviceType'];
    if (deviceRaw is String) {
      final key = deviceRaw.trim().toLowerCase();
      for (final candidate in DeviceType.values) {
        if (candidate.name == key) deviceType = candidate;
      }
    }
    if (deviceType == null) errors.add('missing_device_type');

    // 解析失败按 0 处理并标记无效；超界值保留原值并标记无效。
    final parsedWidth = _toDouble(map['viewportWidth']);
    final double viewportWidth;
    if (parsedWidth == null) {
      viewportWidth = 0;
      errors.add('invalid_viewport_width');
    } else {
      viewportWidth = parsedWidth;
      if (viewportWidth <= LayoutConfig.minValidViewportWidth ||
          viewportWidth > LayoutConfig.maxValidViewportWidth) {
        errors.add('invalid_viewport_width');
      }
    }

    DateTime? startedAt;
    final startedRaw = map['startedAt'];
    if (startedRaw is String && startedRaw.trim().isNotEmpty) {
      startedAt = DateTime.tryParse(startedRaw.trim());
    }
    if (startedAt == null) {
      errors.add('invalid_started_at');
    }

    List<TrajectoryPoint> trajectory;
    final trajectoryRaw = map['trajectory'];
    if (trajectoryRaw is List) {
      trajectory = trajectoryRaw
          .where((item) => item is Map)
          .map(TrajectoryPoint.fromJson)
          .toList(growable: false);
    } else {
      trajectory = const <TrajectoryPoint>[];
      errors.add('invalid_trajectory');
    }

    return Session(
      id: id,
      title: title,
      deviceType: deviceType,
      viewportWidth: viewportWidth,
      startedAt: startedAt,
      trajectory: trajectory,
      validationErrors: List<String>.unmodifiable(errors),
    );
  }

  Map<String, dynamic> toJson() => {
        'id': id,
        'title': title,
        'deviceType': deviceType?.name,
        'viewportWidth': viewportWidth,
        'startedAt': startedAt?.toUtc().toIso8601String(),
        'trajectory': trajectory.map((p) => p.toJson()).toList(growable: false),
      };
}
