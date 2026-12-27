# 参考解（overlay 形式）

参考解只包含相对初始 workspace 需要替换/新增的文件；完整迁移链在 `../migrations/`（V1/V2/V3）。

| 路径 | 内容 |
|------|------|
| `../migrations/V2__migrate.sql` | 建 `order_items`、回填遗留订单、`NEW→PENDING`、删旧列、约束与索引 |
| `../migrations/V3__seed.sql` | 4 个新增 active 商品（stock 20..60）+ 3 张多明细订单 |
| `backend/src/main/java/com/bench/shop/domain/Order.java` | 订单头 + `List<OrderItem> items` |
| `backend/src/main/java/com/bench/shop/domain/OrderItem.java` | 订单明细模型 |
| `backend/src/main/java/com/bench/shop/dto/CreateOrderRequest.java`、`CreateOrderItemRequest.java` | 多明细下单请求 + Bean Validation |
| `backend/src/main/java/com/bench/shop/mapper/ProductMapper.java`、`OrderMapper.java` + `resources/mapper/*.xml` | 新表显式列名/resultMap 映射、条件扣库存、嵌套 collection |
| `backend/src/main/java/com/bench/shop/service/ProductService.java` | 多明细下单事务、服务端计价、库存条件扣减 |
| `backend/src/main/java/com/bench/shop/api/ProductController.java`、`ApiExceptionHandler.java`、`InsufficientStockException.java` | 接口与 400/404/409 错误体 |
| `frontend/src/components/ProductList.vue` | 多商品购物车、校验、错误/加载/空态、订单明细展示（data-testid 契约） |

另一套正确实现（JdbcTemplate + 不同种子/约束命名 + 重写前端）在 `../variants/alt/`；验证器对两者都通过。
