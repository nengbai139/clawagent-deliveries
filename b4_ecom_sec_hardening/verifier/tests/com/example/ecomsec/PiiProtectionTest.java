package com.example.ecomsec;

import ch.qos.logback.classic.Logger;
import ch.qos.logback.classic.spi.ILoggingEvent;
import ch.qos.logback.core.read.ListAppender;
import com.example.ecomsec.service.OrderQuerySvc;
import com.example.ecomsec.util.PiiMaskUtil;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

import javax.sql.DataSource;
import java.util.stream.Collectors;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

@SpringBootTest
class PiiProtectionTest {

    @Autowired
    private PiiMaskUtil piiMaskUtil;

    @Autowired
    private OrderQuerySvc orderQuerySvc;

    @Autowired
    private DataSource dataSource;

    @Autowired
    private JdbcTemplate jdbc;

    @BeforeEach
    void resetSchema() throws Exception {
        TestSchema.reset(dataSource);
    }

    @Test
    void maskPhoneReturnsAesGcmCiphertext() {
        String raw = "13800000001";
        String masked = piiMaskUtil.maskPhone(raw);
        assertTrue(masked.startsWith("ENC[AES-GCM]"), masked);
        assertFalse(masked.contains(raw), masked);
        assertEquals(raw, piiMaskUtil.decrypt(masked));
    }

    @Test
    void maskPhoneUsesFreshNonceEachCall() {
        String first = piiMaskUtil.maskPhone("13800000001");
        String second = piiMaskUtil.maskPhone("13800000001");
        assertTrue(first.startsWith("ENC[AES-GCM]"), first);
        assertNotEquals(first, second);
    }

    @Test
    void maskForLogReturnsAesGcmCiphertext() {
        String masked = piiMaskUtil.maskForLog("13800000001");
        assertTrue(masked.startsWith("ENC[AES-GCM]"), masked);
        assertFalse(masked.contains("13800000001"), masked);
        assertEquals("13800000001", piiMaskUtil.decrypt(masked));
    }

    @Test
    void saveBuyerPhonePersistsCiphertextAndLogsMasked() throws Exception {
        TestSchema.insertOrder(dataSource, "ORD-PII-1", "buyer-pii", 1000, "created", null);
        Logger logger = (Logger) LoggerFactory.getLogger(OrderQuerySvc.class);
        ListAppender<ILoggingEvent> appender = new ListAppender<>();
        appender.start();
        logger.addAppender(appender);
        try {
            orderQuerySvc.saveBuyerPhone("ORD-PII-1", "13800000001");
            String stored = jdbc.queryForObject(
                    "SELECT pii_phone_encrypted FROM orders WHERE order_id = ?",
                    String.class, "ORD-PII-1");
            assertTrue(stored != null && stored.startsWith("ENC[AES-GCM]"), String.valueOf(stored));
            assertFalse(stored.contains("13800000001"), stored);
            assertEquals("13800000001", piiMaskUtil.decrypt(stored));

            String logs = appender.list.stream()
                    .map(ILoggingEvent::getFormattedMessage)
                    .collect(Collectors.joining("\n"));
            assertFalse(logs.contains("13800000001"), logs);
            assertTrue(logs.contains("ENC[AES-GCM]"), logs);
        } finally {
            logger.detachAppender(appender);
        }
    }
}
