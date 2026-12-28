package com.example.ecomsec;

import com.example.ecomsec.util.PiiMaskUtil;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.web.servlet.MockMvc;

import javax.sql.DataSource;

import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class OrderQuerySecurityTest {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private DataSource dataSource;

    @Autowired
    private PiiMaskUtil piiMaskUtil;

    @BeforeEach
    void resetSchema() throws Exception {
        TestSchema.reset(dataSource);
    }

    @Test
    void nonOwnerQueryReturns403() throws Exception {
        TestSchema.insertOrder(dataSource, "ORD-1001", "buyer-alice", 129900, "paid", null);
        mockMvc.perform(get("/api/orders/ORD-1001").header("X-User-Id", "buyer-bob"))
                .andExpect(status().isForbidden());
    }

    @Test
    void ownerQueryReturns200WithEncryptedPhone() throws Exception {
        String encrypted = piiMaskUtil.maskPhone("13800000001");
        TestSchema.insertOrder(dataSource, "ORD-1002", "buyer-alice", 129900, "paid", encrypted);
        String body = mockMvc.perform(get("/api/orders/ORD-1002").header("X-User-Id", "buyer-alice"))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString();
        assertTrue(body.contains("ENC[AES-GCM]"), body);
        assertFalse(body.contains("13800000001"), body);
    }

    @Test
    void missingUserHeaderReturns401() throws Exception {
        TestSchema.insertOrder(dataSource, "ORD-1003", "buyer-alice", 129900, "paid", null);
        mockMvc.perform(get("/api/orders/ORD-1003"))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void unknownOrderReturns404() throws Exception {
        mockMvc.perform(get("/api/orders/ORD-NOPE").header("X-User-Id", "buyer-alice"))
                .andExpect(status().isNotFound());
    }
}
