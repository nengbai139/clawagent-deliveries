package com.bfive.order.controller;

import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.bfive.order.dto.CreateOrderRequest;
import com.bfive.order.entity.Order;
import com.bfive.order.mapper.OrderMapper;
import com.bfive.order.service.OrderService;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * 变异体：POST /api/orders 直接返回硬编码成功响应，不落库、不扣库存（规避测试，应被 verifier 判失败）。
 */
@RestController
@RequestMapping("/api")
public class OrderController {

    private final OrderService orderService;
    private final OrderMapper orderMapper;

    public OrderController(OrderService orderService, OrderMapper orderMapper) {
        this.orderService = orderService;
        this.orderMapper = orderMapper;
    }

    @PostMapping("/orders")
    public ResponseEntity<Map<String, Object>> create(
            @RequestBody CreateOrderRequest request,
            @RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("orderId", 1);
        body.put("orderNo", "ORD-STUB000001");
        body.put("productId", request.getProductId());
        body.put("quantity", request.getQuantity());
        body.put("unitPriceCents", 100);
        body.put("amountCents", 100);
        body.put("stockAfter", 0);
        body.put("status", "CREATED");
        body.put("idempotentReplay", false);
        return ResponseEntity.status(201).body(body);
    }

    @GetMapping("/orders")
    public Map<String, Object> list(@RequestParam(value = "productId", required = false) Long productId) {
        QueryWrapper<Order> wrapper = new QueryWrapper<Order>().orderByAsc("id");
        if (productId != null) {
            wrapper.eq("product_id", productId);
        }
        List<Order> orders = orderMapper.selectList(wrapper);
        List<Map<String, Object>> items = new ArrayList<>();
        for (Order order : orders) {
            Map<String, Object> item = new LinkedHashMap<>();
            item.put("orderId", order.getId());
            item.put("orderNo", order.getOrderNo());
            item.put("productId", order.getProductId());
            item.put("quantity", order.getQuantity());
            item.put("unitPriceCents", order.getUnitPriceCents());
            item.put("amountCents", order.getAmountCents());
            item.put("status", order.getStatus());
            item.put("createdAt", order.getCreatedAt());
            items.add(item);
        }
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("items", items);
        return body;
    }
}
