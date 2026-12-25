package com.example.transfer.service;

import com.example.transfer.config.AppProperties;
import com.example.transfer.domain.Inventory;
import com.example.transfer.domain.OrderStatus;
import com.example.transfer.domain.Product;
import com.example.transfer.domain.TransferOrder;
import com.example.transfer.domain.Warehouse;
import com.example.transfer.dto.Dtos.*;
import com.example.transfer.error.ApiException;
import com.example.transfer.repo.InventoryRepository;
import com.example.transfer.repo.ProductRepository;
import com.example.transfer.repo.TransferOrderRepository;
import com.example.transfer.repo.WarehouseRepository;
import jakarta.persistence.criteria.Predicate;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.data.jpa.domain.Specification;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.*;
import java.util.function.Function;
import java.util.stream.Collectors;

/**
 * 初始 workspace 的后端服务。
 *
 * <p>查询类能力（列表筛选分页、详情、汇总、库存、基础资料）已经实现并作为
 * 既有功能保留；命令类能力（创建/编辑/提交/审批/驳回/取消）留空，待按
 * requirements/task-brief.md 实现。</p>
 */
@Service
public class TransferOrderService {

    private final TransferOrderRepository orders;
    private final InventoryRepository inventories;
    private final WarehouseRepository warehouses;
    private final ProductRepository products;
    private final AppProperties props;

    public TransferOrderService(TransferOrderRepository orders,
                                InventoryRepository inventories,
                                WarehouseRepository warehouses,
                                ProductRepository products,
                                AppProperties props) {
        this.orders = orders;
        this.inventories = inventories;
        this.warehouses = warehouses;
        this.products = products;
        this.props = props;
    }

    // ------------------------------------------------------------------
    // Existing read features
    // ------------------------------------------------------------------

