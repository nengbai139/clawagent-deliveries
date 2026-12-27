package com.b5.renewal;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.time.LocalDateTime;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.web.client.TestRestTemplate;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.test.context.ActiveProfiles;

@SpringBootTest(webEnvironment = SpringBootTest.WebEnvironment.RANDOM_PORT)
@ActiveProfiles("h2")
class RenewalSmokeTest {
    @Autowired
    private TestRestTemplate rest;

    private final ObjectMapper mapper = new ObjectMapper();

    @Test
    void healthAndSeedData() throws Exception {
        ResponseEntity<String> health = rest.getForEntity("/api/health", String.class);
        assertEquals(HttpStatus.OK, health.getStatusCode());
        JsonNode healthBody = mapper.readTree(health.getBody());
        assertEquals("UP", healthBody.get("status").asText());

        ResponseEntity<String> member = rest.getForEntity("/api/members/1", String.class);
        assertEquals(HttpStatus.OK, member.getStatusCode());
        JsonNode body = mapper.readTree(member.getBody());
        assertEquals(1, body.get("id").asInt());
        assertEquals("ACTIVE", body.get("status").asText());
        assertTrue(body.get("name").asText().contains("虚构"));
        assertTrue(body.get("orderCount").asLong() >= 1);
    }

    @Test
    void zeroAmountRejected() throws Exception {
        ResponseEntity<String> res = rest.postForEntity(
                "/api/renewals", Map.of("memberId", 2, "amountCents", 0), String.class);
        assertEquals(HttpStatus.UNPROCESSABLE_ENTITY, res.getStatusCode());
        assertEquals("INVALID_AMOUNT", mapper.readTree(res.getBody()).get("code").asText());
    }

    @Test
    void unknownMemberNotFound() throws Exception {
        ResponseEntity<String> res = rest.postForEntity(
                "/api/renewals", Map.of("memberId", 999999, "amountCents", 9900), String.class);
        assertEquals(HttpStatus.NOT_FOUND, res.getStatusCode());
        assertEquals("MEMBER_NOT_FOUND", mapper.readTree(res.getBody()).get("code").asText());
    }

    @Test
    void validRenewalReturnsContract() throws Exception {
        JsonNode before = mapper.readTree(rest.getForEntity("/api/members/2", String.class).getBody());
        LocalDateTime beforeExpiry = LocalDateTime.parse(before.get("expiresAt").asText());
        long beforeVersion = before.get("version").asLong();

        ResponseEntity<String> res = rest.postForEntity("/api/renewals",
                Map.of("memberId", 2, "amountCents", 9900, "expectedVersion", beforeVersion), String.class);
        assertEquals(HttpStatus.OK, res.getStatusCode());
        JsonNode body = mapper.readTree(res.getBody());
        assertNotNull(body.get("orderNo"));
        assertTrue(body.get("orderNo").asText().startsWith("RN-"));
        assertEquals(beforeVersion + 1, body.get("memberVersion").asLong());
        assertEquals(beforeExpiry.plusDays(30), LocalDateTime.parse(body.get("expiresAtAfter").asText()));
    }
}
