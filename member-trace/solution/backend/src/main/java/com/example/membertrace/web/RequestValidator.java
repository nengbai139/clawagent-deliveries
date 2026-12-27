package com.example.membertrace.web;

import com.example.membertrace.dto.TransitionRequest;
import com.example.membertrace.service.TransitionRules;

/**
 * 入参校验：字段非空、长度上限、状态枚举合法。
 */
public final class RequestValidator {

    private RequestValidator() {
    }

    public static void validateTransition(TransitionRequest request) {
        if (request == null) {
            throw new ApiException(400, "validation_error", "请求体不能为空");
        }
        if (request.membershipId() == null || request.membershipId() <= 0) {
            throw new ApiException(400, "validation_error", "membershipId 必须为正整数");
        }
        requireText(request.fromStatus(), "fromStatus", 16);
        requireText(request.toStatus(), "toStatus", 16);
        requireText(request.operator(), "operator", 64);
        requireText(request.requestId(), "requestId", 64);
        if (!TransitionRules.isStatus(request.fromStatus())) {
            throw new ApiException(400, "validation_error", "fromStatus 取值非法：" + request.fromStatus());
        }
        if (!TransitionRules.isStatus(request.toStatus())) {
            throw new ApiException(400, "validation_error", "toStatus 取值非法：" + request.toStatus());
        }
        if (request.remark() != null && request.remark().length() > 255) {
            throw new ApiException(400, "validation_error", "remark 长度不能超过 255");
        }
    }

    private static void requireText(String value, String field, int maxLength) {
        if (value == null || value.isBlank()) {
            throw new ApiException(400, "validation_error", field + " 不能为空");
        }
        if (value.length() > maxLength) {
            throw new ApiException(400, "validation_error", field + " 长度不能超过 " + maxLength);
        }
    }
}
