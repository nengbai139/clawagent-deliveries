package com.bench.shop.service;

import com.bench.shop.domain.Order;
import com.bench.shop.domain.Product;
import com.bench.shop.dto.CreateOrderRequest;
import com.bench.shop.mapper.OrderMapper;
import com.bench.shop.mapper.ProductMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.UUID;

/** 遗留实现：一次只能下一个单商品订单。 */
@Service
public class ProductService {
    private final ProductMapper productMapper;
    private final OrderMapper orderMapper;

    public ProductService(ProductMapper productMapper, OrderMapper orderMapper) {
        this.productMapper = productMapper;
        this.orderMapper = orderMapper;
    }

    public List<Product> listProducts() {
        return productMapper.findAll();
    }

    public List<Order> listOrders() {
        return orderMapper.findAll();
    }

    public Order getOrder(String orderNo) {
        return orderMapper.findByOrderNo(orderNo);
    }

    @Transactional
    public Order createOrder(CreateOrderRequest req) {
        if (req == null || req.getCustomerName() == null || req.getCustomerName().isBlank()) {
            throw new IllegalArgumentException("customerName is required");
        }
        if (req.getCustomerPhone() == null || req.getCustomerPhone().isBlank()) {
            throw new IllegalArgumentException("customerPhone is required");
        }
        if (req.getProductId() == null || req.getQuantity() == null || req.getQuantity() < 1) {
            throw new IllegalArgumentException("productId and positive quantity are required");
        }
        Product product = productMapper.findById(req.getProductId());
        if (product == null || !Boolean.TRUE.equals(product.getActive())) {
            throw new IllegalArgumentException("product not found");
        }
        if (productMapper.decrementStock(product.getId(), req.getQuantity()) == 0) {
            throw new IllegalArgumentException("insufficient stock");
        }
        Order order = new Order();
        order.setOrderNo("SO-" + UUID.randomUUID().toString().substring(0, 8).toUpperCase());
        order.setCustomerName(req.getCustomerName().trim());
        order.setCustomerPhone(req.getCustomerPhone().trim());
        order.setProductId(product.getId());
        order.setProductName(product.getName());
        order.setUnitPriceCents(product.getPriceCents());
        order.setQuantity(req.getQuantity());
        order.setTotalCents(product.getPriceCents() * req.getQuantity());
        order.setStatus("PENDING");
        orderMapper.insert(order);
        return orderMapper.findByOrderNo(order.getOrderNo());
    }
}
