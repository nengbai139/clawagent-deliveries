# 任务说明（B5 · Flutter 移动端 · 需求变更）

## 1. 场景与目标

移动端「个人资料」模块包含两个联动页面：

- `ProfilePage`（展示页）：挂载时从 `ApiClient.fetchProfile()` 拉取资料，展示头像与 5 个文本字段（姓名、手机、邮箱、城市、简介），提供「编辑资料」入口。
- `EditPage`（编辑页）：由展示页进入，回显当前资料；用户修改后保存，调用 `ApiClient.updateProfile(profile)`，成功后带更新后的 `UserProfile` 返回展示页并刷新展示。

`ApiClient` 为抽象接口；`MockApiClient` 是离线桩：返回内存中的 fixture（默认种子为虚构用户「林晓」），支持注入失败（`failNextFetch` / `failNextUpdate`）与请求挂起（`fetchGate` / `updateGate`），不发起任何网络请求。

后端 `updateProfile` 是**整对象覆盖**语义（传入对象会整体替换服务端记录），不是 PATCH 局部更新。

## 2. 第一轮（基线，已存在于初始 workspace）

初始 workspace 已实现并作为**回归基线**（对应 `Regression` 组与 `UserProfile` 模型测试，初始即通过）：

| 能力 | 位置 | 基线行为 |
|---|---|---|
| 模型解析 | `lib/models/user_profile.dart` | `fromJson` 对缺失字段、`null`、非字符串统一回落 `''`；`toJson` 输出 7 个字段 |
| 接口抽象与离线桩 | `lib/services/api_client.dart`、`mock_api_client.dart` | `fetchProfile` / `updateProfile`；`updateProfile` 整对象覆盖并记录 `updateCalls`/`updateHistory` |
| 展示页 | `lib/pages/profile_page.dart` | 加载态 `Key('profile_loading')`；展示 5 个字段 `Text`（`profile_name` 等）；空头像展示默认占位 `Key('profile_avatar_default')`；挂载只请求一次 |
| 编辑页骨架 | `lib/pages/edit_page.dart` | `Key('edit_*_field')` 输入框、`Key('save_button')`、`Key('cancel_button')`、`Key('form_error')`、`Key('edit_error')` 容器；取消返回不调接口 |
| 模型/接口基线 | — | 展示页正常加载、取消编辑不影响展示、旧数据（缺 `city`/`bio`/`avatarUrl`）不抛异常 |

## 3. 第二轮需求变更（需要实现的部分）

### 3.1 变更 R2-1：编辑页回显既有字段（含新增字段 `city`）

- 打开 `EditPage` 时，5 个输入框必须预填当前 `profile` 的 `name` / `mobile` / `email` / `city` / `bio`（初始 workspace 中 `_prefillFromProfile` 为空，是 TODO(2)）。
- 第一轮模型已有 `city` 字段，但编辑页此前未纳入表单；本轮要求 `city` 可编辑并随保存回写到展示页。
- 取消后再进入编辑页，必须回显已保存的值，不得残留上次未保存的输入。

### 3.2 变更 R2-2：局部更新语义（空白 = 保留旧值）

用户清空某个可选字段时，不应把服务端既有值覆盖为空。实现方式不限，但公开行为必须等价于 `mergeProfile(base, patch)`（初始 workspace 中 `mergeProfile` 直接返回 `base`，是 TODO(3)）：

- 可编辑字段：`name`、`mobile`、`email`、`city`、`bio`。
- 补丁值缺失、为 `null`、非字符串、空字符串或纯空白（`trim()` 后为空）⇒ 保留 `base` 原值。
- 补丁值为非空字符串 ⇒ 以 `trim()` 后的值覆盖。
- `id` 与 `avatarUrl` 始终保留 `base` 的值。
- 缺失字段不得抛异常。
- 提交给 `updateProfile` 的必须是合并后的完整 `UserProfile`（因为后端整对象覆盖）。
- 初始 `_save` 直接用表单值构造整对象提交且不调用 `mergeProfile`，是既有的**回归风险点**。

