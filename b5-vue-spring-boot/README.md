# B5 功能开发题：Vue 3 + Spring Boot 3「仓间调拨单工作台」

本目录是一道完整的全栈功能开发题交付包，含 **任务说明、初始 workspace、参考解、
verifier、来源与授权说明** 五部分。

## 目录

```text
b5-vue-spring-boot/
├── README.md                     # 本文件
├── requirements/task-brief.md    # 任务说明：背景、契约、规则、验收标准
├── workspace/                    # 初始工程（查询能力已实现，命令能力与交互待实现）
│   ├── README.workspace.md
│   ├── backend/                  # Spring Boot 3.2.5 + JPA + H2（含 mvnw）
│   └── frontend/                 # Vue 3 + Vite 5 只读骨架
├── reference-solution/           # 参考解（可直接启动）
│   ├── README.solution.md
│   ├── backend-src/              # 完整后端（含 mvnw）
│   └── frontend-src/             # 完整前端
├── verifier/
│   ├── verify.sh                 # 一键验证（每个套件独立启动全新后端）
│   ├── assertions.http           # HTTP 契约断言（77 用例 / 344 条检查）
│   ├── run_assertions.mjs        # 无依赖 .http 断言执行器
│   ├── functional.spec.js        # 前端功能与接口联动（13 用例）
│   ├── regression.spec.js        # 回归、并发、正确性与性能（9 用例）
│   ├── alt-implementation/       # 另一套独立正确实现（Spring Web+内存 / div 布局）
│   └── mutants/                  # 负向变异体与工作区不完整实现对照脚本
├── scripts/prepare-offline.sh    # 可选：在线时缓存依赖，供离线复跑
└── LICENSES.md                   # 来源、许可证、训练与改写的授权说明
```

## 快速开始

环境：JDK 17+、Node.js 18+、npm。Maven 无需预装（后端自带 `./mvnw`，首次会下载
Maven 3.9.9；也可用系统 `mvn`）。

```bash
cd b5-vue-spring-boot

# 1) 一键跑完整 verifier（参考解：HTTP 77 用例 + 前端功能 13 用例 + 回归/性能 9 用例）
bash verifier/verify.sh

# 2) 只跑 HTTP 断言
bash verifier/verify.sh --http-only

# 3) 不完整 workspace 必须失败（负向对照）
BACKEND_DIR="$PWD/workspace/backend" FRONTEND_DIR="$PWD/workspace/frontend" \
  bash verifier/verify.sh
# 期望：exit 1；Verifier checks FAILED

# 4) 另一套正确实现必须全通过
BACKEND_DIR="$PWD/verifier/alt-implementation/backend" \
  FRONTEND_DIR="$PWD/verifier/alt-implementation/frontend" \
  bash verifier/verify.sh
# 期望：exit 0；All verifier checks passed

# 5) 变异体负向对照（全部应被 verifier 捕获）
bash verifier/mutants/run_mutants.sh
# 期望：exit 0；All mutants caught
```

端口与环境变量：

| 变量 | 默认 | 说明 |
|---|---|---|
| `SERVER_PORT` | `18181` | 后端端口（前端 `VITE_API_BASE_URL` 默认同值） |
| `PORT` | `18181` | `verifier/verify.sh` 使用的端口（与上面保持一致） |
| `LOW_STOCK_THRESHOLD` | `10` | 低库存阈值（`app.low-stock-threshold`） |
| `BACKEND_DIR` / `FRONTEND_DIR` | `reference-solution/*` | 被验证的实现目录 |
| `OFFLINE=1` | 未设置 | 使用 `offline-repo/` 缓存离线复跑 |

单独启动后端或前端见 `reference-solution/README.solution.md` 与
`workspace/README.workspace.md`。

## 实测结果（本次交付运行）

运行环境：Linux 6.8.0-124-generic x86_64，JDK 21.0.7（编译目标 17），Maven 3.9.9，
Node.js v26.13.1，npm 11.20.0，Vitest 2.1.9，Spring Boot 3.2.5。

- 参考解 `bash verifier/verify.sh`：`All verifier checks passed`
  - HTTP：`77 cases, 344 checks, 344 passed, 0 failed`
  - Functional：`13 passed (13)`
  - Regression：`9 passed (9)`
  - 性能：列表 `median=7.55ms, p95=11.07ms, errorRate=0`；
    写链路 `median=32.41ms, errorRate=0`；UI 筛选 `median=24.47ms`
- 不完整 workspace：`Verifier checks FAILED`（HTTP 51 个用例失败；前端 9/13 失败；回归 7/9 失败）
- 另一套独立正确实现：`All verifier checks passed`（HTTP 77/77、功能 13/13、回归 9/9）
- 变异体：4/4 被捕获（详见 `docs/orders/18711.md` 与 `verifier/mutants/`）

## 许可

全部原创内容（代码、种子数据、测试、文档）以 MIT 许可提供，允许用于 AI 模型训练与评测
及改写加工；第三方依赖均为开源许可。详见 `LICENSES.md`。
