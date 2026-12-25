package com.bfive.order.service;

import com.bfive.order.entity.Order;
import com.bfive.order.entity.Product;
import com.bfive.order.mapper.OrderMapper;
import com.bfive.order.mapper.ProductMapper;
import org.springframework.stereotype.Service;

import java.util.UUID;

/**
 * 下单服务（初始 workspace 版本）。
 */
@Service
public class OrderService {

    private final ProductMapper productMapper;
    private final OrderMapper orderMapper;

    public OrderService(ProductMapper productMapper, OrderMapper orderMapper) {
        this.productMapper = productMapper;
        this.orderMapper = orderMapper;
    }

    public Order createOrder(Long productId, int quantity, String remark, String idempotencyKey) {
        Product product = productMapper.selectById(productId);
        if (product == null) {
            return null;
        }
        int current = product.getStock();
        if (current < quantity) {
            return null;
        }
        productMapper.setStock(productId, current - quantity);

        Order order = new Order();
        order.setOrderNo("ORD-" + UUID.randomUUID().toString().replace("-", "").substring(0, 12).toUpperCase());
        order.setProductId(productId);
        order.setQuantity(quantity);
        order.setUnitPriceCents(product.getPriceCents());
        order.setAmountCents(product.getPriceCents() * quantity);
        order.setRemark(remark);
        order.setIdempotencyKey(idempotencyKey);
        order.setStatus("CREATED");
        orderMapper.insert(order);
        return order;
    }
}
