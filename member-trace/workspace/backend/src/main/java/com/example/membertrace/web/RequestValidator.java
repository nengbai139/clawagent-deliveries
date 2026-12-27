package com.example.membertrace.web;

import com.example.membertrace.dto.TransitionRequest;

/**
 * 入参校验（TODO：字段非空、长度上限、状态枚举合法，非法时抛 400 validation_error）。
 */
public final class RequestValidator {

    private RequestValidator() {
    }

    public static void validateTransition(TransitionRequest request) {
        // TODO: 按 requirements/brief.md 的字段口径实现校验
    }
}
