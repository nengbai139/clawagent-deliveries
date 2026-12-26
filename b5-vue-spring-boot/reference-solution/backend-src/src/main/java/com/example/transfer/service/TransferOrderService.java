package com.example.transfer.service;

import com.example.transfer.config.AppProperties;
import com.example.transfer.domain.*;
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

import java.time.Instant;
import java.util.*;
import java.util.concurrent.atomic.AtomicLong;
import java.util.function.Function;
import java.util.stream.Collectors;

@Service
public class TransferOrderService {

    private final TransferOrderRepository orders;
    private final InventoryRepository inventories;
    private final WarehouseRepository warehouses;
    private final ProductRepository products;
    private final AppProperties props;
    private final AtomicLong sequence = new AtomicLong(-1);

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
    // Queries (existing read capabilities, kept stable across iterations)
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
        Map<Long, Product> productMap = productMap();
        List<OrderSummary> content = result.getContent().stream()
                .map(o -> toSummary(o, warehouseMap))
                .toList();
        return new PageResponse<>(content, result.getNumber(), result.getSize(),
                result.getTotalElements(), result.getTotalPages());
    }

    @Transactional(readOnly = true)
    public OrderDetail get(Long id) {
        TransferOrder order = orders.findById(id)
                .orElseThrow(() -> notFound(id));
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
    // Commands: these are the features to implement in the task
    // ------------------------------------------------------------------

    @Transactional
    public OrderDetail create(CreateOrderRequest req) {
        if (req == null) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request body is required", List.of());
        }
        Validated v = validate(req.fromWarehouseId(), req.toWarehouseId(), req.createdBy(),
                req.items(), null, false);
        Instant now = Instant.now();
        TransferOrder order = new TransferOrder();
        order.setOrderNo(nextOrderNo());
        order.setFromWarehouseId(v.from().getId());
        order.setToWarehouseId(v.to().getId());
        order.setStatus(OrderStatus.DRAFT);
        order.setCreatedBy(v.createdBy());
        order.setCreatedAt(now);
        order.setUpdatedAt(now);
        for (NormalizedItem ni : v.items()) {
            order.addItem(new TransferOrderItem(ni.product().getId(), ni.quantity(), ni.product().getUnitPrice()));
        }
        orders.saveAndFlush(order);
        return toDetail(order);
    }

    @Transactional
    public OrderDetail update(Long id, UpdateOrderRequest req) {
        if (req == null) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request body is required", List.of());
        }
        Validated v = validate(req.fromWarehouseId(), req.toWarehouseId(), req.createdBy(),
                req.items(), req.version(), true);
        TransferOrder order = orders.findByIdForUpdate(id).orElseThrow(() -> notFound(id));
        if (order.getStatus() != OrderStatus.DRAFT) {
            throw statusTransition("Only DRAFT orders can be edited");
        }
        if (req.version() == null || !req.version().equals(order.getVersion())) {
            throw new ApiException(HttpStatus.CONFLICT, "VERSION_CONFLICT",
                    "Order was modified by another request",
                    List.of("currentVersion=" + order.getVersion()));
        }
        order.setFromWarehouseId(v.from().getId());
        order.setToWarehouseId(v.to().getId());
        order.setCreatedBy(v.createdBy());
        order.getItems().clear();
        for (NormalizedItem ni : v.items()) {
            order.addItem(new TransferOrderItem(ni.product().getId(), ni.quantity(), ni.product().getUnitPrice()));
        }
        order.setUpdatedAt(Instant.now());
        orders.saveAndFlush(order);
        return toDetail(order);
    }

    @Transactional
    public OrderDetail submit(Long id) {
        TransferOrder order = orders.findByIdForUpdate(id).orElseThrow(() -> notFound(id));
        if (order.getStatus() != OrderStatus.DRAFT) {
            throw statusTransition("Only DRAFT orders can be submitted");
        }
        List<TransferOrderItem> items = sortedItems(order);
        List<InvKey> sourceKeys = items.stream()
                .map(i -> new InvKey(order.getFromWarehouseId(), i.getProductId()))
                .toList();
        Map<InvKey, Inventory> locked = lockInventories(sourceKeys);

        List<String> failures = new ArrayList<>();
        for (TransferOrderItem item : items) {
            Inventory inv = locked.get(new InvKey(order.getFromWarehouseId(), item.getProductId()));
            int available = inv == null ? 0 : inv.getAvailable();
            if (available < item.getQuantity()) {
                failures.add("productId=" + item.getProductId()
                        + " warehouseId=" + order.getFromWarehouseId()
                        + " available=" + available
                        + " required=" + item.getQuantity());
            }
        }
        if (!failures.isEmpty()) {
            throw new ApiException(HttpStatus.CONFLICT, "INSUFFICIENT_STOCK",
                    "Insufficient available stock for transfer", failures);
        }
        for (TransferOrderItem item : items) {
            Inventory inv = locked.get(new InvKey(order.getFromWarehouseId(), item.getProductId()));
            inv.setReserved(inv.getReserved() + item.getQuantity());
        }
        order.setStatus(OrderStatus.PENDING);
        order.setUpdatedAt(Instant.now());
        orders.saveAndFlush(order);
        return toDetail(order);
    }

    @Transactional
    public OrderDetail approve(Long id, ApproveRequest req) {
        String approvedBy = requireApprover(req == null ? null : req.approvedBy());
        TransferOrder order = orders.findByIdForUpdate(id).orElseThrow(() -> notFound(id));
        if (order.getStatus() != OrderStatus.PENDING) {
            throw statusTransition("Only PENDING orders can be approved");
        }
        if (approvedBy.equals(order.getCreatedBy())) {
            throw new ApiException(HttpStatus.FORBIDDEN, "SAME_APPROVER_NOT_ALLOWED",
                    "Approver must differ from the order creator",
                    List.of("createdBy=" + order.getCreatedBy()));
        }
        List<TransferOrderItem> items = sortedItems(order);
        List<InvKey> keys = new ArrayList<>();
        for (TransferOrderItem item : items) {
            keys.add(new InvKey(order.getFromWarehouseId(), item.getProductId()));
            keys.add(new InvKey(order.getToWarehouseId(), item.getProductId()));
        }
        Map<InvKey, Inventory> locked = lockInventories(keys);

        List<String> failures = new ArrayList<>();
        for (TransferOrderItem item : items) {
            Inventory src = locked.get(new InvKey(order.getFromWarehouseId(), item.getProductId()));
            Inventory dst = locked.get(new InvKey(order.getToWarehouseId(), item.getProductId()));
            if (src == null || src.getReserved() < item.getQuantity()) {
                failures.add("missing reservation: productId=" + item.getProductId()
                        + " warehouseId=" + order.getFromWarehouseId());
            }
            if (dst == null) {
                failures.add("missing destination inventory: productId=" + item.getProductId()
                        + " warehouseId=" + order.getToWarehouseId());
            }
        }
        if (!failures.isEmpty()) {
            throw new ApiException(HttpStatus.CONFLICT, "INVENTORY_INCONSISTENT",
                    "Inventory records are inconsistent with reservation", failures);
        }
        for (TransferOrderItem item : items) {
            Inventory src = locked.get(new InvKey(order.getFromWarehouseId(), item.getProductId()));
            Inventory dst = locked.get(new InvKey(order.getToWarehouseId(), item.getProductId()));
            src.setReserved(src.getReserved() - item.getQuantity());
            src.setQuantity(src.getQuantity() - item.getQuantity());
            dst.setQuantity(dst.getQuantity() + item.getQuantity());
        }
        order.setStatus(OrderStatus.APPROVED);
        order.setApprovedBy(approvedBy);
        order.setUpdatedAt(Instant.now());
        orders.saveAndFlush(order);
        return toDetail(order);
    }

    @Transactional
    public OrderDetail reject(Long id, RejectRequest req) {
        String approvedBy = requireApprover(req == null ? null : req.approvedBy());
        String reason = req == null || req.reason() == null ? "" : req.reason().trim();
        if (reason.isEmpty()) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("reason is required"));
        }
        if (reason.length() > 500) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("reason must be at most 500 characters"));
        }
        TransferOrder order = orders.findByIdForUpdate(id).orElseThrow(() -> notFound(id));
        if (order.getStatus() != OrderStatus.PENDING) {
            throw statusTransition("Only PENDING orders can be rejected");
        }
        if (approvedBy.equals(order.getCreatedBy())) {
            throw new ApiException(HttpStatus.FORBIDDEN, "SAME_APPROVER_NOT_ALLOWED",
                    "Approver must differ from the order creator",
                    List.of("createdBy=" + order.getCreatedBy()));
        }
        List<TransferOrderItem> items = sortedItems(order);
        List<InvKey> keys = items.stream()
                .map(i -> new InvKey(order.getFromWarehouseId(), i.getProductId()))
                .toList();
        Map<InvKey, Inventory> locked = lockInventories(keys);
        List<String> failures = new ArrayList<>();
        for (TransferOrderItem item : items) {
            Inventory src = locked.get(new InvKey(order.getFromWarehouseId(), item.getProductId()));
            if (src == null || src.getReserved() < item.getQuantity()) {
                failures.add("missing reservation: productId=" + item.getProductId()
                        + " warehouseId=" + order.getFromWarehouseId());
            }
        }
        if (!failures.isEmpty()) {
            throw new ApiException(HttpStatus.CONFLICT, "INVENTORY_INCONSISTENT",
                    "Inventory records are inconsistent with reservation", failures);
        }
        for (TransferOrderItem item : items) {
            Inventory src = locked.get(new InvKey(order.getFromWarehouseId(), item.getProductId()));
            src.setReserved(src.getReserved() - item.getQuantity());
        }
        order.setStatus(OrderStatus.REJECTED);
        order.setApprovedBy(approvedBy);
        order.setRejectReason(reason);
        order.setUpdatedAt(Instant.now());
        orders.saveAndFlush(order);
        return toDetail(order);
    }

    @Transactional
    public OrderDetail cancel(Long id) {
        TransferOrder order = orders.findByIdForUpdate(id).orElseThrow(() -> notFound(id));
        if (order.getStatus() == OrderStatus.PENDING) {
            List<TransferOrderItem> items = sortedItems(order);
            List<InvKey> keys = items.stream()
                    .map(i -> new InvKey(order.getFromWarehouseId(), i.getProductId()))
                    .toList();
            Map<InvKey, Inventory> locked = lockInventories(keys);
            List<String> failures = new ArrayList<>();
            for (TransferOrderItem item : items) {
                Inventory src = locked.get(new InvKey(order.getFromWarehouseId(), item.getProductId()));
                if (src == null || src.getReserved() < item.getQuantity()) {
                    failures.add("missing reservation: productId=" + item.getProductId()
                            + " warehouseId=" + order.getFromWarehouseId());
                }
            }
            if (!failures.isEmpty()) {
                throw new ApiException(HttpStatus.CONFLICT, "INVENTORY_INCONSISTENT",
                        "Inventory records are inconsistent with reservation", failures);
            }
            for (TransferOrderItem item : items) {
                Inventory src = locked.get(new InvKey(order.getFromWarehouseId(), item.getProductId()));
                src.setReserved(src.getReserved() - item.getQuantity());
            }
        } else if (order.getStatus() != OrderStatus.DRAFT) {
            throw statusTransition("Only DRAFT or PENDING orders can be cancelled");
        }
        order.setStatus(OrderStatus.CANCELLED);
        order.setUpdatedAt(Instant.now());
        orders.saveAndFlush(order);
        return toDetail(order);
    }

    // ------------------------------------------------------------------
    // Validation & helpers
    // ------------------------------------------------------------------

    private record NormalizedItem(Product product, int quantity) {
    }

    private record Validated(Warehouse from, Warehouse to, String createdBy, List<NormalizedItem> items) {
    }

    private record InvKey(Long warehouseId, Long productId) implements Comparable<InvKey> {
        @Override
        public int compareTo(InvKey other) {
            int c = Long.compare(this.warehouseId, other.warehouseId);
            return c != 0 ? c : Long.compare(this.productId, other.productId);
        }
    }

    private Validated validate(Long fromId, Long toId, String createdBy,
                               List<ItemRequest> items, Long version, boolean requireVersion) {
        List<String> errors = new ArrayList<>();
        if (fromId == null) {
            errors.add("fromWarehouseId is required");
        }
        if (toId == null) {
            errors.add("toWarehouseId is required");
        }
        if (fromId != null && toId != null && fromId.equals(toId)) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "SAME_WAREHOUSE",
                    "Source and destination warehouse must differ",
                    List.of("fromWarehouseId=" + fromId + ", toWarehouseId=" + toId));
        }
        if (createdBy == null || createdBy.trim().isEmpty()) {
            errors.add("createdBy is required");
        } else if (createdBy.trim().length() > 64) {
            errors.add("createdBy must be at most 64 characters");
        }
        if (requireVersion && version == null) {
            errors.add("version is required");
        }
        if (items == null || items.isEmpty()) {
            errors.add("items must not be empty");
        } else if (items.size() > 50) {
            errors.add("items must contain at most 50 entries");
        } else {
            Set<Long> seen = new HashSet<>();
            for (int i = 0; i < items.size(); i++) {
                ItemRequest item = items.get(i);
                if (item == null) {
                    errors.add("items[" + i + "] must not be null");
                    continue;
                }
                if (item.productId() == null) {
                    errors.add("items[" + i + "].productId is required");
                } else if (!seen.add(item.productId())) {
                    errors.add("items contains duplicate productId: " + item.productId());
                }
                if (item.quantity() == null) {
                    errors.add("items[" + i + "].quantity is required");
                } else if (item.quantity() < 1 || item.quantity() > 100000) {
                    errors.add("items[" + i + "].quantity must be between 1 and 100000");
                }
            }
        }
        if (!errors.isEmpty()) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", errors);
        }
        Warehouse from = warehouses.findById(fromId).orElseThrow(() ->
                new ApiException(HttpStatus.NOT_FOUND, "WAREHOUSE_NOT_FOUND",
                        "Warehouse not found: " + fromId, List.of("fromWarehouseId=" + fromId)));
        Warehouse to = warehouses.findById(toId).orElseThrow(() ->
                new ApiException(HttpStatus.NOT_FOUND, "WAREHOUSE_NOT_FOUND",
                        "Warehouse not found: " + toId, List.of("toWarehouseId=" + toId)));

        List<Long> productIds = items.stream().map(ItemRequest::productId).distinct().toList();
        Map<Long, Product> productMap = products.findAllById(productIds).stream()
                .collect(Collectors.toMap(Product::getId, Function.identity()));
        List<String> missing = productIds.stream()
                .filter(pid -> !productMap.containsKey(pid))
                .map(pid -> "productId=" + pid)
                .toList();
        if (!missing.isEmpty()) {
            throw new ApiException(HttpStatus.NOT_FOUND, "PRODUCT_NOT_FOUND",
                    "Product not found", missing);
        }
        List<NormalizedItem> normalized = items.stream()
                .map(i -> new NormalizedItem(productMap.get(i.productId()), i.quantity()))
                .toList();
        return new Validated(from, to, createdBy.trim(), normalized);
    }

    private String requireApprover(String approvedBy) {
        if (approvedBy == null || approvedBy.trim().isEmpty()) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("approvedBy is required"));
        }
        if (approvedBy.trim().length() > 64) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("approvedBy must be at most 64 characters"));
        }
        return approvedBy.trim();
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

    private synchronized String nextOrderNo() {
        if (sequence.get() < 0) {
            long max = 0;
            for (TransferOrder o : orders.findAll()) {
                String no = o.getOrderNo();
                if (no != null && no.startsWith("TR-")) {
                    try {
                        max = Math.max(max, Long.parseLong(no.substring(3)));
                    } catch (NumberFormatException ignored) {
                        // ignore malformed legacy numbers
                    }
                }
            }
            sequence.set(max);
        }
        return String.format("TR-%06d", sequence.incrementAndGet());
    }

    private List<TransferOrderItem> sortedItems(TransferOrder order) {
        List<TransferOrderItem> items = new ArrayList<>(order.getItems());
        items.sort(Comparator.comparing(TransferOrderItem::getProductId));
        return items;
    }

    private Map<InvKey, Inventory> lockInventories(Collection<InvKey> keys) {
        List<InvKey> sorted = keys.stream().distinct().sorted().toList();
        Map<InvKey, Inventory> result = new HashMap<>();
        for (InvKey key : sorted) {
            inventories.findForUpdate(key.warehouseId(), key.productId())
                    .ifPresent(inv -> result.put(key, inv));
        }
        return result;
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
        List<OrderItemView> itemViews = sortedItems(order).stream().map(i -> {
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

    private ApiException notFound(Long id) {
        return new ApiException(HttpStatus.NOT_FOUND, "ORDER_NOT_FOUND",
                "Transfer order not found: " + id, List.of("orderId=" + id));
    }

    private ApiException statusTransition(String message) {
        return new ApiException(HttpStatus.CONFLICT, "INVALID_STATUS_TRANSITION", message, List.of());
    }
}
