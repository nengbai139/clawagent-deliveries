package com.example.membertrace.service;

import java.util.Map;
import java.util.Set;

/**
 * 会籍状态机：ACTIVE -> FROZEN / CANCELLED；FROZEN -> ACTIVE / CANCELLED；CANCELLED 为终态。
 */
public final class TransitionRules {

    public static final Set<String> STATUSES = Set.of("ACTIVE", "FROZEN", "CANCELLED");

    private static final Map<String, Set<String>> ALLOWED = Map.of(
            "ACTIVE", Set.of("FROZEN", "CANCELLED"),
            "FROZEN", Set.of("ACTIVE", "CANCELLED"),
            "CANCELLED", Set.of()
    );

    private TransitionRules() {
    }

    public static boolean isStatus(String status) {
        return status != null && STATUSES.contains(status);
    }

    public static boolean isAllowed(String fromStatus, String toStatus) {
        return isStatus(fromStatus) && isStatus(toStatus) && ALLOWED.get(fromStatus).contains(toStatus);
    }

    public static Set<String> targets(String fromStatus) {
        return isStatus(fromStatus) ? ALLOWED.get(fromStatus) : Set.of();
    }
}
