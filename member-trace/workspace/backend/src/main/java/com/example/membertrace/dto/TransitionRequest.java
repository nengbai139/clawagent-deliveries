package com.example.membertrace.dto;

/**
 * 状态流转请求。
 *
 * membershipId 会籍主键；fromStatus/toStatus 状态枚举；operator 操作人；
 * remark 可选备注（<=255）；requestId 幂等键（按 membership_id + request_id 唯一）。
 */
public record TransitionRequest(
        Long membershipId,
        String fromStatus,
        String toStatus,
        String operator,
        String remark,
        String requestId
) {
}