### 3.3 变更 R2-3：表单校验

保存前必须校验；校验失败时：不调用 `updateProfile`、停留在编辑页、在 `Key('form_error')` 的 `Text` 中展示非空错误文案。

校验规则（作用于待提交结果，`name` 额外针对表单原始输入判定）：

| 字段 | 规则 |
|---|---|
| 姓名 | 表单输入 `trim()` 后不能为空；合并后的 `name` 长度 ≤ 20 |
| 邮箱 | 合并后的 `email` 为空串时允许；非空时必须匹配 `^[^@\s]+@[^@\s]+\.[^@\s]+$` |
| 手机 | 合并后的 `mobile` 为空串时允许；非空时必须匹配 `^1\d{10}$` |
| 简介 | 合并后的 `bio` 长度 ≤ 100 |

注意：清空邮箱/手机且旧值合法时，按 R2-2 保留旧值，合并结果仍然合法；清空姓名则按上表直接判为校验失败。

### 3.4 变更 R2-4：错误态、重试与交互

1. **展示页加载失败**：`fetchProfile()` 抛异常时进入错误态，展示非空文案 `Text`（`Key('profile_error')`）与重试按钮（`Key('retry_button')`）；点击重试重新请求，成功后展示资料（初始 workspace 中 `_buildErrorState` 返回 `SizedBox.shrink()`，是 TODO(1)）。
2. **编辑页保存失败**：`updateProfile()` 抛异常时停留在编辑页，展示非空文案 `Text`（`Key('edit_error')`），保留用户当前输入；再次点击保存可重试，成功后正常返回并刷新展示页。
3. **防重复提交**：保存请求进行中再次点击保存按钮不得发起第二次 `updateProfile` 调用（可用禁用按钮或入口守卫实现）。
4. 校验失败后修正输入，应能再次保存成功，且 `form_error` 消失。

## 4. 公开契约（实现必须保留的 Key 与行为）

verifier 只通过 widget tree 的公开行为与以下 `Key` 断言，不探测私有字段或函数名；不同正确实现（例如不提供 `mergeProfile` 公开函数、使用 `FutureBuilder`、使用 `TextFormField` 等）只要行为与 Key 一致即可通过。

### 4.1 `ProfilePage(api: ApiClient)`

| Key | 节点类型 | 契约 |
|---|---|---|
| `profile_loading` | `CircularProgressIndicator` | 请求进行中可见 |
| `profile_error` | `Text` | 加载失败时可见，`data` 非空 |
| `retry_button` | 可点击按钮 | 加载失败时可见；点击后重新调用 `fetchProfile` |
| `profile_name` / `profile_mobile` / `profile_email` / `profile_city` / `profile_bio` | `Text` | `data` 等于当前资料对应字段值 |
| `profile_avatar_default` | Widget | `avatarUrl` 为空时展示默认占位 |
| `profile_avatar` | Widget | `avatarUrl` 非空时展示头像 |
| `edit_button` | 可点击按钮 | 点击进入 `EditPage(api: api, profile: 当前资料)` |

- 挂载时只调用一次 `fetchProfile`；父级以相同参数重建 `ProfilePage` 不得重复请求。
- 编辑页返回 `UserProfile` 时更新展示；返回 `null`（取消）时不改变展示、不调用接口。

### 4.2 `EditPage(api: ApiClient, profile: UserProfile)`

| Key | 节点类型 | 契约 |
|---|---|---|
| `edit_name_field` / `edit_mobile_field` / `edit_email_field` / `edit_city_field` / `edit_bio_field` | 含 `EditableText` 的输入框 | 打开时回显 `profile` 对应字段（`controller.text` 等于字段值） |
| `form_error` | `Text` | 校验失败时可见，`data` 非空 |
| `edit_error` | `Text` | 保存失败时可见，`data` 非空 |
| `save_button` | 可点击按钮 | 触发校验 → 合并 → `updateProfile`；成功后 `Navigator.pop(updated)` |
| `cancel_button` | 可点击按钮 | `Navigator.pop(null)`，不调用接口 |

