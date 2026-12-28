package com.example.ecomsec.api;

import com.example.ecomsec.service.PayCallbackSvc;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.util.Map;

@RestController
@RequestMapping("/api/payments")
public class PayCallbackController {

    private final PayCallbackSvc payCallbackSvc;

    public PayCallbackController(PayCallbackSvc payCallbackSvc) {
        this.payCallbackSvc = payCallbackSvc;
    }

    public record PayCallbackRequest(String orderId, String status, Long amountCents, String signature) {
    }

    @PostMapping("/callback")
    public Map<String, String> callback(@RequestBody PayCallbackRequest request) {
        payCallbackSvc.handleCallback(
                request.orderId(), request.status(), request.amountCents(), request.signature());
        return Map.of("status", "ok");
    }
}
