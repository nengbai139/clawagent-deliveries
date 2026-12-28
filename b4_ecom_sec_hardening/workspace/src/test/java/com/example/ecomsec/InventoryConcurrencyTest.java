package com.example.ecomsec;

import com.example.ecomsec.service.InventoryTx;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;

import javax.sql.DataSource;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

@SpringBootTest
class InventoryConcurrencyTest {

    private static final String ORDER_ID = "ORD-STOCK-1";

    @Autowired
    private InventoryTx inventoryTx;

    @Autowired
    private DataSource dataSource;

    @Autowired
    private JdbcTemplate jdbc;

    @BeforeEach
    void resetSchema() throws Exception {
        TestSchema.reset(dataSource);
    }

    @Test
    void concurrentDeductionsNeverOversell() throws Exception {
        int initialStock = 500;
        int threads = 20;
        int attemptsPerThread = 50;
        int totalAttempts = threads * attemptsPerThread;

        TestSchema.insertOrder(dataSource, ORDER_ID, "buyer-stock", 5000, "created", null);
        TestSchema.insertInventory(dataSource, ORDER_ID, initialStock, 0);

        ExecutorService pool = Executors.newFixedThreadPool(threads);
        CountDownLatch start = new CountDownLatch(1);
        List<Future<int[]>> futures = new ArrayList<>();
        for (int t = 0; t < threads; t++) {
            futures.add(pool.submit(() -> {
                start.await();
                int success = 0;
                int errors = 0;
                for (int i = 0; i < attemptsPerThread; i++) {
                    try {
                        if (inventoryTx.deduct(ORDER_ID, 1)) {
                            success++;
                        }
                    } catch (Exception e) {
                        errors++;
                    }
                }
                return new int[]{success, errors};
            }));
        }
        start.countDown();

        int success = 0;
        int errors = 0;
        for (Future<int[]> future : futures) {
            int[] result = future.get(120, TimeUnit.SECONDS);
            success += result[0];
            errors += result[1];
        }
        pool.shutdownNow();

        int finalStock = jdbc.queryForObject(
                "SELECT stock_quantity FROM inventory WHERE order_id = ?", Integer.class, ORDER_ID);
        int finalVersion = jdbc.queryForObject(
                "SELECT version FROM inventory WHERE order_id = ?", Integer.class, ORDER_ID);
        int expectedSuccess = Math.min(initialStock, totalAttempts);
        int totalError = errors
                + Math.abs(success - expectedSuccess)
                + Math.abs(finalStock - Math.max(0, initialStock - success))
                + Math.abs(finalVersion - expectedSuccess);

        String report = String.join("\n",
                "CONCURRENCY_THREADS=" + threads,
                "CONCURRENCY_ATTEMPTS_PER_THREAD=" + attemptsPerThread,
                "CONCURRENCY_TOTAL_ATTEMPTS=" + totalAttempts,
                "CONCURRENCY_SUCCESS=" + success,
                "CONCURRENCY_TOTAL_ERROR=" + totalError,
                "CONCURRENCY_EXCEPTIONS=" + errors,
                "CONCURRENCY_FINAL_STOCK=" + finalStock,
                "CONCURRENCY_FINAL_VERSION=" + finalVersion);
        String reportPath = System.getenv().getOrDefault("CONCURRENCY_REPORT", "target/concurrency-report.txt");
        Path target = Path.of(reportPath);
        if (target.getParent() != null) {
            Files.createDirectories(target.getParent());
        }
        Files.writeString(target, report + "\n", StandardCharsets.UTF_8);
        System.out.println(report);

        assertEquals(0, errors);
        assertEquals(expectedSuccess, success);
        assertEquals(0, finalStock);
        assertEquals(expectedSuccess, finalVersion);
        assertEquals(0, totalError);
    }

    @Test
    void insufficientStockReturnsFalse() throws Exception {
        TestSchema.insertOrder(dataSource, ORDER_ID, "buyer-stock", 5000, "created", null);
        TestSchema.insertInventory(dataSource, ORDER_ID, 2, 0);

        assertFalse(inventoryTx.deduct(ORDER_ID, 3));
        assertTrue(inventoryTx.deduct(ORDER_ID, 2));
        assertFalse(inventoryTx.deduct(ORDER_ID, 1));
        Integer stock = jdbc.queryForObject(
                "SELECT stock_quantity FROM inventory WHERE order_id = ?", Integer.class, ORDER_ID);
        assertEquals(0, stock);
    }

    @Test
    void rejectsNonPositiveQuantity() throws Exception {
        TestSchema.insertOrder(dataSource, ORDER_ID, "buyer-stock", 5000, "created", null);
        TestSchema.insertInventory(dataSource, ORDER_ID, 5, 0);

        assertThrows(IllegalArgumentException.class, () -> inventoryTx.deduct(ORDER_ID, 0));
        assertThrows(IllegalArgumentException.class, () -> inventoryTx.deduct(ORDER_ID, -1));
    }
}
