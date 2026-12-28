package com.example.ecomsec.api;

import com.example.ecomsec.model.OrderView;
import com.example.ecomsec.service.OrderQuerySvc;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/orders")
public class OrderController {

    private final OrderQuerySvc orderQuerySvc;

    public OrderController(OrderQuerySvc orderQuerySvc) {
        this.orderQuerySvc = orderQuerySvc;
    }

    @GetMapping("/{orderId}")
    public OrderView getOrder(
            @PathVariable String orderId,
            @RequestHeader(value = "X-User-Id", required = false) String currentUserId) {
        return orderQuerySvc.getOrder(orderId, currentUserId);
    }
}
