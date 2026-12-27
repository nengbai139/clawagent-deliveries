# Verifier 独立设计与复核记录（订单 20936）

- 角色：独立校验器（与 `reference/` 实现分离，由另一路径的工程师视角设计复核）。
- 被测公开契约来源：`flutter_workspace/README.md` §公开契约（模型、MockApiClient、筛选、页面 Key 与断点）。

## 独立性与覆盖复核清单

| 检查项 | 做法 | 结论 |
|---|---|---|
| 不依赖参考解内部变量/私有类名 | `verifier_test.dart` 只 import 公开入口：`models/session.dart`、`api/mock_api_client.dart`、`filters/session_filter.dart`、`pages/session_*.dart`，并以 Key 与渲染几何断言 | 通过 |
| 不执行被测工程自带测试 | `run_verifier.dart` 复制被测工程时排除 `test/` 与 `dart_test.yaml`，再注入 `verifier_test.dart`；`defects/fake_target_tests`（自带全绿测试）实测 3/22 不通过 | 通过 |
| 不看私有实现名 | 列数以首行卡片 `Rect` 几何计算，兼容 `GridView`（参考解）与 `Wrap`（替代实现），矩阵实测两种实现均 22/22 | 通过 |
| 功能覆盖 | 12 条种子渲染、设备/时间筛选（含 AND 组合）、列表→详情跳转与字段、加载/错误/重试、空态、`SafeArea` 与横竖屏、100 次渲染 P95 | 通过（11 条） |
| 回归覆盖 | 缺字段/超界记录不被预过滤、筛选重置恢复全量、详情返回保留筛选状态、窄/宽视口错误态、MockApiClient 契约 | 通过（5 条） |
| 边界覆盖 | 600/601/1200/1201（3 次采样取中位数）、解析失败按 0 且无效、超界保留原值且无效、缺字段不崩溃、时间闭区间含等于、极窄/极宽不溢出 | 通过（6 条） |
| 正确性/交互/性能 | 模型与筛选纯函数断言、真实 tap/pump 交互、100 次列表渲染排序取第 95 位 P95（阈值 400ms） | 通过 |
| 拦截规则 | 空实现（骨架）、固定返回、错误断点、丢弃无效记录、缺 `SafeArea`、伪装全绿测试均返回非 0；跳过断言/用例数不足（<22）判失败 | 通过 |

## 复核结论

- 参考解与替代正确实现均 22/22（`All verifier checks passed.`）。
- 6 类不完整/规避样本均被拦截（详见 `docs/orders/20936.md` §7.4）。
- 性能口径：100 次列表渲染（60 条记录）P95=142.55ms（参考解）/ 154.42ms（替代实现），
  均在 400ms 阈值内，实测环境为 Linux aarch64 debug widget test。
