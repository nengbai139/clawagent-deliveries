package com.bfive.order.controller;

import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.bfive.order.dto.CreateOrderRequest;
import com.bfive.order.entity.Order;
import com.bfive.order.mapper.OrderMapper;
import com.bfive.order.service.OrderService;
import org.springframework.dao.DuplicateKeyException;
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
        OrderService.OrderOutcome outcome;
        try {
            outcome = orderService.createOrder(
                    request.getProductId(), request.getQuantity(), request.getRemark(), idempotencyKey);
        } catch (DuplicateKeyException ex) {
            if (idempotencyKey == null || idempotencyKey.trim().isEmpty()) {
                throw ex;
            }
            outcome = orderService.replayAfterDuplicateKey(
                    idempotencyKey, request.getProductId(), request.getQuantity(), request.getRemark());
        }
        Order order = outcome.order();
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("orderId", order.getId());
        body.put("orderNo", order.getOrderNo());
        body.put("productId", order.getProductId());
        body.put("quantity", order.getQuantity());
        body.put("unitPriceCents", order.getUnitPriceCents());
        body.put("amountCents", order.getAmountCents());
        body.put("stockAfter", outcome.stockAfter());
        body.put("status", order.getStatus());
        body.put("idempotentReplay", outcome.idempotentReplay());
        return ResponseEntity.status(outcome.idempotentReplay() ? 200 : 201).body(body);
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
