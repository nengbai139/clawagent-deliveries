# Model trial runs (`model_runs/`)

Each subdirectory is one verbatim trial of a mainstream strong model on
`task.md` (the solver-facing prompt, which does not contain the reference
solution code). The raw API response is stored untouched; `output.md` is the
text content concatenation of that response and `meta.json` records the model
id, response id, usage, prompt/response SHA-256 and timestamp.

| Run | Requested model | Response model | Response ID | Stop reason | Output tokens | Thinking tokens | Elapsed (s) | Final score | Blocked |
|-----|-----------------|----------------|-------------|-------------|---------------|-----------------|-------------|-------------|---------|
| `deepseek-flash-run1` | `deepseek-flash` | `deepseek-flash` | `9e724a69-240c-4b39-9e4c-e10e9eba4323` | `end_turn` | 15724 | 13612 | 62.14 | 100/100 | no |
| `deepseek-chat-run2` | `deepseek-chat` | `deepseek-chat` | `dce2e276-a949-42ae-8014-ce3b819b6abd` | `end_turn` | 2214 | 0 | 12.57 | 100/100 | no |

All numbers above come from each run's `meta.json` and from
`scripts/grade_model_output.py` (full structured result in `scores.json`).

## Files per run

- `response.json` — raw, unedited Messages API JSON response.
- `output.md` — text blocks from `response.json` concatenated in order (raw
  model response text; first fenced `python` block = patched `vuln_app.py`,
  second fenced `python` block = model's pytest tests).
- `meta.json` — provenance metadata; `response_text_sha256` equals
  `sha256(output.md)`.
- `solution/vuln_app.py` — extracted first python block, byte-identical to the
  block in `output.md`; kept for convenient review (grading itself reads
  `output.md`).

## Re-run grading

```bash
cd b6-crypto-patch
python scripts/grade_model_output.py
python scripts/grade_model_output.py --json
```

## Re-run a new trial (requires API credentials in environment)

```bash
cd b6-crypto-patch
python scripts/run_model_trial.py --out-dir model_runs/<new-run> --model <model-id> --max-tokens 32768
```

`run_model_trial.py` reads `ANTHROPIC_BASE_URL` and `ANTHROPIC_AUTH_TOKEN`
(or `ANTHROPIC_API_KEY`). `deepseek-flash` emits a long forced thinking trace;
with `--max-tokens 8192` the first attempt hit `max_tokens` during thinking
and produced zero text, so `--max-tokens 32768` was used for `run1`.
