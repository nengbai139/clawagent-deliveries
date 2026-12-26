package com.example.transfer.repo;

import com.example.transfer.domain.Inventory;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;

public interface InventoryRepository extends JpaRepository<Inventory, Long> {

    Optional<Inventory> findByWarehouseIdAndProductId(Long warehouseId, Long productId);

    List<Inventory> findAllByOrderByWarehouseIdAscProductIdAsc();

    List<Inventory> findByWarehouseIdOrderByProductIdAsc(Long warehouseId);
}
