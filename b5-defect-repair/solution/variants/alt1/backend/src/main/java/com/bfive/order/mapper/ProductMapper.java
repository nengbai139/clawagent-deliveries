package com.bfive.order.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.bfive.order.entity.Product;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;
import org.apache.ibatis.annotations.Update;

@Mapper
public interface ProductMapper extends BaseMapper<Product> {

    @Update("UPDATE products SET stock = #{stock}, updated_at = CURRENT_TIMESTAMP WHERE id = #{id}")
    int setStock(@Param("id") Long id, @Param("stock") int stock);

    /**
     * 悲观锁：事务内锁定商品行，读到的是最新已提交库存。
     */
    @Select("SELECT * FROM products WHERE id = #{id} FOR UPDATE")
    Product selectByIdForUpdate(@Param("id") Long id);
}
