package com.bfive.order.service;

import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.bfive.order.entity.Order;
import com.bfive.order.entity.Product;
import com.bfive.order.mapper.OrderMapper;
import com.bfive.order.mapper.ProductMapper;
import com.bfive.order.support.ApiException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;

import java.util.Objects;
import java.util.UUID;

/**
 * 参考解：参数校验 + 幂等键 + 条件扣减（UPDATE ... WHERE stock >= ?）+ 事务。
 */
@Service
public class OrderService {

    public static final int MAX_QUANTITY = 999;
    public static final int MAX_REMARK_LENGTH = 200;
    public static final int MAX_IDEMPOTENCY_KEY_LENGTH = 64;
    private static final int LOCK_STRIPES = 256;
    private static final Object[] KEY_LOCKS = createLocks();

    private final ProductMapper productMapper;
    private final OrderMapper orderMapper;
    private final TransactionTemplate transactionTemplate;

    public OrderService(ProductMapper productMapper, OrderMapper orderMapper,
                        PlatformTransactionManager transactionManager) {
        this.productMapper = productMapper;
        this.orderMapper = orderMapper;
        this.transactionTemplate = new TransactionTemplate(transactionManager);
    }

    private static Object[] createLocks() {
        Object[] locks = new Object[LOCK_STRIPES];
        for (int i = 0; i < LOCK_STRIPES; i++) {
            locks[i] = new Object();
        }
        return locks;
    }

    public OrderOutcome createOrder(Long productId, Integer quantity, String remark, String idempotencyKey) {
        validate(productId, quantity, remark);
        String key = normalizeKey(idempotencyKey);
        if (key == null) {
            return transactionTemplate.execute(status -> doCreate(productId, quantity, remark, null));
        }
        synchronized (KEY_LOCKS[Math.floorMod(key.hashCode(), LOCK_STRIPES)]) {
            return transactionTemplate.execute(status -> doCreate(productId, quantity, remark, key));
        }
    }

    private void validate(Long productId, Integer quantity, String remark) {
        if (productId == null) {
            throw new ApiException(400, "invalid_request", "productId 不能为空", null);
        }
        if (quantity == null || quantity < 1 || quantity > MAX_QUANTITY) {
            throw new ApiException(400, "invalid_quantity", "quantity 必须为 1-" + MAX_QUANTITY + " 的整数", null);
        }
        if (remark != null && remark.length() > MAX_REMARK_LENGTH) {
            throw new ApiException(400, "invalid_remark", "remark 最长 " + MAX_REMARK_LENGTH + " 字符", null);
        }
    }

    private String normalizeKey(String rawKey) {
        if (rawKey == null) {
            return null;
        }
        String trimmed = rawKey.trim();
        if (trimmed.isEmpty()) {
            return null;
        }
        if (trimmed.length() > MAX_IDEMPOTENCY_KEY_LENGTH) {
            throw new ApiException(400, "invalid_request", "Idempotency-Key 最长 " + MAX_IDEMPOTENCY_KEY_LENGTH + " 字符", null);
        }
        return trimmed;
    }

    private OrderOutcome doCreate(Long productId, int quantity, String remark, String key) {
        if (key != null) {
            Order existing = orderMapper.selectOne(new QueryWrapper<Order>().eq("idempotency_key", key));
            if (existing != null) {
                return replay(existing, productId, quantity, remark);
            }
        }
        Product product = productMapper.selectById(productId);
        if (product == null) {
            throw new ApiException(404, "product_not_found", "商品不存在: id=" + productId, null);
        }
        int updated = productMapper.deductStock(productId, quantity);
        if (updated == 0) {
            Product current = productMapper.selectById(productId);
            int stockAfter = current == null ? 0 : current.getStock();
            throw new ApiException(409, "insufficient_stock", "库存不足，当前库存 " + stockAfter, stockAfter);
        }
        Order order = new Order();
        order.setOrderNo("ORD-" + UUID.randomUUID().toString().replace("-", "").substring(0, 12).toUpperCase());
        order.setProductId(productId);
        order.setQuantity(quantity);
        order.setUnitPriceCents(product.getPriceCents());
        order.setAmountCents(product.getPriceCents() * quantity);
        order.setRemark(remark);
        order.setIdempotencyKey(key);
        order.setStatus("CREATED");
        orderMapper.insert(order);
        Product after = productMapper.selectById(productId);
        int stockAfter = after == null ? product.getStock() - quantity : after.getStock();
        return new OrderOutcome(order, stockAfter, false);
    }

    private OrderOutcome replay(Order existing, Long productId, int quantity, String remark) {
        boolean sameRequest = Objects.equals(existing.getProductId(), productId)
                && existing.getQuantity() != null
                && existing.getQuantity() == quantity
                && Objects.equals(existing.getRemark(), remark);
        if (!sameRequest) {
            throw new ApiException(409, "idempotency_conflict", "同一 Idempotency-Key 对应的请求参数不一致", null);
        }
        Product current = productMapper.selectById(existing.getProductId());
        int stockAfter = current == null ? 0 : current.getStock();
        return new OrderOutcome(existing, stockAfter, true);
    }

    public record OrderOutcome(Order order, int stockAfter, boolean idempotentReplay) {
    }
}
