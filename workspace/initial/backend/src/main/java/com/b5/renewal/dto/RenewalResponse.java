package com.b5.renewal.dto;

import java.time.LocalDateTime;

public record RenewalResponse(
        String orderNo,
        Long memberId,
        Integer amountCents,
        LocalDateTime expiresAtBefore,
        LocalDateTime expiresAtAfter,
        Long memberVersion,
        String status) {
}
