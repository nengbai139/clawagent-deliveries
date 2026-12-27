/// 跨端适配的布局与数据边界配置（单一配置载体，不在页面里写魔法数字）。
///
/// 生效方式：编译期常量，修改后热重启 / 重新构建即可，无需环境变量。
/// 回滚值：singleColumnMaxWidth=600、twoColumnMaxWidth=1200、
/// minValidViewportWidth=0、maxValidViewportWidth=10000。
class LayoutConfig {
  const LayoutConfig._();

  static const double singleColumnMaxWidth = 600;
  static const double twoColumnMaxWidth = 1200;
  static const double minValidViewportWidth = 0;
  static const double maxValidViewportWidth = 10000;
  static const String seedAssetPath = 'assets/data/sessions.json';
  static const Duration defaultMockDelay = Duration.zero;
  static const int defaultFailTimes = 0;
}
