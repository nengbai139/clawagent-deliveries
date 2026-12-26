package com.example.transfer.repo;

import com.example.transfer.domain.OrderStatus;
import com.example.transfer.domain.TransferOrder;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;
import org.springframework.data.jpa.repository.Query;

import java.util.List;

public interface TransferOrderRepository extends JpaRepository<TransferOrder, Long>,
        JpaSpecificationExecutor<TransferOrder> {

    @Query("select o.status, count(o) from TransferOrder o group by o.status")
    List<Object[]> countGroupByStatus();

    long countByStatus(OrderStatus status);
}
