from verifier import checks
from _harness import run_check


def test_cache_v2_schema_after_network_load(submission_workspace):
    run_check(submission_workspace, checks.check_cache_v2_schema_after_network_load)


def test_cache_hit_v2_skips_request(submission_workspace):
    run_check(submission_workspace, checks.check_cache_hit_v2_without_request)


def test_legacy_cache_v1_migrated_without_request(submission_workspace):
    run_check(submission_workspace, checks.check_legacy_cache_v1_migration)


def test_legacy_platinum_cache_maps_tier_fields(submission_workspace):
    run_check(submission_workspace, checks.check_legacy_platinum_tier_migration_mapping)


def test_legacy_cache_missing_fields_backfilled(submission_workspace):
    run_check(submission_workspace, checks.check_legacy_missing_fields_backfill)


def test_cache_expiry_boundary_equal_not_expired_and_older_expired(submission_workspace):
    run_check(submission_workspace, checks.check_cache_expiry_boundary)
