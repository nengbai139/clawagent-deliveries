package com.example.membertrace.model;

public record MembershipRecord(
        long id,
        String memberNo,
        String memberName,
        String level,
        String status,
        String createdAt,
        String updatedAt
) {
}
