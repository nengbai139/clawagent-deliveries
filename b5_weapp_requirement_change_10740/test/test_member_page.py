from verifier import checks
from _harness import run_check


def test_member_detail_renders_new_fields_from_network(submission_workspace):
    run_check(submission_workspace, checks.check_member_detail_fields_from_network)


def test_missing_renewal_count_defaults_to_zero_from_network(submission_workspace):
    run_check(submission_workspace, checks.check_missing_renewal_count_from_network_defaults_zero)


def test_tier_upgrade_via_tap_syncs_page_and_cache(submission_workspace):
    run_check(submission_workspace, checks.check_tier_upgrade_syncs_page_and_cache)


def test_tier_upgrade_failure_rolls_back_page_and_cache(submission_workspace):
    run_check(submission_workspace, checks.check_tier_upgrade_failure_rollback)


def test_legacy_cache_then_upgrade_increments_renewal_and_cache(submission_workspace):
    run_check(submission_workspace, checks.check_legacy_cache_then_upgrade_increments_renewal)


def test_invalid_tier_rejected_without_mutation(submission_workspace):
    run_check(submission_workspace, checks.check_invalid_tier_rejected_without_mutation)
