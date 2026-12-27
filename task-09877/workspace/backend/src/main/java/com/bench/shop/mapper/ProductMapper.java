package com.bench.shop.mapper;

import com.bench.shop.domain.Product;
import org.apache.ibatis.annotations.Param;

import java.util.List;

public interface ProductMapper {
    List<Product> findAll();

    Product findById(@Param("id") long id);

    int decrementStock(@Param("id") long id, @Param("quantity") int quantity);
}
