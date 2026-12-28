package com.example.ecomsec.error;

public class UnauthorizedException extends RuntimeException {
    public UnauthorizedException() {
        super("missing current user");
    }
}
