package com.example.ecomsec.error;

public class CallbackVerificationException extends RuntimeException {
    public CallbackVerificationException() {
        super("payment callback verification failed");
    }
}
