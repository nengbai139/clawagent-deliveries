"""交付物完整性、来源授权与无硬编码审计（标准 1 / 标准 5）。"""
from __future__ import annotations

import subprocess
import sys

from harness import PACKAGE_ROOT, VERIFIER_DIR


def test_task_package_four_pieces_complete():
    required = [
        "README.md",
        "LICENSE",
        "docker-compose.yml",
        "task/brief.md",
        "initial/backend/pom.xml",
        "initial/backend/src/main/java/com/b5/renewal/controller/RenewalController.java",
        "initial/backend/src/main/java/com/b5/renewal/service/RenewalService.java",
        "initial/backend/src/main/resources/db/migration/V1__init.sql",
        "initial/backend/src/main/resources/db/migration/V2__seed.sql",
        "initial/frontend/src/views/RenewalPage.vue",
        "reference/backend/src/main/java/com/b5/renewal/service/RenewalService.java",
        "reference/frontend/src/views/RenewalPage.vue",
        "verifier/test_renewal_functional.py",
        "verifier/test_renewal_concurrency.py",
        "verifier/test_no_bypass.py",
        "verifier/test_reference_parity.py",
        "verifier/REVIEW.md",
        "verifier/CASES.md",
    ]
    missing = [rel for rel in required if not (PACKAGE_ROOT / rel).exists()]
    assert not missing, f"missing deliverable files: {missing}"

    brief = (PACKAGE_ROOT / "task/brief.md").read_text(encoding="utf-8")
    for keyword in ("背景与现象", "复现步骤", "接口与页面契约", "约束与排除项", "三轮反馈演进"):
        assert keyword in brief, f"brief.md missing section {keyword}"

    readme = (PACKAGE_ROOT / "README.md").read_text(encoding="utf-8")
    for keyword in ("场景", "目录树", "快速开始", "缺陷现象", "四件套索引", "配置载体与回滚值"):
        assert keyword in readme, f"workspace README missing section {keyword}"

    initial_service = (
        PACKAGE_ROOT / "initial/backend/src/main/java/com/b5/renewal/service/RenewalService.java"
    ).read_text(encoding="utf-8")
    reference_service = (
        PACKAGE_ROOT / "reference/backend/src/main/java/com/b5/renewal/service/RenewalService.java"
    ).read_text(encoding="utf-8")
    assert "@Transactional" not in initial_service
    assert "findByIdForUpdate" not in initial_service
    assert "@Transactional" in reference_service
    assert "findByIdForUpdate" in reference_service


def test_license_and_fictional_data_statement():
    text = (PACKAGE_ROOT / "LICENSE").read_text(encoding="utf-8")
    for keyword in (
        "MIT License",
        "作者自建",
        "授权范围",
        "虚构数据声明",
        "允许用于 AI 模型训练/评测",
        "无真实生产数据",
        "有效凭证",
        "个人隐私",
        "逐文件来源表",
    ):
        assert keyword in text, f"LICENSE missing {keyword!r}"

    for workspace in ("initial", "reference"):
        seed = (
            PACKAGE_ROOT / workspace / "backend/src/main/resources/db/migration/V2__seed.sql"
        ).read_text(encoding="utf-8")
        assert "虚构" in seed
        assert "RN-SEED-0001" in seed and "RN-SEED-0002" in seed
        assert seed.count("INSERT INTO") == 3


def test_no_hardcode_and_config_carrier_audit():
    result = subprocess.run(
        [sys.executable, str(VERIFIER_DIR / "audit_no_hardcode.py")],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, f"{result.stdout}\n{result.stderr}"
    assert "AUDIT_OK" in result.stdout
