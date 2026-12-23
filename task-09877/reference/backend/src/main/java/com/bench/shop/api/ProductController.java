package com.bench.shop.api;

import com.bench.shop.domain.Order;
import com.bench.shop.domain.Product;
import com.bench.shop.dto.CreateOrderRequest;
import com.bench.shop.service.ProductService;
import jakarta.validation.Valid;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class ProductController {
    private final ProductService productService;

    public ProductController(ProductService productService) {
        this.productService = productService;
    }

    @GetMapping("/products")
    public List<Product> listProducts() {
        return productService.listProducts();
    }

    @GetMapping("/orders")
    public List<Order> listOrders() {
        return productService.listOrders();
    }

    @GetMapping("/orders/{orderNo}")
    public ResponseEntity<?> getOrder(@PathVariable String orderNo) {
        Order order = productService.getOrder(orderNo);
        if (order == null) {
            return ResponseEntity.status(HttpStatus.NOT_FOUND)
                    .body(Map.of("error", "not_found", "message", "order not found"));
        }
        return ResponseEntity.ok(order);
    }

    @PostMapping("/orders")
    public ResponseEntity<Order> createOrder(@Valid @RequestBody CreateOrderRequest request) {
        Order created = productService.createOrder(request);
        return ResponseEntity.status(HttpStatus.CREATED).body(created);
    }
}
