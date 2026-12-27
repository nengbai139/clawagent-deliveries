package com.b5.renewal.dto;

import java.time.LocalDateTime;

public record RenewalOrderView(
        String orderNo,
        Integer amountCents,
        LocalDateTime expiresAtBefore,
        LocalDateTime expiresAtAfter,
        LocalDateTime createdAt) {
}
