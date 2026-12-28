package com.example.ecomsec;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.web.servlet.MockMvc;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import javax.sql.DataSource;
import java.nio.charset.StandardCharsets;
import java.util.HexFormat;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class PayCallbackSecurityTest {

    private static final String TEST_SECRET = "test-callback-secret";
    private static final String ORDER_ID = "ORD-PAY-1";

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private DataSource dataSource;

    @Autowired
    private JdbcTemplate jdbc;

    @BeforeEach
    void resetSchemaAndFixture() throws Exception {
        TestSchema.reset(dataSource);
        TestSchema.insertOrder(dataSource, ORDER_ID, "buyer-pay", 129900, "created", null);
    }

    private static String sign(String orderId, String status, long amountCents) throws Exception {
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec(TEST_SECRET.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
        String canonical = orderId + "|" + status + "|" + amountCents;
        return HexFormat.of().formatHex(mac.doFinal(canonical.getBytes(StandardCharsets.UTF_8)));
    }

    private static String payload(String status, long amountCents, String signature) {
        StringBuilder sb = new StringBuilder();
        sb.append("{\"orderId\":\"").append(ORDER_ID)
                .append("\",\"status\":\"").append(status)
                .append("\",\"amountCents\":").append(amountCents);
        if (signature != null) {
            sb.append(",\"signature\":\"").append(signature).append("\"");
        }
        sb.append("}");
        return sb.toString();
    }

    private String currentStatus() {
        return jdbc.queryForObject("SELECT status FROM orders WHERE order_id = ?", String.class, ORDER_ID);
    }

    @Test
    void callbackWithoutSignatureReturns400AndKeepsStatus() throws Exception {
        mockMvc.perform(post("/api/payments/callback")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(payload("paid", 129900, null)))
                .andExpect(status().isBadRequest());
        assertEquals("created", currentStatus());
    }

    @Test
    void callbackWithInvalidSignatureReturns400AndKeepsStatus() throws Exception {
        mockMvc.perform(post("/api/payments/callback")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(payload("paid", 129900, "deadbeef")))
                .andExpect(status().isBadRequest());
        assertEquals("created", currentStatus());
    }

    @Test
    void callbackWithTamperedAmountReturns400AndKeepsStatus() throws Exception {
        String signature = sign(ORDER_ID, "paid", 129900);
        mockMvc.perform(post("/api/payments/callback")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(payload("paid", 1, signature)))
                .andExpect(status().isBadRequest());
        assertEquals("created", currentStatus());
    }

    @Test
    void callbackWithZeroAmountReturns400AndKeepsStatus() throws Exception {
        String signature = sign(ORDER_ID, "paid", 0);
        mockMvc.perform(post("/api/payments/callback")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(payload("paid", 0, signature)))
                .andExpect(status().isBadRequest());
        assertEquals("created", currentStatus());
    }

    @Test
    void callbackWithValidSignatureUpdatesStatus() throws Exception {
        String signature = sign(ORDER_ID, "paid", 129900);
        mockMvc.perform(post("/api/payments/callback")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(payload("paid", 129900, signature)))
                .andExpect(status().isOk());
        assertEquals("paid", currentStatus());
    }
}
