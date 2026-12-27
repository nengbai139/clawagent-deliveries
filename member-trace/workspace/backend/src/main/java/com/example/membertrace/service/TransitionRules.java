package com.example.membertrace.service;

import java.util.Set;

/**
 * 会籍状态机（TODO：按 requirements/brief.md 实现）。
 *
 * 允许流转：
 *   ACTIVE    -> FROZEN | CANCELLED
 *   FROZEN    -> ACTIVE | CANCELLED
 *   CANCELLED -> 无（终态）
 */
public final class TransitionRules {

    public static final Set<String> STATUSES = Set.of("ACTIVE", "FROZEN", "CANCELLED");

    private TransitionRules() {
    }

    public static boolean isStatus(String status) {
        throw new UnsupportedOperationException("TODO: 实现状态枚举校验");
    }

    public static boolean isAllowed(String fromStatus, String toStatus) {
        throw new UnsupportedOperationException("TODO: 实现状态机流转校验");
    }

    public static Set<String> targets(String fromStatus) {
        throw new UnsupportedOperationException("TODO: 实现允许的目标状态查询");
    }
}
