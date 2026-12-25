package com.bfive.order.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.bfive.order.entity.Product;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Update;

@Mapper
public interface ProductMapper extends BaseMapper<Product> {

    /**
     * 条件扣减：只有库存足够时才更新，affected rows 为 0 表示库存不足或商品不存在。
     */
    @Update("UPDATE products SET stock = stock - #{quantity}, updated_at = CURRENT_TIMESTAMP "
            + "WHERE id = #{id} AND stock >= #{quantity}")
    int deductStock(@Param("id") Long id, @Param("quantity") int quantity);
}
