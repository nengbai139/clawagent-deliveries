package com.example.transfer.alt;

import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class AltController {
    private final AltService service;

    public AltController(AltService service) {
        this.service = service;
    }

    @GetMapping("/health")
    public Map<String, String> health() {
        return Map.of("status", "UP");
    }

    @GetMapping("/warehouses")
    public List<Map<String, Object>> warehouses() {
        return service.warehouses();
    }

    @GetMapping("/products")
    public List<Map<String, Object>> products() {
        return service.products();
    }

    @GetMapping("/dashboard/summary")
    public Map<String, Object> dashboard() {
        return service.dashboard();
    }

    @GetMapping("/inventory")
    public Map<String, Object> inventory(@RequestParam(required = false) Long warehouseId,
                                         @RequestParam(defaultValue = "false") boolean lowStockOnly) {
        return service.inventory(warehouseId, lowStockOnly);
    }

    @GetMapping("/orders")
    public Map<String, Object> list(@RequestParam(required = false) String status,
                                    @RequestParam(required = false) Long warehouseId,
                                    @RequestParam(required = false) String keyword,
                                    @RequestParam(defaultValue = "0") int page,
                                    @RequestParam(defaultValue = "10") int size) {
        return service.list(status, warehouseId, keyword, page, size);
    }

    @PostMapping("/orders")
    public ResponseEntity<Map<String, Object>> create(@RequestBody AltService.CreateReq request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(service.create(request));
    }

    @GetMapping("/orders/{id}")
    public Map<String, Object> get(@PathVariable long id) {
        return service.get(id);
    }

    @PutMapping("/orders/{id}")
    public Map<String, Object> update(@PathVariable long id, @RequestBody AltService.UpdateReq request) {
        return service.update(id, request);
    }

    @PostMapping("/orders/{id}/submit")
    public Map<String, Object> submit(@PathVariable long id) {
        return service.submit(id);
    }

    @PostMapping("/orders/{id}/approve")
    public Map<String, Object> approve(@PathVariable long id, @RequestBody AltService.ApproveReq request) {
        return service.approve(id, request);
    }

    @PostMapping("/orders/{id}/reject")
    public Map<String, Object> reject(@PathVariable long id, @RequestBody AltService.RejectReq request) {
        return service.reject(id, request);
    }

    @PostMapping("/orders/{id}/cancel")
    public Map<String, Object> cancel(@PathVariable long id) {
        return service.cancel(id);
    }
}
