package com.example.transfer.repo;

import com.example.transfer.domain.OrderStatus;
import com.example.transfer.domain.TransferOrder;
import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;

public interface TransferOrderRepository extends JpaRepository<TransferOrder, Long>,
        JpaSpecificationExecutor<TransferOrder> {

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select o from TransferOrder o where o.id = :id")
    Optional<TransferOrder> findByIdForUpdate(@Param("id") Long id);

    @Query("select o.status, count(o) from TransferOrder o group by o.status")
    List<Object[]> countGroupByStatus();

    long countByStatus(OrderStatus status);
}
