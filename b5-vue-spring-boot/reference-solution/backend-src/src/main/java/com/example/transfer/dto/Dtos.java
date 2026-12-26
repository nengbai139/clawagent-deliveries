package com.example.transfer.dto;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.Map;

public final class Dtos {
    private Dtos() {
    }

    public record WarehouseRef(Long id, String code, String name) {
    }

    public record WarehouseView(Long id, String code, String name, String location) {
    }

    public record ProductView(Long id, String sku, String name, String unit, BigDecimal unitPrice) {
    }

    public record ItemRequest(Long productId, Integer quantity) {
    }

    public record CreateOrderRequest(Long fromWarehouseId, Long toWarehouseId, String createdBy,
                                     List<ItemRequest> items) {
    }

    public record UpdateOrderRequest(Long fromWarehouseId, Long toWarehouseId, String createdBy,
                                     List<ItemRequest> items, Long version) {
    }

    public record ApproveRequest(String approvedBy) {
    }

    public record RejectRequest(String approvedBy, String reason) {
    }

    public record OrderItemView(Long productId, String sku, String productName, String unit,
                                BigDecimal unitPrice, int quantity) {
    }

    public record OrderSummary(Long id, String orderNo, String status,
                               WarehouseRef fromWarehouse, WarehouseRef toWarehouse,
                               int itemCount, long totalQuantity,
                               String createdBy, String approvedBy, String rejectReason,
                               Instant createdAt, Instant updatedAt, long version) {
    }

    public record OrderDetail(Long id, String orderNo, String status,
                              WarehouseRef fromWarehouse, WarehouseRef toWarehouse,
                              List<OrderItemView> items, int itemCount, long totalQuantity,
                              String createdBy, String approvedBy, String rejectReason,
                              Instant createdAt, Instant updatedAt, long version) {
    }

    public record PageResponse<T>(List<T> content, int page, int size,
                                  long totalElements, int totalPages) {
    }

    public record InventoryView(Long warehouseId, String warehouseCode, String warehouseName,
                                Long productId, String sku, String productName, String unit,
                                int quantity, int reserved, int available, boolean lowStock) {
    }

    public record InventoryListResponse(List<InventoryView> items, int total,
                                        int lowStockThreshold, int lowStockCount) {
    }

    public record DashboardSummary(long totalOrders, Map<String, Long> countsByStatus,
                                   long totalStockQuantity, int lowStockThreshold,
                                   long lowStockCount) {
    }
}
