package com.example.transfer.web;

import com.example.transfer.dto.Dtos.*;
import com.example.transfer.service.TransferOrderService;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/orders")
public class TransferOrderController {
    private final TransferOrderService service;

    public TransferOrderController(TransferOrderService service) {
        this.service = service;
    }

    @GetMapping
    public PageResponse<OrderSummary> list(
            @RequestParam(required = false) String status,
            @RequestParam(required = false) Long warehouseId,
            @RequestParam(required = false) String keyword,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(defaultValue = "10") int size) {
        return service.list(status, warehouseId, keyword, page, size);
    }

    @PostMapping
    public ResponseEntity<OrderDetail> create(@RequestBody CreateOrderRequest request) {
        OrderDetail detail = service.create(request);
        return ResponseEntity.status(HttpStatus.CREATED).body(detail);
    }

    @GetMapping("/{id}")
    public OrderDetail get(@PathVariable Long id) {
        return service.get(id);
    }

    @PutMapping("/{id}")
    public OrderDetail update(@PathVariable Long id, @RequestBody UpdateOrderRequest request) {
        return service.update(id, request);
    }

    @PostMapping("/{id}/submit")
    public OrderDetail submit(@PathVariable Long id) {
        return service.submit(id);
    }

    @PostMapping("/{id}/approve")
    public OrderDetail approve(@PathVariable Long id, @RequestBody ApproveRequest request) {
        return service.approve(id, request);
    }

    @PostMapping("/{id}/reject")
    public OrderDetail reject(@PathVariable Long id, @RequestBody RejectRequest request) {
        return service.reject(id, request);
    }

    @PostMapping("/{id}/cancel")
    public OrderDetail cancel(@PathVariable Long id) {
        return service.cancel(id);
    }
}
