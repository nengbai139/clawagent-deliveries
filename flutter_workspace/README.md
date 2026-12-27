# 用户轨迹跨端采集 · Flutter 移动端跨端适配练习

## 背景与目标

一个「用户轨迹会话」采集应用：`MockApiClient` 从种子 JSON 读取 12 条跨端会话记录
（手机 / 平板 / 桌面），页面需要完成跨端响应式适配、加载/错误/空态、筛选联动与详情跳转。
初始 workspace 已提供模型（`lib/models/session.dart`）、模拟接口（`lib/api/mock_api_client.dart`）、
种子数据（`assets/data/sessions.json`）与布局配置（`lib/config/layout_config.dart`）；
你需要在 `lib/pages/` 与 `lib/filters/` 完成实现。

> 初始 workspace 不包含参考解与 verifier。参考解位于本交付仓库的 `reference/`，
> 独立校验器位于 `verifier/`。

## 目录树

```text
flutter_workspace/
├── pubspec.yaml
├── README.md                     # 本任务说明
├── assets/data/sessions.json     # 12 条虚构种子（含缺字段与超界记录）
├── lib/
│   ├── main.dart
│   ├── config/layout_config.dart # 断点/视口边界/种子路径的单一配置载体
│   ├── models/session.dart       # Session / TrajectoryPoint / DeviceType（已给）
│   ├── api/mock_api_client.dart  # MockApiClient / ApiException（已给）
│   ├── filters/session_filter.dart # TODO：filterSessions
│   └── pages/
│       ├── session_list_page.dart   # TODO：列表页
│       └── session_detail_page.dart # TODO：详情页
└── test/workspace_smoke_test.dart   # 初始冒烟测试（已通过）
```

## 公开契约（verifier 只依赖这些公开行为与 Key）

### 1. 模型 `Session.fromJson`

- `enum DeviceType { phone, tablet, desktop }`；`Session` 字段：
  `id, title, deviceType (可空), viewportWidth (double), startedAt (DateTime?, UTC), trajectory, validationErrors`，
  派生 `bool get isValid => validationErrors.isEmpty`。
- 容错解析，不抛异常：
  - `id` 缺失/空白 ⇒ `''`，错误码 `missing_id`；
  - `deviceType` 非三类之一或缺失 ⇒ `null`，错误码 `missing_device_type`；
  - `viewportWidth` 解析失败或缺失 ⇒ **按 0 处理**，错误码 `invalid_viewport_width`；
    数值 `<= 0` 或 `> 10000` ⇒ **保留原值**，错误码 `invalid_viewport_width`；
  - `startedAt` 缺失/非法 ⇒ `null`，错误码 `invalid_started_at`；
  - `trajectory` 非数组 ⇒ `[]`，错误码 `invalid_trajectory`；
  - 非对象记录 ⇒ 错误码 `invalid_record`，其余按缺字段处理。
- 种子 12 条中 `S-011`（缺 `deviceType`/`startedAt`）与 `S-012`（`viewportWidth=30000`）为无效记录，
  **不得预先过滤**，列表需全部渲染并用 `invalid` 标识。

### 2. `MockApiClient`

- 构造：`MockApiClient({String assetPath = 'assets/data/sessions.json',
  Duration delay = Duration.zero, int failTimes = 0, String? rawJson})`。
- `Future<List<Session>> fetchSessions()`：
  - 优先使用 `rawJson`，否则读取 `assetPath`（测试环境可直接读文件，应用内走 `rootBundle`）；
  - 前 `failTimes` 次调用抛 `ApiException`，之后成功；每次调用计数一次；
  - JSON 非法或根节点非数组抛 `ApiException`。

### 3. 筛选 `filterSessions`

```dart
enum TimeRange { all, last24h, last7d, last30d }

List<Session> filterSessions(
  List<Session> sessions, {
  DeviceType? deviceType,
  TimeRange timeRange = TimeRange.all,
  DateTime? now,
})
```

