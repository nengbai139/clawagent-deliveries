package com.example.ecomsec.service;

import com.example.ecomsec.error.CallbackVerificationException;
import com.example.ecomsec.error.OrderNotFoundException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Service;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.HexFormat;

@Service
public class PayCallbackSvc {

    private final JdbcTemplate jdbc;
    private final byte[] secretBytes;

    public PayCallbackSvc(JdbcTemplate jdbc, @Value("${app.pay-callback-secret:}") String secret) {
        this.jdbc = jdbc;
        if (secret == null || secret.isBlank()) {
            throw new IllegalStateException("PAY_CALLBACK_SECRET must be configured");
        }
        this.secretBytes = secret.getBytes(StandardCharsets.UTF_8);
    }

    public void handleCallback(String orderId, String status, Long amountCents, String signature) {
        if (orderId == null || orderId.isBlank() || status == null || status.isBlank()
                || amountCents == null || amountCents <= 0) {
            throw new CallbackVerificationException();
        }
        String expected = sign(orderId, status, amountCents);
        if (signature == null || signature.isBlank()
                || !MessageDigest.isEqual(expected.getBytes(StandardCharsets.UTF_8),
                signature.toLowerCase().getBytes(StandardCharsets.UTF_8))) {
            throw new CallbackVerificationException();
        }
        int updated = jdbc.update(
                "UPDATE orders SET status = ?, payment_signature = ?, payment_signature_verified = TRUE "
                        + "WHERE order_id = ?",
                status, signature, orderId);
        if (updated == 0) {
            throw new OrderNotFoundException(orderId);
        }
    }

    private String sign(String orderId, String status, long amountCents) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(secretBytes, "HmacSHA256"));
            String canonical = orderId + "|" + status + "|" + amountCents;
            byte[] digest = mac.doFinal(canonical.getBytes(StandardCharsets.UTF_8));
            return HexFormat.of().formatHex(digest);
        } catch (Exception e) {
            throw new IllegalStateException("HMAC signing failed", e);
        }
    }
}
