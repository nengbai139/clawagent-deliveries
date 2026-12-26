package com.example.transfer.repo;

import com.example.transfer.domain.Inventory;
import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;

public interface InventoryRepository extends JpaRepository<Inventory, Long> {

    Optional<Inventory> findByWarehouseIdAndProductId(Long warehouseId, Long productId);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select i from Inventory i where i.warehouseId = :warehouseId and i.productId = :productId")
    Optional<Inventory> findForUpdate(@Param("warehouseId") Long warehouseId,
                                      @Param("productId") Long productId);

    List<Inventory> findAllByOrderByWarehouseIdAscProductIdAsc();

    List<Inventory> findByWarehouseIdOrderByProductIdAsc(Long warehouseId);
}
