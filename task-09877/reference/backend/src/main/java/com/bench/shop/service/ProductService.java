package com.bench.shop.service;

import com.bench.shop.api.InsufficientStockException;
import com.bench.shop.domain.Order;
import com.bench.shop.domain.OrderItem;
import com.bench.shop.domain.Product;
import com.bench.shop.dto.CreateOrderItemRequest;
import com.bench.shop.dto.CreateOrderRequest;
import com.bench.shop.mapper.OrderMapper;
import com.bench.shop.mapper.ProductMapper;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;

@Service
public class ProductService {
    private final ProductMapper productMapper;
    private final OrderMapper orderMapper;

    public ProductService(ProductMapper productMapper, OrderMapper orderMapper) {
        this.productMapper = productMapper;
        this.orderMapper = orderMapper;
    }

    public List<Product> listProducts() {
        return productMapper.findActive();
    }

    public List<Order> listOrders() {
        return orderMapper.findAll();
    }

    public Order getOrder(String orderNo) {
        return orderMapper.findByOrderNo(orderNo);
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

        String customerName = req.getCustomerName().trim();
        String customerPhone = req.getCustomerPhone().trim();

        List<OrderItem> items = new ArrayList<>();
        int totalCents = 0;
        for (CreateOrderItemRequest reqItem : reqItems) {
            Product product = productMapper.findById(reqItem.getProductId());
            if (product == null || !Boolean.TRUE.equals(product.getActive())) {
                throw new IllegalArgumentException("product not found or inactive: " + reqItem.getProductId());
            }
            int quantity = reqItem.getQuantity();
            if (productMapper.decrementStockIfEnough(product.getId(), quantity) == 0) {
                throw new InsufficientStockException("insufficient stock for product: " + product.getId());
            }
            int lineTotal = Math.multiplyExact(product.getPriceCents(), quantity);
            OrderItem item = new OrderItem();
            item.setProductId(product.getId());
            item.setProductName(product.getName());
            item.setUnitPriceCents(product.getPriceCents());
            item.setQuantity(quantity);
            item.setLineTotalCents(lineTotal);
            items.add(item);
            totalCents = Math.addExact(totalCents, lineTotal);
        }

        Order order = new Order();
        order.setOrderNo(generateOrderNo());
        order.setCustomerName(customerName);
        order.setCustomerPhone(customerPhone);
        order.setTotalCents(totalCents);
        order.setStatus("PENDING");
        orderMapper.insertOrder(order);

        for (OrderItem item : items) {
            item.setOrderId(order.getId());
            orderMapper.insertOrderItem(item);
        }
        return orderMapper.findByOrderNo(order.getOrderNo());
    }

    private String generateOrderNo() {
        String date = LocalDate.now().format(DateTimeFormatter.BASIC_ISO_DATE);
        String suffix = UUID.randomUUID().toString().replace("-", "").substring(0, 8).toUpperCase();
        return "SO-" + date + "-" + suffix;
    }
}
