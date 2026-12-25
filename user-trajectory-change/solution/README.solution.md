# 参考解说明

本目录是 `user-trajectory-change` 的参考实现，对应 `requirements/brief.md` 中的两轮需求变更。
初始状态见 `../workspace/`，参考解与初始 workspace 的差异如下。

## 1. 改动文件

| 文件 | 作用 |
|---|---|
| `solution/server/trajectoryStore.js` | 规则校验（`truncate` 0–200 整数、`mask` 仅 0/1）、`points` 按字符截断（空格计入）、`userId` 掩码、隐藏 `rawPayload`、保留非 0/1 历史 `mask` 原值 |
| `solution/server/index.js` | `GET/PATCH /api/trajectory/rule` 路由先于 `/:id` 注册；400/404 结构化错误；非法 JSON 返回 400 |
| `solution/client/api.js` | 新增 `fetchRule`、`updateRule`，统一处理非 2xx 抛错 |
| `solution/client/App.jsx` | 加载规则与轨迹，支持切换轨迹、修改 `truncate`/`mask` 并实时刷新 |
| `solution/client/TrajectoryList.jsx` | 渲染接口返回的截断/掩码结果与空态 |

## 2. 规则语义

- 默认规则：`{ "truncate": 30, "mask": 0 }`（运行时由 `PATCH /api/trajectory/rule` 修改，无需重启）。
- 截断：`points.slice(0, truncate)`，空格按普通字符计数；`truncate=0` 返回空串。
- 掩码：仅当 `rule.mask === 1` 且记录自身 `record.mask === 1` 时，对 `userId` 保留首 2 尾 2、中间等长替换为 `*`（长度 ≤ 4 时全为 `*`）。
- 历史值：`record.mask` 非 0/1（例如 `"legacy"`）时原值保留、不掩码、不报错。
- 隐藏字段：`rawPayload` 永远不进入 HTTP 响应。
- 记录不可变：规则变更只影响响应计算，不回写、不新增、不补造记录。

## 3. 与初始 workspace 的差异

初始 workspace 直接返回整条记录（包含 `rawPayload`，未截断、未掩码），`PATCH` 不校验参数且忽略 `mask`。
参考解补齐了上述行为，并通过 `../verifier/verify.sh` 全部检查。
