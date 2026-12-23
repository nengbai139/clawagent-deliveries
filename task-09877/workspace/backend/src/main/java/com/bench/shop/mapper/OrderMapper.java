package com.bench.shop.mapper;

import com.bench.shop.domain.Order;
import org.apache.ibatis.annotations.Param;

import java.util.List;

public interface OrderMapper {
    List<Order> findAll();

    Order findByOrderNo(@Param("orderNo") String orderNo);

    int insert(Order order);
}