### 4.3 `UserProfile` 模型

- 构造参数：必填 `id`，其余 `name` / `mobile` / `email` / `city` / `bio` / `avatarUrl` 默认 `''`。
- `fromJson`：`id/name/mobile/email/city/bio/avatarUrl` 缺失或 `null` 或非字符串 ⇒ `''`；未知字段忽略；`toJson` 仅输出 7 个已知字段。
- `MockApiClient` 公开计数与开关：`fetchCalls`、`updateCalls`、`updateHistory`、`failNextFetch`、`failNextUpdate`、`fetchGate`、`updateGate`。

## 5. 初始 workspace 的缺陷埋点

| 编号 | 位置 | 现状 | 对应验收行为 |
|---|---|---|---|
| TODO(1) | `workspace/lib/pages/profile_page.dart::_buildErrorState` | 返回 `SizedBox.shrink()`，错误态无文案与重试按钮 | R2-4 展示页错误态 + 重试 |
| TODO(2) | `workspace/lib/pages/edit_page.dart::_prefillFromProfile` | 空实现，输入框保持空白 | R2-1 回显 |
| TODO(3) | `workspace/lib/pages/edit_page.dart::mergeProfile` | 直接返回 `base` | R2-2 合并语义 |
| 回归风险 | `workspace/lib/pages/edit_page.dart::_save` | 未调用 `mergeProfile`，直接以表单值整对象覆盖；无校验、无保存失败错误态、无防重复提交 | R2-2 / R2-3 / R2-4 |

初始 workspace 可编译、可运行测试，**不会编译报错**；权威测试实测 `8 passed / 13 failed`（通过项为模型/回归基线）。

## 6. 完成判据

1. `verifier/tests/profile_flow_test.dart` 的 21 条用例在 `reference_solution` 上全部通过（错误率 0）。
2. 初始 `workspace` 在同一套权威测试上至少 1 条失败（实测 13 条失败）。
3. 另一种正确实现（不依赖参考解内部结构）同样 21/21 通过。
4. 不完整实现（缺回显 / 缺合并 / 缺错误态）与规避实现（写死数据 / 跳过校验 / 吞掉保存失败 / 篡改测试）均不通过。
5. 页面代码不含写死 fixture 数据；交付目录每个文件均在 `SOURCES.md` 有来源与授权记录。

## 7. 参考解与多实现说明

- `reference_solution/`：补全 TODO(1)(2)(3)，`_save` 依次执行「构造补丁 → `mergeProfile` → `_validate` → 防重复提交 → `updateProfile` → 失败则展示 `edit_error` 并保留输入」，成功出栈返回更新后的 `UserProfile`。
- `verifier/fixtures/alt_correct/`：另一种正确实现——展示页用 `FutureBuilder` + 单个 `Future` 状态；编辑页不提供 `mergeProfile` 公开函数、用字段规格表与私有合并方法、用入口标志拦截重复提交、`ElevatedButton` 代替 `FilledButton`。用于证明 verifier 不绑定内部实现。
- `verifier/fixtures/incomplete_*`、`cheat_*`、`tampered_test_all_pass.dart`：不完整实现与规避测试的样本，`verifier/verify.sh` 自动断言它们均失败。

## 8. 范围边界（不包含）

- 不做真实后端服务、数据库、登录/鉴权、原生平台通道、真实网络头像加载（`avatarUrl` 非空仅展示 `CircleAvatar`，测试使用空头像 fixture）。
- 不要求状态管理框架、路由框架或第三方依赖；不得引入额外第三方包（当前仅 Flutter SDK）。
- 不要求“清空可选字段以真正置空”的能力：按 R2-2，空串/纯空白一律保留旧值。
