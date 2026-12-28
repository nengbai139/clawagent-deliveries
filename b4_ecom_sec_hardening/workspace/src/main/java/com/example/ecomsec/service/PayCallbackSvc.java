package com.example.ecomsec.service;

import com.example.ecomsec.error.CallbackVerificationException;
import com.example.ecomsec.error.OrderNotFoundException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

@Service
public class PayCallbackSvc {

    private final JdbcTemplate jdbc;

    public PayCallbackSvc(JdbcTemplate jdbc, @Value("${app.pay-callback-secret:}") String secret) {
        this.jdbc = jdbc;
    }

    public void handleCallback(String orderId, String status, Long amountCents, String signature) {
        if (orderId == null || orderId.isBlank() || status == null || status.isBlank()
                || amountCents == null || amountCents <= 0) {
            throw new CallbackVerificationException();
        }
        // FIXME (initial defective version): the payment signature is not verified.
        // A caller can mark any order as paid by sending an unsigned request.
        int updated = jdbc.update(
                "UPDATE orders SET status = ? WHERE order_id = ?",
                status, orderId);
        if (updated == 0) {
            throw new OrderNotFoundException(orderId);
        }
    }
}
