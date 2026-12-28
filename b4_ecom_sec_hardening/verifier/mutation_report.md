# Mutation Test Report

- Generated (UTC): 2026-12-28T01:51:23Z
- Tool: `verifier/mutation_runner.py` (Java source mutation runner)
- Reference fingerprint (sha256): `f5543bbb0dddd106e9ee4b27a7837bf4ea272a928f099b61201d58b01db1e513`
- REFERENCE_FINGERPRINT=f5543bbb0dddd106e9ee4b27a7837bf4ea272a928f099b61201d58b01db1e513
- Total mutants: 20
- Killed: 20
- Survived: 0
- Compile errors: 0
- Kill rate: 100.0% (threshold >= 90%)

| ID | File | Mutation | Killing test class | Result |
| --- | --- | --- | --- | --- |
| M01 | `src/main/java/com/example/ecomsec/service/OrderQuerySvc.java` | disable ownership check (always allow) | `OrderQuerySecurityTest` | KILLED |
| M02 | `src/main/java/com/example/ecomsec/service/OrderQuerySvc.java` | invert ownership check (deny owner) | `OrderQuerySecurityTest` | KILLED |
| M03 | `src/main/java/com/example/ecomsec/service/OrderQuerySvc.java` | store raw phone instead of encrypted value | `PiiProtectionTest` | KILLED |
| M04 | `src/main/java/com/example/ecomsec/service/OrderQuerySvc.java` | log raw phone instead of masked value | `PiiProtectionTest` | KILLED |
| M05 | `src/main/java/com/example/ecomsec/service/PayCallbackSvc.java` | skip HMAC signature verification | `PayCallbackSecurityTest` | KILLED |
| M06 | `src/main/java/com/example/ecomsec/service/PayCallbackSvc.java` | omit amount from signed canonical string | `PayCallbackSecurityTest` | KILLED |
| M07 | `src/main/java/com/example/ecomsec/service/PayCallbackSvc.java` | invert constant-time comparison | `PayCallbackSecurityTest` | KILLED |
| M08 | `src/main/java/com/example/ecomsec/service/PayCallbackSvc.java` | accept zero amount boundary | `PayCallbackSecurityTest` | KILLED |
| M09 | `src/main/java/com/example/ecomsec/service/PayCallbackSvc.java` | persist wrong status value | `PayCallbackSecurityTest` | KILLED |
| M10 | `src/main/java/com/example/ecomsec/util/PiiMaskUtil.java` | return plaintext phone from maskPhone | `PiiProtectionTest` | KILLED |
| M11 | `src/main/java/com/example/ecomsec/util/PiiMaskUtil.java` | wrong cipher prefix | `PiiProtectionTest` | KILLED |
| M12 | `src/main/java/com/example/ecomsec/util/PiiMaskUtil.java` | reuse fixed all-zero nonce | `PiiProtectionTest` | KILLED |
| M13 | `src/main/java/com/example/ecomsec/util/PiiMaskUtil.java` | short nonce (8 bytes) | `PiiProtectionTest` | KILLED |
| M14 | `src/main/java/com/example/ecomsec/util/PiiMaskUtil.java` | decrypt returns input unchanged | `PiiProtectionTest` | KILLED |
| M15 | `src/main/java/com/example/ecomsec/util/PiiMaskUtil.java` | maskForLog returns plaintext | `PiiProtectionTest` | KILLED |
| M16 | `src/main/java/com/example/ecomsec/service/InventoryTx.java` | remove SELECT ... FOR UPDATE row lock | `InventoryConcurrencyTest` | KILLED |
| M17 | `src/main/java/com/example/ecomsec/service/InventoryTx.java` | off-by-one stock boundary (stock <= quantity) | `InventoryConcurrencyTest` | KILLED |
| M18 | `src/main/java/com/example/ecomsec/service/InventoryTx.java` | allow zero quantity | `InventoryConcurrencyTest` | KILLED |
| M19 | `src/main/java/com/example/ecomsec/service/InventoryTx.java` | do not increment version | `InventoryConcurrencyTest` | KILLED |
| M20 | `src/main/java/com/example/ecomsec/service/InventoryTx.java` | do not subtract quantity from stock | `InventoryConcurrencyTest` | KILLED |

MUTATION_KILL_RATE=100.0%
MUTATION_KILL_RATE>=90%
