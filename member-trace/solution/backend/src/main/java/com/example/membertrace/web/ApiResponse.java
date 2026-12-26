package com.example.membertrace.web;

/**
 * 统一响应结构：{ code, message, data }。
 * 成功 code 固定为 "ok"；失败 code 为业务错误码，data 为 null。
 */
public record ApiResponse<T>(String code, String message, T data) {

    public static <T> ApiResponse<T> ok(T data) {
        return new ApiResponse<>("ok", "success", data);
    }

    public static <T> ApiResponse<T> fail(String code, String message) {
        return new ApiResponse<>(code, message, null);
    }
}
