# 初始 workspace

这是「仓间调拨单工作台」的起点工程。它可以直接编译、启动，并带有完整的固定种子数据，
用于完成 `../requirements/task-brief.md` 中描述的待实现功能。

## 已有能力（必须保留，不可回归）

### 后端（Spring Boot 3.2.5 + JPA + H2 内存库）

- `src/main/java/com/example/transfer/domain/`：`Warehouse`、`Product`、`Inventory`、
  `TransferOrder`、`TransferOrderItem`、`OrderStatus`
- `src/main/java/com/example/transfer/repo/`：Spring Data JPA Repository
- `src/main/java/com/example/transfer/seed/SeedDataRunner.java`：固定种子数据
  （3 仓 × 5 商品 = 15 条库存、5 张不同状态的调拨单，合计在库 955）
- `src/main/java/com/example/transfer/service/TransferOrderService.java`：
  - 查询能力已实现：列表筛选分页、详情、汇总、库存、字典
  - 命令能力为桩：`create / update / submit / approve / reject / cancel`
    目前返回 `501 NOT_IMPLEMENTED`
- `src/main/java/com/example/transfer/web/`：`/api/orders` 与 `/api/*` 控制器
- `src/main/java/com/example/transfer/error/`：统一错误响应与异常处理

### 前端（Vue 3 + Vite 5）

- `src/App.vue`：只读骨架，已有汇总卡片、状态/仓库/关键字筛选、列表、分页（每页 5 条）
  和库存面板
- `src/api/client.js`：完整的前后端接口调用层
- `src/style.css`：基础样式

## 待实现

按 `requirements/task-brief.md` 实现：

1. 后端 6 个命令接口（含状态机、库存预占/调拨/释放、乐观锁、四眼原则、事务原子性、
   并发安全与统一错误码）。
2. 前端新建/编辑表单、详情面板、提交/审批/驳回/取消操作、错误条与全量刷新联动
   （保留既有列表筛选分页与库存面板）。

## 运行

```bash
# 后端（默认端口 18181；H2 内存库每次启动重置为种子数据）
cd workspace/backend
./mvnw -q -DskipTests package
SERVER_PORT=18181 java -jar target/warehouse-transfer-backend-1.0.0.jar

# 前端（开发端口 15173，默认调用 http://127.0.0.1:18181）
cd workspace/frontend
npm install
VITE_API_BASE_URL=http://127.0.0.1:18181 npm run dev
# 或构建静态产物
npm run build
```

## 自检

用 `verifier/verify.sh` 对本目录运行，当前应失败（因为命令接口与交互尚未实现）：

```bash
BACKEND_DIR="$PWD/workspace/backend" FRONTEND_DIR="$PWD/workspace/frontend" \
  bash verifier/verify.sh
```

实现完成后，参考解全部通过的结果见 `../reference-solution/README.solution.md`。
