package com.example.ecomsec.model;

public record OrderView(
        String orderId,
        String buyerId,
        long orderAmountCents,
        String status,
        String phone) {
}
