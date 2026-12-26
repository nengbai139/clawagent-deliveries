package com.example.transfer.seed;

import com.example.transfer.domain.*;
import com.example.transfer.repo.InventoryRepository;
import com.example.transfer.repo.ProductRepository;
import com.example.transfer.repo.TransferOrderRepository;
import com.example.transfer.repo.WarehouseRepository;
import org.springframework.boot.CommandLineRunner;
import org.springframework.stereotype.Component;
import org.springframework.transaction.annotation.Transactional;

import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;

/**
 * Deterministic seed data (fictional). Runs on every startup against the H2 in-memory database.
 */
@Component
public class SeedDataRunner implements CommandLineRunner {

    private final WarehouseRepository warehouses;
    private final ProductRepository products;
    private final InventoryRepository inventories;
    private final TransferOrderRepository orders;

    public SeedDataRunner(WarehouseRepository warehouses,
                          ProductRepository products,
                          InventoryRepository inventories,
                          TransferOrderRepository orders) {
        this.warehouses = warehouses;
        this.products = products;
        this.inventories = inventories;
        this.orders = orders;
    }

    @Override
    @Transactional
    public void run(String... args) {
        if (warehouses.count() > 0) {
            return;
        }

        Warehouse sh = warehouses.save(new Warehouse(null, "WH-SH", "上海中心仓", "上海市青浦区"));
        Warehouse bj = warehouses.save(new Warehouse(null, "WH-BJ", "北京仓库", "北京市通州区"));
        Warehouse gz = warehouses.save(new Warehouse(null, "WH-GZ", "广州仓库", "广州市白云区"));

        Product p1 = products.save(new Product(null, "SKU-1001", "机械键盘", "把", new BigDecimal("299.00")));
        Product p2 = products.save(new Product(null, "SKU-1002", "无线鼠标", "个", new BigDecimal("129.00")));
        Product p3 = products.save(new Product(null, "SKU-1003", "27寸显示器", "台", new BigDecimal("1299.00")));
        Product p4 = products.save(new Product(null, "SKU-1004", "Type-C 扩展坞", "个", new BigDecimal("399.00")));
        Product p5 = products.save(new Product(null, "SKU-1005", "移动硬盘", "块", new BigDecimal("599.00")));

        // 初始库存（含 0002 待审批单在 WH-BJ/SKU-1002 上预占的 10）
        Object[][] stock = {
                // {warehouse, product, quantity, reserved}
                {sh, p1, 120, 0}, {sh, p2, 300, 0}, {sh, p3, 40, 0}, {sh, p4, 80, 0}, {sh, p5, 60, 0},
                {bj, p1, 50, 0}, {bj, p2, 20, 10}, {bj, p3, 15, 0}, {bj, p4, 0, 0}, {bj, p5, 120, 0},
                {gz, p1, 10, 0}, {gz, p2, 45, 0}, {gz, p3, 25, 0}, {gz, p4, 60, 0}, {gz, p5, 10, 0}
        };
        for (Object[] row : stock) {
            inventories.save(new Inventory(((Warehouse) row[0]).getId(), ((Product) row[1]).getId(),
                    (Integer) row[2], (Integer) row[3]));
        }

        orders.save(order("TR-000001", sh.getId(), bj.getId(), OrderStatus.DRAFT, "alice", null, null,
                "2026-01-10T09:00:00Z",
                List.of(new TransferOrderItem(p1.getId(), 10, p1.getUnitPrice()),
                        new TransferOrderItem(p2.getId(), 20, p2.getUnitPrice()))));
        orders.save(order("TR-000002", bj.getId(), gz.getId(), OrderStatus.PENDING, "bob", null, null,
                "2026-01-11T10:30:00Z",
                List.of(new TransferOrderItem(p2.getId(), 10, p2.getUnitPrice()))));
        orders.save(order("TR-000003", sh.getId(), gz.getId(), OrderStatus.APPROVED, "carol", "dave", null,
                "2026-01-12T11:15:00Z",
                List.of(new TransferOrderItem(p3.getId(), 5, p3.getUnitPrice()))));
        orders.save(order("TR-000004", gz.getId(), sh.getId(), OrderStatus.REJECTED, "bob", "alice", "预算未批",
                "2026-01-13T14:00:00Z",
                List.of(new TransferOrderItem(p5.getId(), 3, p5.getUnitPrice()))));
        orders.save(order("TR-000005", sh.getId(), bj.getId(), OrderStatus.CANCELLED, "alice", null, null,
                "2026-01-14T16:45:00Z",
                List.of(new TransferOrderItem(p4.getId(), 5, p4.getUnitPrice()))));
    }

    private TransferOrder order(String orderNo, Long from, Long to, OrderStatus status,
                                String createdBy, String approvedBy, String reason,
                                String createdAt, List<TransferOrderItem> items) {
        Instant created = Instant.parse(createdAt);
        TransferOrder o = new TransferOrder();
        o.setOrderNo(orderNo);
        o.setFromWarehouseId(from);
        o.setToWarehouseId(to);
        o.setStatus(status);
        o.setCreatedBy(createdBy);
        o.setApprovedBy(approvedBy);
        o.setRejectReason(reason);
        o.setCreatedAt(created);
        o.setUpdatedAt(created);
        for (TransferOrderItem item : items) {
            o.addItem(item);
        }
        return o;
    }
}
