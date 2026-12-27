package com.example.membertrace.service;

import org.junit.jupiter.api.Test;

import java.util.Set;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;

class TransitionRulesTest {

    @Test
    void allowsOnlyWhitelistedTransitions() {
        assertTrue(TransitionRules.isAllowed("ACTIVE", "FROZEN"));
        assertTrue(TransitionRules.isAllowed("ACTIVE", "CANCELLED"));
        assertTrue(TransitionRules.isAllowed("FROZEN", "ACTIVE"));
        assertTrue(TransitionRules.isAllowed("FROZEN", "CANCELLED"));

        assertFalse(TransitionRules.isAllowed("ACTIVE", "ACTIVE"));
        assertFalse(TransitionRules.isAllowed("CANCELLED", "ACTIVE"));
        assertFalse(TransitionRules.isAllowed("CANCELLED", "FROZEN"));
        assertFalse(TransitionRules.isAllowed("UNKNOWN", "ACTIVE"));
        assertFalse(TransitionRules.isAllowed(null, "ACTIVE"));
    }

    @Test
    void targetsMatchStateMachine() {
        assertEquals(Set.of("FROZEN", "CANCELLED"), TransitionRules.targets("ACTIVE"));
        assertEquals(Set.of("ACTIVE", "CANCELLED"), TransitionRules.targets("FROZEN"));
        assertEquals(Set.of(), TransitionRules.targets("CANCELLED"));
        assertEquals(Set.of(), TransitionRules.targets("UNKNOWN"));
    }

    @Test
    void recognisesStatusEnum() {
        assertTrue(TransitionRules.isStatus("ACTIVE"));
        assertTrue(TransitionRules.isStatus("FROZEN"));
        assertTrue(TransitionRules.isStatus("CANCELLED"));
        assertFalse(TransitionRules.isStatus("active"));
        assertFalse(TransitionRules.isStatus("DELETED"));
        assertFalse(TransitionRules.isStatus(null));
    }
}
