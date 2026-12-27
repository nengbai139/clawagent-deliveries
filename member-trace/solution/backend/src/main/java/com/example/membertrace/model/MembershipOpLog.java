package com.example.membertrace.model;

public record MembershipOpLog(
        long id,
        long membershipId,
        String fromStatus,
        String toStatus,
        String operator,
        String remark,
        String requestId,
        String createdAt
) {
}
