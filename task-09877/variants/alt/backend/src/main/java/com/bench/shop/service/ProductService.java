package com.bench.shop.service;

import com.bench.shop.api.InsufficientStockException;
import com.bench.shop.domain.Order;
import com.bench.shop.domain.OrderItem;
import com.bench.shop.domain.Product;
import com.bench.shop.dto.CreateOrderItemRequest;
import com.bench.shop.dto.CreateOrderRequest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.support.GeneratedKeyHolder;
import org.springframework.jdbc.support.KeyHolder;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.sql.PreparedStatement;
import java.sql.Timestamp;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.function.Function;
import java.util.stream.Collectors;

/** 另一套正确实现：不用 MyBatis XML，直接 JdbcTemplate 访问公开表结构，契约与参考解一致。 */
@Service
public class ProductService {
    private final JdbcTemplate jdbc;

    public ProductService(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    private static Product mapProduct(java.sql.ResultSet rs, int rowNum) throws java.sql.SQLException {
        Product p = new Product();
        p.setId(rs.getLong("id"));
        p.setSku(rs.getString("sku"));
        p.setName(rs.getString("name"));
        p.setPriceCents(rs.getInt("price_cents"));
        p.setStock(rs.getInt("stock"));
        p.setActive(rs.getBoolean("active"));
        return p;
    }

    private static Order mapOrder(java.sql.ResultSet rs, int rowNum) throws java.sql.SQLException {
        Order o = new Order();
        o.setId(rs.getLong("id"));
        o.setOrderNo(rs.getString("order_no"));
        o.setCustomerName(rs.getString("customer_name"));
        o.setCustomerPhone(rs.getString("customer_phone"));
        o.setTotalCents(rs.getInt("total_cents"));
        o.setStatus(rs.getString("status"));
        Timestamp ts = rs.getTimestamp("created_at");
        o.setCreatedAt(ts == null ? null : ts.toLocalDateTime());
        return o;
    }

    private static OrderItem mapItem(java.sql.ResultSet rs, int rowNum) throws java.sql.SQLException {
        OrderItem it = new OrderItem();
        it.setId(rs.getLong("id"));
        it.setOrderId(rs.getLong("order_id"));
        it.setProductId(rs.getLong("product_id"));
        it.setProductName(rs.getString("product_name"));
        it.setUnitPriceCents(rs.getInt("unit_price_cents"));
        it.setQuantity(rs.getInt("quantity"));
        it.setLineTotalCents(rs.getInt("line_total_cents"));
        return it;
    }

    public List<Product> listProducts() {
        return jdbc.query(
                "SELECT id, sku, name, price_cents, stock, active FROM products WHERE active = TRUE ORDER BY id ASC",
                ProductService::mapProduct);
    }

    public List<Order> listOrders() {
        List<Order> orders = jdbc.query(
                "SELECT id, order_no, customer_name, customer_phone, total_cents, status, created_at "
                        + "FROM orders ORDER BY id ASC",
                ProductService::mapOrder);
        Map<Long, Order> byId = orders.stream().collect(Collectors.toMap(Order::getId, Function.identity()));
        List<OrderItem> items = jdbc.query(
                "SELECT id, order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents "
                        + "FROM order_items ORDER BY order_id ASC, id ASC",
                ProductService::mapItem);
        for (OrderItem item : items) {
            Order owner = byId.get(item.getOrderId());
            if (owner != null) {
                owner.getItems().add(item);
            }
        }
        return orders;
    }

    public Order getOrder(String orderNo) {
        List<Order> orders = jdbc.query(
                "SELECT id, order_no, customer_name, customer_phone, total_cents, status, created_at "
                        + "FROM orders WHERE order_no = ?",
                ProductService::mapOrder, orderNo);
        if (orders.isEmpty()) {
            return null;
        }
        Order order = orders.get(0);
        List<OrderItem> items = jdbc.query(
                "SELECT id, order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents "
                        + "FROM order_items WHERE order_id = ? ORDER BY id ASC",
                ProductService::mapItem, order.getId());
        order.setItems(items);
        return order;
    }

    @Transactional
    public Order createOrder(CreateOrderRequest req) {
        List<CreateOrderItemRequest> reqItems = req.getItems();
        if (reqItems == null || reqItems.isEmpty()) {
            throw new IllegalArgumentException("items must not be empty");
        }
        Set<Long> seen = new HashSet<>();
        for (CreateOrderItemRequest item : reqItems) {
            if (item.getProductId() == null) {
                throw new IllegalArgumentException("productId is required");
            }
            if (!seen.add(item.getProductId())) {
                throw new IllegalArgumentException("duplicate productId: " + item.getProductId());
            }
        }

        List<OrderItem> items = new ArrayList<>();
        int totalCents = 0;
        for (CreateOrderItemRequest reqItem : reqItems) {
            List<Product> found = jdbc.query(
                    "SELECT id, sku, name, price_cents, stock, active FROM products WHERE id = ?",
                    ProductService::mapProduct, reqItem.getProductId());
            if (found.isEmpty() || !Boolean.TRUE.equals(found.get(0).getActive())) {
                throw new IllegalArgumentException("product not found or inactive: " + reqItem.getProductId());
            }
            Product product = found.get(0);
            int qty = reqItem.getQuantity();
            int updated = jdbc.update(
                    "UPDATE products SET stock = stock - ? WHERE id = ? AND active = TRUE AND stock >= ?",
                    qty, product.getId(), qty);
            if (updated == 0) {
                throw new InsufficientStockException("insufficient stock for product: " + product.getId());
            }
            int lineTotal = product.getPriceCents() * qty;
            OrderItem item = new OrderItem();
            item.setProductId(product.getId());
            item.setProductName(product.getName());
            item.setUnitPriceCents(product.getPriceCents());
            item.setQuantity(qty);
            item.setLineTotalCents(lineTotal);
            items.add(item);
            totalCents += lineTotal;
        }

        String orderNo = "SO-" + LocalDate.now().format(DateTimeFormatter.BASIC_ISO_DATE) + "-"
                + UUID.randomUUID().toString().replace("-", "").substring(0, 8).toUpperCase();
        String customerName = req.getCustomerName().trim();
        String customerPhone = req.getCustomerPhone().trim();
        final int finalTotalCents = totalCents;
        KeyHolder keyHolder = new GeneratedKeyHolder();
        jdbc.update(con -> {
            PreparedStatement ps = con.prepareStatement(
                    "INSERT INTO orders (order_no, customer_name, customer_phone, total_cents, status, created_at) "
                            + "VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)",
                    new String[]{"id"});
            ps.setString(1, orderNo);
            ps.setString(2, customerName);
            ps.setString(3, customerPhone);
            ps.setInt(4, finalTotalCents);
            ps.setString(5, "PENDING");
            return ps;
        }, keyHolder);
        Number key = keyHolder.getKey();
        if (key == null) {
            throw new IllegalStateException("failed to obtain generated order id");
        }
        long orderId = key.longValue();
        for (OrderItem item : items) {
            jdbc.update(
                    "INSERT INTO order_items (order_id, product_id, product_name, unit_price_cents, quantity, line_total_cents) "
                            + "VALUES (?, ?, ?, ?, ?, ?)",
                    orderId, item.getProductId(), item.getProductName(),
                    item.getUnitPriceCents(), item.getQuantity(), item.getLineTotalCents());
        }
        return getOrder(orderNo);
    }
}
