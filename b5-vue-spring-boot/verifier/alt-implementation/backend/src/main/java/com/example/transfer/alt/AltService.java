package com.example.transfer.alt;

import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.*;

/**
 * Alternative correct implementation of the same HTTP contract:
 * plain Spring Web + synchronized in-memory store (no JPA, no H2).
 * Used to prove the verifier is black-box and does not bind implementation details.
 */
@Service
public class AltService {

    public record ItemReq(Long productId, Integer quantity) {
    }

    public record CreateReq(Long fromWarehouseId, Long toWarehouseId, String createdBy, List<ItemReq> items) {
    }

    public record UpdateReq(Long fromWarehouseId, Long toWarehouseId, String createdBy, List<ItemReq> items,
                            Long version) {
    }

    public record ApproveReq(String approvedBy) {
    }

    public record RejectReq(String approvedBy, String reason) {
    }

    private record Warehouse(long id, String code, String name, String location) {
    }

    private record Product(long id, String sku, String name, String unit, BigDecimal unitPrice) {
    }

    private static class Inv {
        long warehouseId;
        long productId;
        int quantity;
        int reserved;

        Inv(long w, long p, int q, int r) {
            this.warehouseId = w;
            this.productId = p;
            this.quantity = q;
            this.reserved = r;
        }

        int available() {
            return quantity - reserved;
        }
    }

    private static class Item {
        long productId;
        int quantity;
        BigDecimal unitPrice;

        Item(long productId, int quantity, BigDecimal unitPrice) {
            this.productId = productId;
            this.quantity = quantity;
            this.unitPrice = unitPrice;
        }
    }

    private static class Order {
        long id;
        String orderNo;
        long fromId;
        long toId;
        String status;
        String createdBy;
        String approvedBy;
        String rejectReason;
        Instant createdAt;
        Instant updatedAt;
        long version;
        List<Item> items = new ArrayList<>();
    }

    private final Map<Long, Warehouse> warehouses = new TreeMap<>();
    private final Map<Long, Product> products = new TreeMap<>();
    private final Map<String, Inv> inventory = new HashMap<>();
    private final Map<Long, Order> orders = new TreeMap<>();
    private long sequence = 5;
    private final int lowStockThreshold;

    public AltService(@Value("${app.low-stock-threshold:10}") int lowStockThreshold) {
        this.lowStockThreshold = lowStockThreshold;
        seed();
    }

    private static String key(long warehouseId, long productId) {
        return warehouseId + ":" + productId;
    }

    private void seed() {
        warehouses.put(1L, new Warehouse(1L, "WH-SH", "上海中心仓", "上海市青浦区"));
        warehouses.put(2L, new Warehouse(2L, "WH-BJ", "北京仓库", "北京市通州区"));
        warehouses.put(3L, new Warehouse(3L, "WH-GZ", "广州仓库", "广州市白云区"));

        products.put(1L, new Product(1L, "SKU-1001", "机械键盘", "把", new BigDecimal("299.00")));
        products.put(2L, new Product(2L, "SKU-1002", "无线鼠标", "个", new BigDecimal("129.00")));
        products.put(3L, new Product(3L, "SKU-1003", "27寸显示器", "台", new BigDecimal("1299.00")));
        products.put(4L, new Product(4L, "SKU-1004", "Type-C 扩展坞", "个", new BigDecimal("399.00")));
        products.put(5L, new Product(5L, "SKU-1005", "移动硬盘", "块", new BigDecimal("599.00")));

        long[][] stock = {
                {1, 1, 120, 0}, {1, 2, 300, 0}, {1, 3, 40, 0}, {1, 4, 80, 0}, {1, 5, 60, 0},
                {2, 1, 50, 0}, {2, 2, 20, 10}, {2, 3, 15, 0}, {2, 4, 0, 0}, {2, 5, 120, 0},
                {3, 1, 10, 0}, {3, 2, 45, 0}, {3, 3, 25, 0}, {3, 4, 60, 0}, {3, 5, 10, 0}
        };
        for (long[] s : stock) {
            inventory.put(key(s[0], s[1]), new Inv(s[0], s[1], (int) s[2], (int) s[3]));
        }

        Instant t1 = Instant.parse("2026-01-10T09:00:00Z");
        Instant t2 = Instant.parse("2026-01-11T10:30:00Z");
        Instant t3 = Instant.parse("2026-01-12T11:15:00Z");
        Instant t4 = Instant.parse("2026-01-13T14:00:00Z");
        Instant t5 = Instant.parse("2026-01-14T16:45:00Z");

        seedOrder(1, "TR-000001", 1, 2, "DRAFT", "alice", null, null, t1,
                List.of(new Item(1, 10, new BigDecimal("299.00")), new Item(2, 20, new BigDecimal("129.00"))));
        seedOrder(2, "TR-000002", 2, 3, "PENDING", "bob", null, null, t2,
                List.of(new Item(2, 10, new BigDecimal("129.00"))));
        seedOrder(3, "TR-000003", 1, 3, "APPROVED", "carol", "dave", null, t3,
                List.of(new Item(3, 5, new BigDecimal("1299.00"))));
        seedOrder(4, "TR-000004", 3, 1, "REJECTED", "bob", "alice", "预算未批", t4,
                List.of(new Item(5, 3, new BigDecimal("599.00"))));
        seedOrder(5, "TR-000005", 1, 2, "CANCELLED", "alice", null, null, t5,
                List.of(new Item(4, 5, new BigDecimal("399.00"))));
    }

