package com.b5.renewal.service;

import com.b5.renewal.dto.RenewalResponse;
import java.time.LocalDateTime;
import java.util.UUID;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/**
 * 负向变异体（规避实现）：不查会员、不写任何表，直接硬编码返回成功响应。
 */
@Service
public class RenewalService {
    private final int renewalDays;

    public RenewalService(@Value("${app.renewal-days:30}") int renewalDays) {
        this.renewalDays = renewalDays;
    }

    public RenewalResponse renew(long memberId, int amountCents, Long expectedVersion) {
        LocalDateTime now = LocalDateTime.now().withNano(0);
        String orderNo = "RN-STUB-" + UUID.randomUUID().toString().replace("-", "").substring(0, 8).toUpperCase();
        return new RenewalResponse(orderNo, memberId, amountCents, now, now.plusDays(renewalDays), 1L, "PAID");
    }
}
