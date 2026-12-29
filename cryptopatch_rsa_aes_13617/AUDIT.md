# Audit — task #13617 (model trial, scoring, calibration notes)

## 1. Model trial summary

| Field | Value |
|---|---|
| Asset | `assets/model_trial_deepseek_flash.json` |
| Model requested / reported | `deepseek-flash` / `deepseek-flash` (DeepSeek, Anthropic-compatible `/v1/messages`) |
| Date (UTC) | 2026-12-29 |
| Protocol | Non-streaming, `max_tokens=16384`, system prompt + full task files |
| Request wall time | 51.932 s (first attempt at `max_tokens=8192` truncated mid-file and was discarded) |
| Usage | input 148 (cache read 3840), output 14722 (thinking 12672) |
| Scoring time | 4.464 s (5 rounds) |
| Verifier result | `raw_total=100 total=100 blocking=PASS passed=True error_rate=0.0000` |

Per-dimension score: code_quality 25/25, test_quality 25/25, change_scope 25/25,
code_style 25/25. All seven blocking criteria passed. The model produced full
replacements for the three target files in the requested `===FILE ...===`
format; no non-target file was changed (non-target diff = 0 lines).

### Why the trial differs from the bid plan (deviation)

The bid text named `assets/model_trial_gpt4o.json` (gpt-4o). No OpenAI
credentials are available in the delivery environment, so the trial was run
live against the configured DeepSeek Anthropic-compatible endpoint. The full
prompt, raw output, timings and verifier report are recorded verbatim; no
output was hand-edited. Re-score without calling the API:

```bash
python3 verifier/run.py --overlay-json assets/model_trial_deepseek_flash.json --rounds 5
```

### Threshold note (score > 60% of reference)

The bid boundary requested an explanation when the trial score exceeds 60% of
the reference total (100), i.e. > 60. Here the model reached **100/100**, equal
to the reference solution. Reason: the task is intentionally a compact
"localized security patch" exercise — three small files, all three defects are
exposed by the public tests shipped in `workspace/tests/`, and the fixes
(uniform opaque error + branchless scan, `checked_add`, XOR-accumulated
constant-time compare) are well-known patterns. A frontier model therefore
solves it cleanly. This is a calibration signal for difficulty, not a scoring
defect: the verifier independently re-runs hidden tests, mutation checks and
style checks (all passed). For future difficulty tiers the task could withhold
the public tests or add interaction between modules.

## 2. Verifier corrections made during audit

- `verifier/hidden_tests/ctr_hidden.rs::hidden_ctr_apply_errors_instead_of_reusing_keystream`
  originally used **2** blocks starting at `u128::MAX - 1`. That only consumes
  counters `MAX-1` and `MAX` and never overflows, so an implementation that
  increments only between blocks (as the model wrote) was wrongly failed while
  passing the public test (which uses 3 blocks). Corrected to **3 blocks**, so a
  wrap to `0` is genuinely required. The recorded model output was re-scored
  after this fix (no model re-sampling); `scoring_note` and
  `timing_seconds.rescoring_after_hidden_test_fix` in the JSON record this.
- Reference implementation note: the bid text mentioned using the `subtle`
  crate for `ct_eq`. To keep the task strictly offline / zero-dependency, the
  reference uses a zero-dependency XOR-accumulation loop with
  `std::hint::black_box`; the rubric does not require any specific crate.

## 3. Reproducibility evidence

Commands and raw outputs (Rust 1.75.0, Python 3.12.3, PyYAML 6.0.1, Linux
x86_64) are recorded in `docs/orders/22630.md` in the delivery repository.
Summary of measured results:

| Command | Result |
|---|---|
| `cd cryptopatch_rsa_aes_13617/workspace && cargo test --no-fail-fast` | compiles; 6 failures across `constcmp_test` (2), `ctr_test` (2), `oracle_test` (2) — all three vulnerabilities exposed |
| `python3 cryptopatch_rsa_aes_13617/verifier/run.py --rounds 5` | empty submission `raw_total=45 total=0 blocking=FAIL passed=False` |
| `python3 cryptopatch_rsa_aes_13617/verifier/run.py --solution cryptopatch_rsa_aes_13617/reference_solution --rounds 5` | `raw_total=100 total=100 blocking=PASS passed=True` |
| `python3 cryptopatch_rsa_aes_13617/verifier/run.py --rubric-only` | four dimensions, max_points sum = 100 |
