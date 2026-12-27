package com.example.membertrace.web;

/**
 * 业务异常：携带 HTTP 状态码与统一错误码，由 GlobalExceptionHandler 统一转换。
 */
public class ApiException extends RuntimeException {

    private final int status;
    private final String code;

    public ApiException(int status, String code, String message) {
        super(message);
        this.status = status;
        this.code = code;
    }

    public int getStatus() {
        return status;
    }

    public String getCode() {
        return code;
    }
}
