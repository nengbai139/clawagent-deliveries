package com.example.transfer.web;

import com.example.transfer.dto.Dtos.*;
import com.example.transfer.service.TransferOrderService;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class MetaController {
    private final TransferOrderService service;

    public MetaController(TransferOrderService service) {
        this.service = service;
    }

    @GetMapping("/health")
    public Map<String, String> health() {
        return Map.of("status", "UP");
    }

    @GetMapping("/warehouses")
    public List<WarehouseView> warehouses() {
        return service.listWarehouses();
    }

    @GetMapping("/products")
    public List<ProductView> products() {
        return service.listProducts();
    }

    @GetMapping("/dashboard/summary")
    public DashboardSummary dashboard() {
        return service.dashboard();
    }

    @GetMapping("/inventory")
    public InventoryListResponse inventory(
            @RequestParam(required = false) Long warehouseId,
            @RequestParam(defaultValue = "false") boolean lowStockOnly) {
        return service.listInventory(warehouseId, lowStockOnly);
    }
}