    @Transactional(readOnly = true)
    public PageResponse<OrderSummary> list(String statusParam, Long warehouseId, String keyword,
                                           int page, int size) {
        if (page < 0) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("page must be >= 0"));
        }
        if (size < 1 || size > 100) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("size must be between 1 and 100"));
        }
        OrderStatus status = parseStatus(statusParam);
        String kw = keyword == null ? null : keyword.trim().toLowerCase(Locale.ROOT);

        Specification<TransferOrder> spec = (root, query, cb) -> {
            List<Predicate> predicates = new ArrayList<>();
            if (status != null) {
                predicates.add(cb.equal(root.get("status"), status));
            }
            if (warehouseId != null) {
                predicates.add(cb.or(
                        cb.equal(root.get("fromWarehouseId"), warehouseId),
                        cb.equal(root.get("toWarehouseId"), warehouseId)));
            }
            if (kw != null && !kw.isEmpty()) {
                String like = "%" + kw + "%";
                predicates.add(cb.or(
                        cb.like(cb.lower(root.get("orderNo")), like),
                        cb.like(cb.lower(root.get("createdBy")), like)));
            }
            return cb.and(predicates.toArray(new Predicate[0]));
        };

        Page<TransferOrder> result = orders.findAll(spec,
                PageRequest.of(page, size, Sort.by(Sort.Direction.DESC, "id")));
        Map<Long, Warehouse> warehouseMap = warehouseMap();
        List<OrderSummary> content = result.getContent().stream()
                .map(o -> toSummary(o, warehouseMap))
                .toList();
        return new PageResponse<>(content, result.getNumber(), result.getSize(),
                result.getTotalElements(), result.getTotalPages());
    }

    @Transactional(readOnly = true)
    public OrderDetail get(Long id) {
        TransferOrder order = orders.findById(id)
                .orElseThrow(() -> new ApiException(HttpStatus.NOT_FOUND, "ORDER_NOT_FOUND",
                        "Transfer order not found: " + id, List.of("orderId=" + id)));
        return toDetail(order);
    }

    @Transactional(readOnly = true)
    public DashboardSummary dashboard() {
        Map<String, Long> counts = new LinkedHashMap<>();
        for (OrderStatus s : OrderStatus.values()) {
            counts.put(s.name(), 0L);
        }
        for (Object[] row : orders.countGroupByStatus()) {
            counts.put(((OrderStatus) row[0]).name(), ((Number) row[1]).longValue());
        }
        List<Inventory> allInventory = inventories.findAll();
        long totalStock = allInventory.stream().mapToLong(Inventory::getQuantity).sum();
        int threshold = props.getLowStockThreshold();
        long lowStock = allInventory.stream()
                .filter(i -> i.getAvailable() < threshold)
                .count();
        return new DashboardSummary(orders.count(), counts, totalStock, threshold, lowStock);
    }

    @Transactional(readOnly = true)
    public InventoryListResponse listInventory(Long warehouseId, boolean lowStockOnly) {
        if (warehouseId != null && !warehouses.existsById(warehouseId)) {
            throw new ApiException(HttpStatus.NOT_FOUND, "WAREHOUSE_NOT_FOUND",
                    "Warehouse not found: " + warehouseId, List.of("warehouseId=" + warehouseId));
        }
        List<Inventory> rows = warehouseId == null
                ? inventories.findAllByOrderByWarehouseIdAscProductIdAsc()
                : inventories.findByWarehouseIdOrderByProductIdAsc(warehouseId);
        Map<Long, Warehouse> whs = warehouseMap();
        Map<Long, Product> prods = productMap();
        int threshold = props.getLowStockThreshold();
        List<InventoryView> all = rows.stream().map(i -> {
            Warehouse w = whs.get(i.getWarehouseId());
            Product p = prods.get(i.getProductId());
            boolean low = i.getAvailable() < threshold;
            return new InventoryView(i.getWarehouseId(),
                    w == null ? null : w.getCode(), w == null ? null : w.getName(),
                    i.getProductId(),
                    p == null ? null : p.getSku(), p == null ? null : p.getName(),
                    p == null ? null : p.getUnit(),
                    i.getQuantity(), i.getReserved(), i.getAvailable(), low);
        }).toList();
        int lowCount = (int) all.stream().filter(InventoryView::lowStock).count();
        List<InventoryView> filtered = lowStockOnly
                ? all.stream().filter(InventoryView::lowStock).toList()
                : all;
        return new InventoryListResponse(filtered, filtered.size(), threshold, lowCount);
    }

    @Transactional(readOnly = true)
    public List<WarehouseView> listWarehouses() {
        return warehouses.findAll(Sort.by("id")).stream()
                .map(w -> new WarehouseView(w.getId(), w.getCode(), w.getName(), w.getLocation()))
                .toList();
    }

    @Transactional(readOnly = true)
    public List<ProductView> listProducts() {
        return products.findAll(Sort.by("id")).stream()
                .map(p -> new ProductView(p.getId(), p.getSku(), p.getName(), p.getUnit(), p.getUnitPrice()))
                .toList();
    }

    // ------------------------------------------------------------------
    // TODO: 命令类功能待实现（见 requirements/task-brief.md）
    // ------------------------------------------------------------------

    @Transactional
    public OrderDetail create(CreateOrderRequest req) {
        throw notImplemented("create order");
    }

    @Transactional
    public OrderDetail update(Long id, UpdateOrderRequest req) {
        throw notImplemented("update draft order");
    }

    @Transactional
    public OrderDetail submit(Long id) {
        throw notImplemented("submit order for approval");
    }

    @Transactional
    public OrderDetail approve(Long id, ApproveRequest req) {
        throw notImplemented("approve order");
    }

    @Transactional
    public OrderDetail reject(Long id, RejectRequest req) {
        throw notImplemented("reject order");
    }

    @Transactional
    public OrderDetail cancel(Long id) {
        throw notImplemented("cancel order");
    }

    // ------------------------------------------------------------------
    // Helpers for existing queries
    // ------------------------------------------------------------------

    private ApiException notImplemented(String feature) {
        return new ApiException(HttpStatus.NOT_IMPLEMENTED, "NOT_IMPLEMENTED",
                "Not implemented yet: " + feature);
    }

    private OrderStatus parseStatus(String raw) {
        if (raw == null || raw.trim().isEmpty()) {
            return null;
        }
        try {
            return OrderStatus.valueOf(raw.trim().toUpperCase(Locale.ROOT));
        } catch (IllegalArgumentException ex) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "INVALID_STATUS",
                    "Invalid status: " + raw,
                    List.of("Allowed values: DRAFT, PENDING, APPROVED, REJECTED, CANCELLED"));
        }
    }

    private Map<Long, Warehouse> warehouseMap() {
        return warehouses.findAll().stream()
                .collect(Collectors.toMap(Warehouse::getId, Function.identity()));
    }

    private Map<Long, Product> productMap() {
        return products.findAll().stream()
                .collect(Collectors.toMap(Product::getId, Function.identity()));
    }

    private OrderSummary toSummary(TransferOrder order, Map<Long, Warehouse> whs) {
        return new OrderSummary(order.getId(), order.getOrderNo(), order.getStatus().name(),
                warehouseRef(order.getFromWarehouseId(), whs),
                warehouseRef(order.getToWarehouseId(), whs),
                order.getItems().size(), order.getTotalQuantity(),
                order.getCreatedBy(), order.getApprovedBy(), order.getRejectReason(),
                order.getCreatedAt(), order.getUpdatedAt(),
                order.getVersion() == null ? 0L : order.getVersion());
    }

    private OrderDetail toDetail(TransferOrder order) {
        Map<Long, Warehouse> whs = warehouseMap();
        Map<Long, Product> prods = productMap();
        List<OrderItemView> itemViews = new ArrayList<>(order.getItems())
                .stream()
                .sorted(Comparator.comparing(i -> i.getProductId()))
                .map(i -> {
                    Product p = prods.get(i.getProductId());
                    return new OrderItemView(i.getProductId(),
                            p == null ? null : p.getSku(),
                            p == null ? null : p.getName(),
                            p == null ? null : p.getUnit(),
                            i.getUnitPrice(), i.getQuantity());
                }).toList();
        return new OrderDetail(order.getId(), order.getOrderNo(), order.getStatus().name(),
                warehouseRef(order.getFromWarehouseId(), whs),
                warehouseRef(order.getToWarehouseId(), whs),
                itemViews, itemViews.size(), order.getTotalQuantity(),
                order.getCreatedBy(), order.getApprovedBy(), order.getRejectReason(),
                order.getCreatedAt(), order.getUpdatedAt(),
                order.getVersion() == null ? 0L : order.getVersion());
    }

    private WarehouseRef warehouseRef(Long id, Map<Long, Warehouse> whs) {
        Warehouse w = whs.get(id);
        return w == null ? new WarehouseRef(id, null, null)
                : new WarehouseRef(w.getId(), w.getCode(), w.getName());
    }
}
