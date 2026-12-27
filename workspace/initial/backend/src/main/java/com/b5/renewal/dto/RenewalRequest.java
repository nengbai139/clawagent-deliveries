package com.b5.renewal.dto;

public record RenewalRequest(Long memberId, Integer amountCents, Long expectedVersion) {
}
