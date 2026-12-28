# B4 安全加固与合规改造 · 电商交易（困难）

## 场景

这是一个虚构的电商交易后端最小服务（订单查询、支付回调、PII 脱敏、库存扣减）。
所有数据均为虚构种子数据，位于 `workspace/db/seed.sql`，不依赖真实账号、真实支付通道或外部服务。

初始代码故意保留四处安全缺陷。你的任务是在 `workspace/` 内修复它们，并补齐安全加固迁移：

1. **越权订单查询**：`GET /api/orders/{order_id}`（当前用户由请求头 `X-User-Id` 标识）
   必须只允许订单所有者 `buyer_id` 访问：缺失 `X-User-Id` 返回 401，非本人返回 403，
   订单不存在返回 404，本人返回 200。
2. **支付回调无验签**：`POST /api/payments/callback` 请求体字段
   `orderId`、`status`、`amountCents`、`signature`。签名算法：
   `HMAC-SHA256(secret, orderId + "|" + status + "|" + amountCents)`，输出小写十六进制。
   `secret` 来自环境变量 `PAY_CALLBACK_SECRET`。缺失/错误/金额被篡改/金额 <= 0 一律返回 400
   且**不得更新订单状态**；验签通过返回 200 并更新订单状态、`payment_signature`、
   `payment_signature_verified = TRUE`。
3. **PII 明文落库与明文日志**：`PiiMaskUtil.maskPhone` 与 `maskForLog` 必须返回
   `ENC[AES-GCM]` 前缀的密文：`ENC[AES-GCM]` + Base64(12 字节随机 nonce || 密文 || 16 字节 GCM tag)。
   AES-256-GCM 密钥来自环境变量 `PII_ENC_KEY`（Base64 编码的 32 字节）。同一手机号每次加密
   应使用新 nonce（密文不同），`decrypt(maskPhone(x)) == x`。`saveBuyerPhone` 落库与日志都不得出现明文。
4. **库存并发超卖**：`InventoryTx.deduct(orderId, quantity)` 在 20 线程 × 50 次、初始库存 500
   的并发扣减下必须恰好成功 500 次、最终库存 0、版本号 500、异常 0；数量 <= 0 抛出
   `IllegalArgumentException`；库存不足返回 `false` 且不扣减。参考实现使用
   `SELECT ... FOR UPDATE` + `version` 乐观锁双保险。
5. **安全加固迁移**：新增 `db/migrations/V2__fix.sql`（及可回滚的 `V2__fix.down.sql`）：
   新增 `orders.payment_signature_verified BOOLEAN NOT NULL DEFAULT FALSE`；
   新增索引 `idx_orders_buyer_id`、`idx_inventory_order_stock`；
   新增约束 `chk_orders_amount_nonnegative`、`chk_inventory_stock_nonnegative`；
   删除遗留明文列 `orders.pii_phone`。迁移需在空库上 up/down/up 闭环。

## 环境与依赖

- JDK 17+（本项目以 Java 17 为编译目标）
- Maven 3.9+（或使用 `workspace/mvnw`）
- PostgreSQL 15+（`docker compose up -d db` 启动，端口 `5432`，库 `ecomsec`，
  用户/口令 `postgres/postgres`）
- Python 3.11+（仅变异测试与交付自查脚本使用）

## 启动与验证

```bash
# 1) 启动数据库（仓库根目录 docker-compose.yml，端口 5432，库 ecomsec）
docker compose up -d db

# 2) 迁移（在 workspace/ 下；连接参数走 libpq 环境变量）
export PGHOST=localhost PGPORT=5432 PGUSER=postgres PGPASSWORD=postgres PGDATABASE=ecomsec
./scripts/migrate.sh up
psql -h localhost -U postgres -d ecomsec -f db/seed.sql

# 3) 运行测试
export DB_URL=jdbc:postgresql://localhost:5432/ecomsec DB_USER=postgres DB_PASSWORD=postgres
mvn test
```

环境变量（均通过 `application.yml` 的 `${ENV:...}` 占位符注入，无硬编码）：

| 变量 | 默认 | 说明 |
|---|---|---|
| `DB_URL` | `jdbc:postgresql://localhost:5432/ecomsec` | 数据库连接串 |
| `DB_USER` | `postgres` | 数据库用户 |
| `DB_PASSWORD` | `postgres` | 数据库口令（评审本地虚构值） |
| `PAY_CALLBACK_SECRET` | 空 | 支付回调 HMAC 密钥（生产必配） |
| `PII_ENC_KEY` | 空 | Base64 编码的 32 字节 AES-GCM 密钥（生产必配） |
| `SERVER_PORT` | `8080` | HTTP 端口 |

## 判据

- `mvn test` 全绿（16 个测试）；
- 空提交（未修改的 `workspace/`）运行同一套测试必须失败；
- 交付目录下 `verifier/run.sh` 输出参考解通过、空提交失败、迁移闭环、
  并发误差 0、变异杀死率 >= 90%。
