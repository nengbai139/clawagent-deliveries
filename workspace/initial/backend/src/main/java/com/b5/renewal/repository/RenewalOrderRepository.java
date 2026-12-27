package com.b5.renewal.repository;

import com.b5.renewal.model.RenewalOrder;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface RenewalOrderRepository extends JpaRepository<RenewalOrder, Long> {
    List<RenewalOrder> findByMemberIdOrderByIdAsc(Long memberId);

    long countByMemberId(Long memberId);
}
