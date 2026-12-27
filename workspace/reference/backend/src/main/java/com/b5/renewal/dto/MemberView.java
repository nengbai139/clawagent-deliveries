package com.b5.renewal.dto;

import java.time.LocalDateTime;

public record MemberView(
        Long id,
        String name,
        String status,
        LocalDateTime expiresAt,
        Long version,
        long orderCount,
        long renewalCount) {
}
