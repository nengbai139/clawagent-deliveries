package com.example.ecomsec.error;

public class ForbiddenException extends RuntimeException {
    public ForbiddenException() {
        super("order does not belong to current user");
    }
}
