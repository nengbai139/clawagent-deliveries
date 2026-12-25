# 后端参考解（`solution/backend.patch`）

修复目标：D1 超卖、D2 非原子、D3 响应契约、D4 库存不足状态码、D5 非法数量、D6 幂等。

## 应用方式

```bash
# 在 workspace 根目录执行（patch 路径前缀为 a/backend b/backend）
cd workspace
patch -p1 < ../solution/backend.patch
# 或直接覆盖变体文件（含 reference / alt1 / alt2 / mutant-*）
cd .. && bash solution/apply.sh reference workspace
```

改动文件：

| 文件 | 改动 |
|---|---|
| `backend/.../mapper/ProductMapper.java` | 用条件扣减 `deductStock` 替换读-改-写 `setStock` |
| `backend/.../service/OrderService.java` | 参数校验、幂等键重放/冲突、256 条带锁、`TransactionTemplate` 包裹"扣库存 + 插订单" |
| `backend/.../controller/OrderController.java` | 成功返回 201（重放 200）+ 完整字段；异常统一交给 `GlobalExceptionHandler` |
| `backend/.../support/ApiException.java`（新增） | 携带 HTTP 状态、`code`、`message`、可选 `stockAfter` |
| `backend/.../support/GlobalExceptionHandler.java`（新增） | `ApiException` → 对应状态码 JSON；非法 JSON → `400 invalid_request` |

## 关键实现

### 1) 条件扣减，杜绝超卖（D1）

```java
@Update("UPDATE products SET stock = stock - #{quantity}, updated_at = CURRENT_TIMESTAMP "
        + "WHERE id = #{id} AND stock >= #{quantity}")
int deductStock(@Param("id") Long id, @Param("quantity") int quantity);
```

```java
int updated = productMapper.deductStock(productId, quantity);
if (updated == 0) {
    Product current = productMapper.selectById(productId);
    int stockAfter = current == null ? 0 : current.getStock();
    throw new ApiException(409, "insufficient_stock", "库存不足，当前库存 " + stockAfter, stockAfter);
}
```

数据库行级原子更新保证并发下成功笔数恰好等于初始库存；`updated == 0` 时区分 404 与 409。

### 2) 事务 + 校验，保证原子性（D2 / D5）

```java
public OrderOutcome createOrder(Long productId, Integer quantity, String remark, String idempotencyKey) {
    validate(productId, quantity, remark); // invalid_request / invalid_quantity(1..999) / invalid_remark(<=200)
    String key = normalizeKey(idempotencyKey);
    if (key == null) {
        return transactionTemplate.execute(status -> doCreate(productId, quantity, remark, null));
    }
    synchronized (KEY_LOCKS[Math.floorMod(key.hashCode(), LOCK_STRIPES)]) {
        return transactionTemplate.execute(status -> doCreate(productId, quantity, remark, key));
    }
}
```

- 事务边界用 `TransactionTemplate` 而非方法上的 `@Transactional`：保证 `synchronized` 覆盖到事务 **commit 之后** 才释放，避免同键并发在提交前读不到彼此订单。
- 校验在写库前完成：`remark` 201 字符直接 `400 invalid_remark`，不会触发数据库 varchar 异常，也不会扣库存。

### 3) 幂等键（D6）

```java
private OrderOutcome doCreate(Long productId, int quantity, String remark, String key) {
    if (key != null) {
        Order existing = orderMapper.selectOne(new QueryWrapper<Order>().eq("idempotency_key", key));
        if (existing != null) return replay(existing, productId, quantity, remark); // 相同参数 -> replay=true；不同参数 -> 409 idempotency_conflict
    }
    // ... deductStock + insert order（同一事务）...
}
```

重放返回原订单的 `orderId`/`orderNo`/`amountCents`，`idempotentReplay=true`，`stockAfter` 为当前库存，不重复扣减。

### 4) 响应契约（D3 / D4）

`OrderController.create` 返回 201（首次）/ 200（重放），响应体：
`orderId, orderNo, productId, quantity, unitPriceCents, amountCents, stockAfter, status, idempotentReplay`。

## 备选实现（verifier 同样通过，见 `solution/alt/*.patch` 与 `solution/apply.sh`）

- **alt1**：`SELECT * FROM products WHERE id = ? FOR UPDATE` 悲观行锁 + `@Transactional`；同键并发靠"行锁后二次查幂等键 + 唯一索引 `DuplicateKeyException` 兜底"。
- **alt2**：事务内**先插订单**占住 `idempotency_key` 唯一索引（并发同键只有一个能插入），再做条件扣减；库存不足抛异常整体回滚；不依赖应用层锁。
