package com.bfive.order.support;

public class ApiException extends RuntimeException {

    private final int status;
    private final String code;
    private final Integer stockAfter;

    public ApiException(int status, String code, String message, Integer stockAfter) {
        super(message);
        this.status = status;
        this.code = code;
        this.stockAfter = stockAfter;
    }

    public int getStatus() {
        return status;
    }

    public String getCode() {
        return code;
    }

    public Integer getStockAfter() {
        return stockAfter;
    }
}
