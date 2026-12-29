"""Acceptance criterion 3: at least one mainstream strong model trial attached."""

from __future__ import annotations

from tests.order_22630.conftest import TASK_ROOT


def test_model_trial_asset_complete_with_input_output_timing_and_scores(trial_asset):
    asset = trial_asset
    assert asset["schema"] == "cryptopatch-model-trial/v1"
    assert asset["task_id"] == "13617"
    assert asset["model_requested"]
    assert asset["model_reported"]
    assert asset["provider"].startswith("https://")
    assert asset["timestamp_utc"].endswith("Z")

    prompt = asset["input"]["prompt"]
    assert "pkcs1_v15_decode" in prompt and "ctr_increment" in prompt and "ct_eq" in prompt
    raw = asset["output"]["raw_text"]
    assert raw.count("===FILE ") == 3 and raw.count("===END FILE===") == 3
    assert asset["output"]["parsed_files"] == [
        "src/aes_ctr.rs",
        "src/constcmp.rs",
        "src/rsa_padding.rs",
    ]
    assert set(asset["submission_overlay"]) == set(asset["output"]["parsed_files"])

    timing = asset["timing_seconds"]
    assert timing["request"] > 0 and timing["scoring"] > 0
    assert asset["usage"]["output_tokens"] > 0

    verifier = asset["verifier"]
    assert verifier["raw_total"] == 100
    assert verifier["total"] == 100
    assert verifier["passed"] is True
    assert verifier["blocking_passed"] is True
    assert set(verifier["dimensions"]) == {
        "code_quality",
        "test_quality",
        "change_scope",
        "code_style",
    }
    quality_ids = {c["id"] for c in verifier["dimensions"]["code_quality"]["checks"]}
    assert quality_ids == {
        "oracle_uniform_error",
        "ctr_overflow_checked",
        "ct_eq_full_scan",
    }
    assert len(verifier["dimensions"]["test_quality"]["items"]) == 3
    assert len(verifier["round_details"]) == 5


def test_model_trial_rescore_matches_recorded_result(trial_asset, model_report):
    stored = trial_asset["verifier"]
    assert model_report["raw_total"] == stored["raw_total"]
    assert model_report["total"] == stored["total"]
    assert model_report["passed"] == stored["passed"]
    assert model_report["blocking_passed"] == stored["blocking_passed"]
    for key, dim in stored["dimensions"].items():
        assert model_report["dimensions"][key]["score"] == dim["score"]
    stored_blocking = {b["id"]: b["passed"] for b in stored["blocking"]}
    rescored_blocking = {b["id"]: b["passed"] for b in model_report["blocking"]}
    assert rescored_blocking == stored_blocking


def test_model_trial_over_60_percent_has_audit_explanation(trial_asset):
    report = trial_asset["verifier"]
    audit = (TASK_ROOT / "AUDIT.md").read_text(encoding="utf-8")
    assert trial_asset["model_reported"] in audit
    assert "60%" in audit
    if report["total"] > 60:
        assert f"raw_total={report['raw_total']} total={report['total']}" in audit
        assert "Reason:" in audit
        assert "hidden" in audit and "calibration" in audit.lower()
    assert "rescoring_after_hidden_test_fix" in trial_asset["timing_seconds"]
    assert "scoring_note" in trial_asset
