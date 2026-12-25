# 参考解

本目录是 `../requirements/task-brief.md` 的完整实现，可直接构建、启动并运行全部 verifier。

## 结构

```text
reference-solution/
├── backend-src/          # Spring Boot 3.2.5 + Spring Data JPA + H2，含 mvnw
│   ├── pom.xml
│   ├── mvnw / mvnw.cmd / .mvn/wrapper/maven-wrapper.properties
│   └── src/main/java/com/example/transfer/
│       ├── domain/       # 实体与状态枚举
│       ├── repo/         # JPA Repository（含 PESSIMISTIC_WRITE 悲观锁查询）
│       ├── dto/Dtos.java # 请求/响应 record
│       ├── error/        # ApiException / ErrorResponse / GlobalExceptionHandler
│       ├── service/TransferOrderService.java   # 查询 + 命令 + 并发与事务
│       ├── web/          # TransferOrderController / MetaController
│       ├── config/       # AppProperties（低库存阈值）/ WebConfig（CORS）
│       └── seed/SeedDataRunner.java            # 固定种子数据
└── frontend-src/         # Vue 3.4 + Vite 5
    ├── package.json / vite.config.js / index.html
    └── src/
        ├── App.vue       # 完整工作台：汇总/筛选/分页/表单/详情/操作/库存
        ├── api/client.js # fetch 封装与统一错误对象
        ├── main.js / style.css
```

## 关键实现

- **状态机**：`create -> DRAFT`；`submit` 仅 `DRAFT`；`approve/reject` 仅 `PENDING`；
  `cancel` 仅 `DRAFT|PENDING`；其余均抛 `409 INVALID_STATUS_TRANSITION`。
- **库存预占与原子性**：`submit` 先用 `PESSIMISTIC_WRITE` 按
  `(warehouseId, productId)` 排序锁定所有涉及的库存行，全部校验通过后才统一
  `reserved += qty`；任一明细不足即抛 `409 INSUFFICIENT_STOCK`，事务回滚，不留部分预占。
- **通过/驳回/取消**：`approve` 锁调出/调入两边的库存行，按
  `reserved -= qty, quantity -= qty` / `quantity += qty` 原子调拨；`reject`/`cancel`
  只释放调出仓 `reserved`。
- **并发审批**：`TransferOrderRepository.findByIdForUpdate` 对单据行加悲观写锁，
  8 个并发审批只有第一个看到 `PENDING`，其余在拿到锁后看到终态返回 `409`。
- **四眼原则**：`approvedBy.equals(createdBy)` → `403 SAME_APPROVER_NOT_ALLOWED`。
- **乐观锁**：`TransferOrder` 持 `@Version`，`update` 比对请求 `version`，过期即
  `409 VERSION_CONFLICT`；成功后版本递增并在响应中返回。
- **前端**：`App.vue` 中所有列表/详情/汇总/库存均来自后端响应；新建/编辑/操作成功后
  刷新列表、汇总、库存；错误在 `error-banner` / `form-error` 展示后端 `code` 与 `details`。
- **配置载体**：端口 `SERVER_PORT`（默认 18181）、低库存阈值
  `LOW_STOCK_THRESHOLD` / `app.low-stock-threshold`（默认 10）、前端 API 地址
  `VITE_API_BASE_URL`（默认 `http://127.0.0.1:18181`）。均无硬编码业务分支。

## 运行

```bash
# 后端
cd reference-solution/backend-src
./mvnw -q -DskipTests package
SERVER_PORT=18181 java -jar target/warehouse-transfer-backend-1.0.0.jar

# 前端
cd reference-solution/frontend-src
npm install
VITE_API_BASE_URL=http://127.0.0.1:18181 npm run dev   # 或 npm run build
```

## 验证

```bash
# 在 b5-vue-spring-boot/ 下
bash verifier/verify.sh
```

完整实测输出见仓库 `docs/orders/18711.md`。