    private void seedOrder(long id, String no, long from, long to, String status, String createdBy,
                           String approvedBy, String reason, Instant ts, List<Item> items) {
        Order o = new Order();
        o.id = id;
        o.orderNo = no;
        o.fromId = from;
        o.toId = to;
        o.status = status;
        o.createdBy = createdBy;
        o.approvedBy = approvedBy;
        o.rejectReason = reason;
        o.createdAt = ts;
        o.updatedAt = ts;
        o.version = 0;
        o.items = new ArrayList<>(items);
        orders.put(id, o);
    }

    // ------------------------------------------------------------------
    // Queries
    // ------------------------------------------------------------------

    public synchronized Map<String, Object> list(String statusParam, Long warehouseId, String keyword,
                                                 int page, int size) {
        if (page < 0) {
            throw new AltException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("page must be >= 0"));
        }
        if (size < 1 || size > 100) {
            throw new AltException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("size must be between 1 and 100"));
        }
        String status = parseStatus(statusParam);
        String kw = keyword == null ? "" : keyword.trim().toLowerCase(Locale.ROOT);

        List<Order> filtered = orders.values().stream()
                .filter(o -> status == null || o.status.equals(status))
                .filter(o -> warehouseId == null || o.fromId == warehouseId || o.toId == warehouseId)
                .filter(o -> kw.isEmpty()
                        || o.orderNo.toLowerCase(Locale.ROOT).contains(kw)
                        || o.createdBy.toLowerCase(Locale.ROOT).contains(kw))
                .sorted((a, b) -> Long.compare(b.id, a.id))
                .toList();

        long total = filtered.size();
        int totalPages = (int) Math.ceil(total / (double) size);
        List<Map<String, Object>> content = filtered.stream()
                .skip((long) page * size)
                .limit(size)
                .map(this::summary)
                .toList();

        Map<String, Object> res = new LinkedHashMap<>();
        res.put("content", content);
        res.put("page", page);
        res.put("size", size);
        res.put("totalElements", total);
        res.put("totalPages", totalPages);
        return res;
    }

    public synchronized Map<String, Object> get(long id) {
        return detail(requireOrder(id));
    }

    public synchronized Map<String, Object> dashboard() {
        Map<String, Object> counts = new LinkedHashMap<>();
        for (String s : List.of("DRAFT", "PENDING", "APPROVED", "REJECTED", "CANCELLED")) {
            counts.put(s, 0L);
        }
        for (Order o : orders.values()) {
            counts.put(o.status, ((Number) counts.get(o.status)).longValue() + 1);
        }
        long totalStock = inventory.values().stream().mapToLong(i -> i.quantity).sum();
        long low = inventory.values().stream().filter(i -> i.available() < lowStockThreshold).count();

        Map<String, Object> res = new LinkedHashMap<>();
        res.put("totalOrders", orders.size());
        res.put("countsByStatus", counts);
        res.put("totalStockQuantity", totalStock);
        res.put("lowStockThreshold", lowStockThreshold);
        res.put("lowStockCount", low);
        return res;
    }

    public synchronized Map<String, Object> inventory(Long warehouseId, boolean lowStockOnly) {
        if (warehouseId != null && !warehouses.containsKey(warehouseId)) {
            throw new AltException(HttpStatus.NOT_FOUND, "WAREHOUSE_NOT_FOUND",
                    "Warehouse not found: " + warehouseId, List.of("warehouseId=" + warehouseId));
        }
        List<Inv> rows = inventory.values().stream()
                .filter(i -> warehouseId == null || i.warehouseId == warehouseId)
                .sorted(Comparator.comparingLong((Inv i) -> i.warehouseId).thenComparingLong(i -> i.productId))
                .toList();
        List<Map<String, Object>> all = rows.stream().map(this::inventoryView).toList();
        long lowCount = all.stream().filter(m -> Boolean.TRUE.equals(m.get("lowStock"))).count();
        List<Map<String, Object>> filtered = lowStockOnly
                ? all.stream().filter(m -> Boolean.TRUE.equals(m.get("lowStock"))).toList()
                : all;

        Map<String, Object> res = new LinkedHashMap<>();
        res.put("items", filtered);
        res.put("total", filtered.size());
        res.put("lowStockThreshold", lowStockThreshold);
        res.put("lowStockCount", (int) lowCount);
        return res;
    }

    public synchronized List<Map<String, Object>> warehouses() {
        return warehouses.values().stream().map(w -> {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", w.id);
            m.put("code", w.code);
            m.put("name", w.name);
            m.put("location", w.location);
            return m;
        }).toList();
    }

    public synchronized List<Map<String, Object>> products() {
        return products.values().stream().map(p -> {
            Map<String, Object> m = new LinkedHashMap<>();
            m.put("id", p.id);
            m.put("sku", p.sku);
            m.put("name", p.name);
            m.put("unit", p.unit);
            m.put("unitPrice", p.unitPrice);
            return m;
        }).toList();
    }

    // ------------------------------------------------------------------
    // Commands
    // ------------------------------------------------------------------

    public synchronized Map<String, Object> create(CreateReq req) {
        if (req == null) {
            throw new AltException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR", "Request body is required", List.of());
        }
        Validated v = validate(req.fromWarehouseId(), req.toWarehouseId(), req.createdBy(), req.items(), null, false);
        Order o = new Order();
        o.id = ++sequence;
        o.orderNo = String.format("TR-%06d", o.id);
        o.fromId = v.from.id;
        o.toId = v.to.id;
        o.status = "DRAFT";
        o.createdBy = v.createdBy;
        o.createdAt = Instant.now();
        o.updatedAt = o.createdAt;
        o.version = 0;
        for (NItem n : v.items) {
            o.items.add(new Item(n.product.id, n.quantity, n.product.unitPrice));
        }
        orders.put(o.id, o);
        return detail(o);
    }

    public synchronized Map<String, Object> update(long id, UpdateReq req) {
        if (req == null) {
            throw new AltException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR", "Request body is required", List.of());
        }
        Validated v = validate(req.fromWarehouseId(), req.toWarehouseId(), req.createdBy(), req.items(),
                req.version(), true);
        Order o = requireOrder(id);
        if (!"DRAFT".equals(o.status)) {
            throw new AltException(HttpStatus.CONFLICT, "INVALID_STATUS_TRANSITION",
                    "Only DRAFT orders can be edited");
        }
        if (req.version() == null || req.version() != o.version) {
            throw new AltException(HttpStatus.CONFLICT, "VERSION_CONFLICT",
                    "Order was modified by another request", List.of("currentVersion=" + o.version));
        }
        o.fromId = v.from.id;
        o.toId = v.to.id;
        o.createdBy = v.createdBy;
        o.items = new ArrayList<>();
        for (NItem n : v.items) {
            o.items.add(new Item(n.product.id, n.quantity, n.product.unitPrice));
        }
        o.version++;
        o.updatedAt = Instant.now();
        return detail(o);
    }

    public synchronized Map<String, Object> submit(long id) {
        Order o = requireOrder(id);
        if (!"DRAFT".equals(o.status)) {
            throw new AltException(HttpStatus.CONFLICT, "INVALID_STATUS_TRANSITION",
                    "Only DRAFT orders can be submitted");
        }
        List<String> failures = new ArrayList<>();
        for (Item item : sortedItems(o)) {
            Inv inv = inventory.get(key(o.fromId, item.productId));
            int available = inv == null ? 0 : inv.available();
            if (available < item.quantity) {
                failures.add("productId=" + item.productId
                        + " warehouseId=" + o.fromId
                        + " available=" + available
                        + " required=" + item.quantity);
            }
        }
        if (!failures.isEmpty()) {
            throw new AltException(HttpStatus.CONFLICT, "INSUFFICIENT_STOCK",
                    "Insufficient available stock for transfer", failures);
        }
        for (Item item : sortedItems(o)) {
            inventory.get(key(o.fromId, item.productId)).reserved += item.quantity;
        }
        o.status = "PENDING";
        o.version++;
        o.updatedAt = Instant.now();
        return detail(o);
    }

    public synchronized Map<String, Object> approve(long id, ApproveReq req) {
        String approver = requireApprover(req == null ? null : req.approvedBy());
        Order o = requireOrder(id);
        if (!"PENDING".equals(o.status)) {
            throw new AltException(HttpStatus.CONFLICT, "INVALID_STATUS_TRANSITION",
                    "Only PENDING orders can be approved");
        }
        if (approver.equals(o.createdBy)) {
            throw new AltException(HttpStatus.FORBIDDEN, "SAME_APPROVER_NOT_ALLOWED",
                    "Approver must differ from the order creator", List.of("createdBy=" + o.createdBy));
        }
        List<String> failures = checkReservations(o);
        if (!failures.isEmpty()) {
            throw new AltException(HttpStatus.CONFLICT, "INVENTORY_INCONSISTENT",
                    "Inventory records are inconsistent with reservation", failures);
        }
        for (Item item : sortedItems(o)) {
            Inv src = inventory.get(key(o.fromId, item.productId));
            Inv dst = inventory.get(key(o.toId, item.productId));
            src.reserved -= item.quantity;
            src.quantity -= item.quantity;
            dst.quantity += item.quantity;
        }
        o.status = "APPROVED";
        o.approvedBy = approver;
        o.version++;
        o.updatedAt = Instant.now();
        return detail(o);
    }

    public synchronized Map<String, Object> reject(long id, RejectReq req) {
        String approver = requireApprover(req == null ? null : req.approvedBy());
        String reason = req == null || req.reason() == null ? "" : req.reason().trim();
        if (reason.isEmpty()) {
            throw new AltException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("reason is required"));
        }
        if (reason.length() > 500) {
            throw new AltException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("reason must be at most 500 characters"));
        }
        Order o = requireOrder(id);
        if (!"PENDING".equals(o.status)) {
            throw new AltException(HttpStatus.CONFLICT, "INVALID_STATUS_TRANSITION",
                    "Only PENDING orders can be rejected");
        }
        if (approver.equals(o.createdBy)) {
            throw new AltException(HttpStatus.FORBIDDEN, "SAME_APPROVER_NOT_ALLOWED",
                    "Approver must differ from the order creator", List.of("createdBy=" + o.createdBy));
        }
        List<String> failures = checkReservations(o);
        if (!failures.isEmpty()) {
            throw new AltException(HttpStatus.CONFLICT, "INVENTORY_INCONSISTENT",
                    "Inventory records are inconsistent with reservation", failures);
        }
        for (Item item : sortedItems(o)) {
            inventory.get(key(o.fromId, item.productId)).reserved -= item.quantity;
        }
        o.status = "REJECTED";
        o.approvedBy = approver;
        o.rejectReason = reason;
        o.version++;
        o.updatedAt = Instant.now();
        return detail(o);
    }

    public synchronized Map<String, Object> cancel(long id) {
        Order o = requireOrder(id);
        if ("PENDING".equals(o.status)) {
            List<String> failures = checkReservations(o);
            if (!failures.isEmpty()) {
                throw new AltException(HttpStatus.CONFLICT, "INVENTORY_INCONSISTENT",
                        "Inventory records are inconsistent with reservation", failures);
            }
            for (Item item : sortedItems(o)) {
                inventory.get(key(o.fromId, item.productId)).reserved -= item.quantity;
            }
        } else if (!"DRAFT".equals(o.status)) {
            throw new AltException(HttpStatus.CONFLICT, "INVALID_STATUS_TRANSITION",
                    "Only DRAFT or PENDING orders can be cancelled");
        }
        o.status = "CANCELLED";
        o.version++;
        o.updatedAt = Instant.now();
        return detail(o);
    }

    // ------------------------------------------------------------------
    // Helpers
    // ------------------------------------------------------------------

    private record NItem(Product product, int quantity) {
    }

    private record Validated(Warehouse from, Warehouse to, String createdBy, List<NItem> items) {
    }

    private Validated validate(Long fromId, Long toId, String createdBy, List<ItemReq> items,
                               Long version, boolean requireVersion) {
        if (fromId != null && toId != null && fromId.equals(toId)) {
            throw new AltException(HttpStatus.BAD_REQUEST, "SAME_WAREHOUSE",
                    "Source and destination warehouse must differ",
                    List.of("fromWarehouseId=" + fromId + ", toWarehouseId=" + toId));
        }
        List<String> errors = new ArrayList<>();
        if (fromId == null) errors.add("fromWarehouseId is required");
        if (toId == null) errors.add("toWarehouseId is required");
        if (createdBy == null || createdBy.trim().isEmpty()) {
            errors.add("createdBy is required");
        } else if (createdBy.trim().length() > 64) {
            errors.add("createdBy must be at most 64 characters");
        }
        if (requireVersion && version == null) errors.add("version is required");
        if (items == null || items.isEmpty()) {
            errors.add("items must not be empty");
        } else if (items.size() > 50) {
            errors.add("items must contain at most 50 entries");
        } else {
            Set<Long> seen = new HashSet<>();
            for (int i = 0; i < items.size(); i++) {
                ItemReq item = items.get(i);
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
            throw new AltException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", errors);
        }
        Warehouse from = warehouses.get(fromId);
        if (from == null) {
            throw new AltException(HttpStatus.NOT_FOUND, "WAREHOUSE_NOT_FOUND",
                    "Warehouse not found: " + fromId, List.of("fromWarehouseId=" + fromId));
        }
        Warehouse to = warehouses.get(toId);
        if (to == null) {
            throw new AltException(HttpStatus.NOT_FOUND, "WAREHOUSE_NOT_FOUND",
                    "Warehouse not found: " + toId, List.of("toWarehouseId=" + toId));
        }
        List<String> missing = new ArrayList<>();
        Set<Long> checked = new HashSet<>();
        for (ItemReq item : items) {
            if (checked.add(item.productId()) && !products.containsKey(item.productId())) {
                missing.add("productId=" + item.productId());
            }
        }
        if (!missing.isEmpty()) {
            throw new AltException(HttpStatus.NOT_FOUND, "PRODUCT_NOT_FOUND", "Product not found", missing);
        }
        List<NItem> normalized = items.stream()
                .map(i -> new NItem(products.get(i.productId()), i.quantity()))
                .toList();
        return new Validated(from, to, createdBy.trim(), normalized);
    }

    private String requireApprover(String approvedBy) {
        if (approvedBy == null || approvedBy.trim().isEmpty()) {
            throw new AltException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("approvedBy is required"));
        }
        if (approvedBy.trim().length() > 64) {
            throw new AltException(HttpStatus.BAD_REQUEST, "VALIDATION_ERROR",
                    "Request validation failed", List.of("approvedBy must be at most 64 characters"));
        }
        return approvedBy.trim();
    }

    private String parseStatus(String raw) {
        if (raw == null || raw.trim().isEmpty()) {
            return null;
        }
        String s = raw.trim().toUpperCase(Locale.ROOT);
        if (!List.of("DRAFT", "PENDING", "APPROVED", "REJECTED", "CANCELLED").contains(s)) {
            throw new AltException(HttpStatus.BAD_REQUEST, "INVALID_STATUS",
                    "Invalid status: " + raw,
                    List.of("Allowed values: DRAFT, PENDING, APPROVED, REJECTED, CANCELLED"));
        }
        return s;
    }

    private Order requireOrder(long id) {
        Order o = orders.get(id);
        if (o == null) {
            throw new AltException(HttpStatus.NOT_FOUND, "ORDER_NOT_FOUND",
                    "Transfer order not found: " + id, List.of("orderId=" + id));
        }
        return o;
    }

    private List<String> checkReservations(Order o) {
        List<String> failures = new ArrayList<>();
        for (Item item : sortedItems(o)) {
            Inv src = inventory.get(key(o.fromId, item.productId));
            Inv dst = inventory.get(key(o.toId, item.productId));
            if (src == null || src.reserved < item.quantity) {
                failures.add("missing reservation: productId=" + item.productId + " warehouseId=" + o.fromId);
            }
            if (dst == null) {
                failures.add("missing destination inventory: productId=" + item.productId
                        + " warehouseId=" + o.toId);
            }
        }
        return failures;
    }

    private List<Item> sortedItems(Order o) {
        return o.items.stream().sorted(Comparator.comparingLong(i -> i.productId)).toList();
    }

    private Map<String, Object> warehouseRef(long id) {
        Warehouse w = warehouses.get(id);
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", id);
        m.put("code", w == null ? null : w.code);
        m.put("name", w == null ? null : w.name);
        return m;
    }

    private int totalQuantity(Order o) {
        return o.items.stream().mapToInt(i -> i.quantity).sum();
    }

    private Map<String, Object> summary(Order o) {
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("id", o.id);
        m.put("orderNo", o.orderNo);
        m.put("status", o.status);
        m.put("fromWarehouse", warehouseRef(o.fromId));
        m.put("toWarehouse", warehouseRef(o.toId));
        m.put("itemCount", o.items.size());
        m.put("totalQuantity", totalQuantity(o));
        m.put("createdBy", o.createdBy);
        m.put("approvedBy", o.approvedBy);
        m.put("rejectReason", o.rejectReason);
        m.put("createdAt", o.createdAt);
        m.put("updatedAt", o.updatedAt);
        m.put("version", o.version);
        return m;
    }

    private Map<String, Object> detail(Order o) {
        Map<String, Object> m = summary(o);
        List<Map<String, Object>> items = sortedItems(o).stream().map(i -> {
            Product p = products.get(i.productId);
            Map<String, Object> im = new LinkedHashMap<>();
            im.put("productId", i.productId);
            im.put("sku", p == null ? null : p.sku);
            im.put("productName", p == null ? null : p.name);
            im.put("unit", p == null ? null : p.unit);
            im.put("unitPrice", i.unitPrice);
            im.put("quantity", i.quantity);
            return im;
        }).toList();
        m.put("items", items);
        m.put("itemCount", items.size());
        return m;
    }

    private Map<String, Object> inventoryView(Inv i) {
        Warehouse w = warehouses.get(i.warehouseId);
        Product p = products.get(i.productId);
        int available = i.available();
        Map<String, Object> m = new LinkedHashMap<>();
        m.put("warehouseId", i.warehouseId);
        m.put("warehouseCode", w == null ? null : w.code);
        m.put("warehouseName", w == null ? null : w.name);
        m.put("productId", i.productId);
        m.put("sku", p == null ? null : p.sku);
        m.put("productName", p == null ? null : p.name);
        m.put("unit", p == null ? null : p.unit);
        m.put("quantity", i.quantity);
        m.put("reserved", i.reserved);
        m.put("available", available);
        m.put("lowStock", available < lowStockThreshold);
        return m;
    }
}
