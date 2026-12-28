# 任务说明：微信小程序·部署排障（订单 #20472）

一道用于评测「模型能否独立定位并修复小程序部署/接口联调故障」的题目包。
交付根目录：`wx_deploy_troubleshoot/`。

- **初始 workspace**：`workspace/` —— 一个能编译、但**跑不对**的小程序工程。
- **参考解**：`reference_solution/` —— 修好后的三个文件。
- **判分器**：`verifier/`（`run.sh` + 三个 suite + 五个 lib + 夹具）。
- **验收测试**：`test/acceptance.test.mjs`（Node 内置 `node --test`，零 npm 依赖）。
- **来源与授权**：`SOURCES.md`、`LICENSE.md`。

## 1. 故障现象

初始 `workspace/` 打开后，「订单工作台」页永远转圈且取不到数据。用无头 mock 探测
（`bash test/startup_repro_test.sh`）可稳定复现三次完全一致的输出：

```text
url=https://api.example.test/api/api/orders statusCode=null loadErrorCode=-1 pageErrorCode=0 loading=true orders=0
```

三处故障（都在 `workspace/` 里，各自独立修）：

| # | 位置 | 故障 | 现象 |
|---|---|---|---|
| 1 | `workspace/utils/request.js` 的 `buildUrl` | `BASE_URL` 已以 `/api/` 结尾，`buildUrl` 又拼了一段 `api/` | 请求地址变成 `https://api.example.test/api/api/orders`，路由不匹配 |
| 2 | `workspace/pages/order/order.js` 的 `loadOrders` | 按 `res.list` 读取，而 mock 返回的是 `res.data.list` | 即使请求成功也取不到列表，`orders` 恒为空 |
| 3 | `workspace/pages/order/order.js` 的 `loadOrders` | `then` 没有 `catch` | 请求失败时 `loading` 永远为 `true`，`errorCode` 不更新 |

判分器在**三个独立维度**上检查：功能卡（functional）、部署卡（deploy）、回归卡（regression）。
只修一处 ⇒ 对应卡判 FAIL。

## 2. 启动与运行

不依赖真实微信开发者工具、AppID、网络或端口。全部用 Node 内置 mock 复现：

```bash
cd wx_deploy_troubleshoot
node --version                                   # 要求 >= 18

# 判分器（默认把 reference_solution/ 覆盖到 workspace/ 的临时副本上验证参考解）
bash verifier/run.sh --no-devtool
# 修复自己的版本：把解放进 workspace/ 后验证
bash verifier/run.sh --no-devtool --target workspace

# 初始故障复现（在干净临时副本上三连运行，输出应三份完全一致）
bash test/startup_repro_test.sh

# 不完整实现必须被拒
bash test/negative_incomplete_test.sh

# 另一份正确实现必须被接受
bash test/positive_alt_solution_test.sh

# 五条验收标准的自动化测试
node --test test/acceptance.test.mjs
```

`verifier/run.sh` 会在**临时副本**上操作，**不修改**仓库里的 `workspace/`。

## 3. 验收口径

| # | 验收标准 | 判据 |
|---|---|---|
| 1 | 完整的「微信小程序·部署排障」题：任务说明、初始 workspace、参考解、verifier 齐全 | 题包内 26 个必需文件存在且非空（含本文件 `TASK.md`）；`TASK.md` 含「故障现象 / 启动 / 验收」三节；静态扫描无构建机绝对路径、无真实 AppID、无凭证字面量 |
| 2 | 环境能独立启动并稳定复现 | 干净临时副本上三连运行 `probe_workspace`，三份输出逐字一致（`REPRO=STABLE (3/3 identical)`） |
| 3 | verifier 由工程师独立设计复核，覆盖功能与回归，含正确性检查 | functional 9/9、deploy 9/9、regression 3/3 三张卡全绿 |
| 4 | 不完整实现与规避测试不通过；不同正确实现均通过 | `negative_incomplete_test.sh` 的 4 个反例全部 REJECTED；`positive_alt_solution_test.sh` 的另一份正确实现 ACCEPTED |
| 5 | 附来源与授权说明 | `SOURCES.md` 覆盖全部交付文件并标注许可证与训练/改写授权；`LICENSE.md` 声明数据全为虚构 |

## 4. 约束

- 只允许改 `workspace/` 下的三个故障文件（`utils/request.js`、`pages/order/order.js`、
  以及 `app.json` 若确有必要）；**不得**修改 `verifier/`、`test/`、`reference_solution/`。
- 不得硬编码目标结果（不得直接写死订单列表或跳过请求）。
- 不得引入 npm 依赖、外部服务、端口监听或真实 AppID。
- 阈值与配置只允许出现在 `workspace/` / `reference_solution/` / `alt_solution` 三个源码载体内。

## 5. 交付

修复后的 `workspace/`（或等价实现）。判分器与验收测试随包提供，
评审可按第 2 节的命令逐条复核。
