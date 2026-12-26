package com.example.membertrace.dto;

/**
 * 状态流转结果。idempotent=true 表示相同 requestId 重放，本次未新增审计日志。
 */
public record TransitionResult(
        long membershipId,
        String memberNo,
        String status,
        String fromStatus,
        String toStatus,
        long logId,
        boolean idempotent
) {
}
