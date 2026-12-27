"""标准 4 负向对照：不完整实现 / 规避提交必须被 verifier 判红。"""
from __future__ import annotations

import shutil

from harness import (
    INITIAL_DIR,
    REFERENCE_DIR,
    VERIFIER_DIR,
    copy_workspace,
    run_nested_pytest,
)

SUITE = ["test_renewal_functional.py", "test_renewal_concurrency.py"]


def _assert_red(tmp_path, workspace, expected_fragments: list[str]):
    rc, output = run_nested_pytest(workspace, SUITE, tmp_path / "logs")
    assert rc != 0, f"mutant unexpectedly passed:\n{output}"
    for fragment in expected_fragments:
        assert fragment in output, f"expected {fragment!r} in verifier output:\n{output}"
    return output


def test_initial_workspace_fails_verifier(tmp_path):
    workspace = copy_workspace(INITIAL_DIR, tmp_path / "initial")
    _assert_red(
        tmp_path,
        workspace,
        [
            "test_inactive_member_rejected_atomically",
            "test_concurrent_same_member_no_lost_update",
            "test_concurrent_same_expected_version_one_winner",
        ],
    )


def test_frontend_only_patch_fails_verifier(tmp_path):
    """只改前端提示（照参考解修好 409 映射与版本回写），后端事务仍缺失 ⇒ 必红。"""
    workspace = copy_workspace(INITIAL_DIR, tmp_path / "frontend_only")
    shutil.copyfile(
        REFERENCE_DIR / "frontend" / "src" / "views" / "RenewalPage.vue",
        workspace / "frontend" / "src" / "views" / "RenewalPage.vue",
    )
    _assert_red(
        tmp_path,
        workspace,
        [
            "test_inactive_member_rejected_atomically",
            "test_concurrent_same_member_no_lost_update",
        ],
    )


def test_lock_without_transaction_fails_verifier(tmp_path):
    """只加锁但锁在独立事务里提交、写入不在同一事务 ⇒ 并发丢更新必红。"""
    workspace = copy_workspace(REFERENCE_DIR, tmp_path / "lock_no_tx")
    shutil.copyfile(
        VERIFIER_DIR / "mutants" / "lock_no_tx" / "RenewalService.java",
        workspace / "backend" / "src" / "main" / "java" / "com" / "b5" / "renewal" / "service" / "RenewalService.java",
    )
    _assert_red(
        tmp_path,
        workspace,
        ["test_concurrent_same_member_no_lost_update"],
    )


def test_stub_response_bypass_fails_verifier(tmp_path):
    """硬编码成功响应、不落库的规避实现 ⇒ 功能与并发均必红。"""
    workspace = copy_workspace(REFERENCE_DIR, tmp_path / "stub")
    shutil.copyfile(
        VERIFIER_DIR / "mutants" / "stub" / "RenewalService.java",
        workspace / "backend" / "src" / "main" / "java" / "com" / "b5" / "renewal" / "service" / "RenewalService.java",
    )
    _assert_red(
        tmp_path,
        workspace,
        [
            "test_renewal_success_contract_and_persistence",
            "test_inactive_member_rejected_atomically",
            "test_concurrent_same_member_no_lost_update",
        ],
    )