- 设备筛选：`deviceType != null` 时只保留同类型记录（无效记录只要类型匹配也保留）。
- 时间筛选：闭区间 `[now - duration, now]`（**含等于边界**，未来时间不算）；
  `startedAt == null` 的记录不匹配任何时间范围，但 `TimeRange.all` 下保留。
- `now` 为空时取 `DateTime.now()`；比较按 UTC 瞬间。

### 4. 列表页 `SessionListPage`

- 构造：`SessionListPage({super.key, required MockApiClient apiClient, DateTime? now})`。
- 进入页面即拉取数据；状态与 Key 契约：
  - 加载中：`Key('session-list-loading')`；
  - 错误态：`Key('session-list-error')` + 重试按钮 `Key('session-list-retry')`（重试重新拉取）；
  - 空结果：`Key('session-list-empty')`；
  - 列表卡片：`Key('session-card-<id>')`，无效记录额外有 `Key('invalid-badge-<id>')`；
    卡片显示标题（空标题回退 `未命名会话`）与 id；点按卡片 push `SessionDetailPage(session: session)`；
  - 筛选控件（放在可点击的 ChoiceChip/按钮上）：
    `device-filter-all/phone/tablet/desktop`、
    `time-filter-all/24h/7d/30d`，设备与时间筛选按 AND 组合；
  - 断点（按 `SafeArea` 内可用宽度，使用 `LayoutConfig` 常量）：
    `<= 600` 单列，`601..1200` 两列，`> 1200` 三列；
  - 必须用 `SafeArea` 处理刘海/侧边安全区，并用 `OrientationBuilder` 响应横竖屏切换；
  - 从详情页返回后保留当前筛选状态；筛选重置恢复全量（含无效记录）。

### 5. 详情页 `SessionDetailPage`

- 构造：`SessionDetailPage({super.key, required Session session})`，默认 `AppBar` 带返回按钮。
- 根节点 `Key('session-detail-<id>')`；字段文本（`Text`）及 Value：
  - `detail-session-id` ⇒ `session.id`
  - `detail-device-type` ⇒ `session.deviceType?.name ?? 'unknown'`
  - `detail-viewport-width` ⇒ `session.viewportWidth.toStringAsFixed(1)`
  - `detail-started-at` ⇒ `session.startedAt?.toUtc().toIso8601String() ?? 'unknown'`
  - `detail-trajectory-count` ⇒ `'${session.trajectory.length}'`
  - `detail-invalid-badge`（仅 `!isValid` 时存在）
- 标题为空回退 `未命名会话`；渲染轨迹点列表。

## 怎么跑

```bash
flutter --version     # 期望 Flutter 3.x / Dart 3.x（本交付实测 Flutter 3.50.4 / Dart 3.14.4）
cd flutter_workspace
flutter pub get
flutter test -r expanded          # 初始骨架冒烟测试：2 passed
```

参考解：

```bash
cd reference
flutter pub get
flutter test -r expanded          # 11 passed
```

独立 verifier（由交付仓库 `verifier/` 运行，不依赖被测工程自带测试）：

```bash
cd verifier
dart pub get
dart run run_verifier.dart --target ../reference
# 期望：分组统计 [功能] 11/11、[回归] 5/5、[边界] 6/6，
#       Total: 22/22 checks passed ... All verifier checks passed.
```

## 验收标准（练习侧）

1. 加载/错误（可重试）/空态/列表 12 条种子渲染正确，含缺字段与超界记录。
2. 断点 `600/601/1200/1201` 列数分别 `1/2/2/3`；横竖屏切换与 `SafeArea` 生效。
3. 设备与时间筛选（含等于边界、组合 AND）与列表→详情跳转、返回保留筛选状态可用。
4. 任何只做固定返回、丢弃无效记录、错误断点或省略安全区的实现应被 verifier 判不通过。
