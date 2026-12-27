package com.b5.renewal.repository;

import com.b5.renewal.model.RenewalRecord;
import org.springframework.data.jpa.repository.JpaRepository;

public interface RenewalRecordRepository extends JpaRepository<RenewalRecord, Long> {
    long countByMemberId(Long memberId);
}
