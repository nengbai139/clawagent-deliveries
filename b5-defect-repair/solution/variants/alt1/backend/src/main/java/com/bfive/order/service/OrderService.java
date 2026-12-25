package com.bfive.order.service;

import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.bfive.order.entity.Order;
import com.bfive.order.entity.Product;
import com.bfive.order.mapper.OrderMapper;
import com.bfive.order.mapper.ProductMapper;
import com.bfive.order.support.ApiException;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.Objects;
import java.util.UUID;

/**
 * 备选实现 A：悲观行锁（SELECT ... FOR UPDATE）+ 幂等键唯一约束兜底。
 */
@Service
public class OrderService {

    private static final int MAX_QUANTITY = 999;
    private static final int MAX_REMARK_LENGTH = 200;
    private static final int MAX_IDEMPOTENCY_KEY_LENGTH = 64;

    private final ProductMapper productMapper;
    private final OrderMapper orderMapper;

    public OrderService(ProductMapper productMapper, OrderMapper orderMapper) {
        this.productMapper = productMapper;
        this.orderMapper = orderMapper;
    }

    @Transactional(rollbackFor = Exception.class)
    public OrderOutcome createOrder(Long productId, Integer quantity, String remark, String idempotencyKey) {
        if (productId == null) {
            throw new ApiException(400, "invalid_request", "productId 不能为空", null);
        }
        if (quantity == null || quantity < 1 || quantity > MAX_QUANTITY) {
            throw new ApiException(400, "invalid_quantity", "quantity 必须为 1-" + MAX_QUANTITY + " 的整数", null);
        }
        if (remark != null && remark.length() > MAX_REMARK_LENGTH) {
            throw new ApiException(400, "invalid_remark", "remark 最长 " + MAX_REMARK_LENGTH + " 字符", null);
        }
        String key = normalizeKey(idempotencyKey);
        if (key != null) {
            Order existing = findByIdempotencyKey(key);
            if (existing != null) {
                return replay(existing, productId, quantity, remark);
            }
        }

        Product product = productMapper.selectByIdForUpdate(productId);
        if (product == null) {
            throw new ApiException(404, "product_not_found", "商品不存在: id=" + productId, null);
        }
        // 拿到行锁后再查一次幂等键：同一商品的并发同键请求，后者在此看到前者已提交的订单
        if (key != null) {
            Order existing = findByIdempotencyKey(key);
            if (existing != null) {
                return replay(existing, productId, quantity, remark);
            }
        }
        int currentStock = product.getStock();
        if (currentStock < quantity) {
            throw new ApiException(409, "insufficient_stock", "库存不足，当前库存 " + currentStock, currentStock);
        }
        productMapper.setStock(productId, currentStock - quantity);

        Order order = newOrder(product, quantity, remark, key);
        orderMapper.insert(order);
        return new OrderOutcome(order, currentStock - quantity, false);
    }

    /**
     * 不同商品共用同一幂等键并发时，由唯一索引抛出 DuplicateKeyException；
     * 调用方开启新事务调用本方法返回已存在的订单或冲突。
     */
    @Transactional(rollbackFor = Exception.class)
    public OrderOutcome replayAfterDuplicateKey(String rawKey, Long productId, Integer quantity, String remark) {
        String key = normalizeKey(rawKey);
        Order existing = key == null ? null : findByIdempotencyKey(key);
        if (existing == null) {
            throw new ApiException(409, "idempotency_conflict", "并发请求发生幂等键冲突，请重试", null);
        }
        return replay(existing, productId, quantity, remark);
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

    private Order findByIdempotencyKey(String key) {
        return orderMapper.selectOne(new QueryWrapper<Order>().eq("idempotency_key", key));
    }

    private OrderOutcome replay(Order existing, Long productId, Integer quantity, String remark) {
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

    private Order newOrder(Product product, int quantity, String remark, String key) {
        Order order = new Order();
        order.setOrderNo("ORD-" + UUID.randomUUID().toString().replace("-", "").substring(0, 12).toUpperCase());
        order.setProductId(product.getId());
        order.setQuantity(quantity);
        order.setUnitPriceCents(product.getPriceCents());
        order.setAmountCents(product.getPriceCents() * quantity);
        order.setRemark(remark);
        order.setIdempotencyKey(key);
        order.setStatus("CREATED");
        return order;
    }

    public record OrderOutcome(Order order, int stockAfter, boolean idempotentReplay) {
    }
}
