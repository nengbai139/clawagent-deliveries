package com.bench.shop.mapper;

import com.bench.shop.domain.Product;
import org.apache.ibatis.annotations.Param;

import java.util.List;

public interface ProductMapper {
    List<Product> findActive();

    Product findById(@Param("id") long id);

    /** 条件扣减库存：只有 active 且库存足够才更新，返回受影响行数（0 表示库存不足/商品不可售）。 */
    int decrementStockIfEnough(@Param("id") long id, @Param("quantity") int quantity);
}
