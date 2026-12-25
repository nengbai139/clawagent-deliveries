package com.bfive.order.controller;

import com.baomidou.mybatisplus.core.conditions.query.QueryWrapper;
import com.bfive.order.entity.Product;
import com.bfive.order.mapper.ProductMapper;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

@RestController
@RequestMapping("/api")
public class ProductController {

    private final ProductMapper productMapper;

    public ProductController(ProductMapper productMapper) {
        this.productMapper = productMapper;
    }

    @GetMapping("/products")
    public Map<String, Object> list() {
        List<Product> products = productMapper.selectList(new QueryWrapper<Product>().orderByAsc("id"));
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("items", products);
        return body;
    }

    @GetMapping("/products/{id}")
    public ResponseEntity<Map<String, Object>> detail(@PathVariable("id") Long id) {
        Product product = productMapper.selectById(id);
        if (product == null) {
            Map<String, Object> error = new LinkedHashMap<>();
            error.put("code", "product_not_found");
            error.put("message", "商品不存在: id=" + id);
            return ResponseEntity.status(404).body(error);
        }
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("id", product.getId());
        body.put("sku", product.getSku());
        body.put("name", product.getName());
        body.put("priceCents", product.getPriceCents());
        body.put("stock", product.getStock());
        body.put("updatedAt", product.getUpdatedAt());
        return ResponseEntity.ok(body);
    }
}
