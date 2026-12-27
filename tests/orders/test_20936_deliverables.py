"""订单 20936 交付物结构与合规性测试（Python 标准库 unittest，无第三方依赖）。"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


class TestDeliverables(unittest.TestCase):
    def test_deliverables_complete(self) -> None:
        """验收标准 1：任务说明、初始 workspace、参考解、verifier 齐全且相互隔离。"""
        required = [
            "flutter_workspace/README.md",
            "flutter_workspace/pubspec.yaml",
            "flutter_workspace/assets/data/sessions.json",
            "flutter_workspace/lib/models/session.dart",
            "flutter_workspace/lib/api/mock_api_client.dart",
            "flutter_workspace/lib/pages/session_list_page.dart",
            "flutter_workspace/lib/pages/session_detail_page.dart",
            "reference/pubspec.yaml",
            "reference/lib/pages/session_list_page.dart",
            "reference/lib/pages/session_detail_page.dart",
            "reference/lib/filters/session_filter.dart",
            "reference/assets/data/sessions.json",
            "reference/test/session_model_test.dart",
            "reference/test/session_filter_test.dart",
            "reference/test/session_list_page_test.dart",
            "verifier/run_verifier.dart",
            "verifier/verifier_test.dart",
            "verifier/REVIEW.md",
            "verifier/pubspec.yaml",
            "alternatives/alt_correct/pubspec.yaml",
            "alternatives/alt_correct/lib/pages/session_list_page.dart",
            "LICENSE.sources.md",
            "docs/orders/20936.md",
        ]
        missing = [p for p in required if not (REPO / p).is_file()]
        self.assertEqual(missing, [], f"缺少交付文件: {missing}")

        seed = json.loads((REPO / "flutter_workspace/assets/data/sessions.json").read_text(encoding="utf-8"))
        self.assertEqual(len(seed), 12)
        self.assertEqual(len({row["id"] for row in seed}), 12)
        self.assertTrue(any(row.get("deviceType") is None for row in seed))
        self.assertTrue(any(row.get("viewportWidth", 0) > 10000 for row in seed))

        # 初始 workspace 不能混入参考解 / verifier
        skeleton = (REPO / "flutter_workspace/lib/pages/session_list_page.dart").read_text(encoding="utf-8")
        self.assertIn("TODO", skeleton)
        self.assertNotIn("SliverGridDelegate", skeleton)
        self.assertFalse((REPO / "flutter_workspace/verifier").exists())
        self.assertFalse((REPO / "flutter_workspace/reference").exists())
        reference = (REPO / "reference/lib/pages/session_list_page.dart").read_text(encoding="utf-8")
        self.assertIn("SliverGridDelegate", reference)

    def test_verifier_structure_and_anti_gaming_rules(self) -> None:
        """验收标准 3/4：verifier 分组、反规避规则与多解矩阵存在。"""
        verifier = (REPO / "verifier/verifier_test.dart").read_text(encoding="utf-8")
        runner = (REPO / "verifier/run_verifier.dart").read_text(encoding="utf-8")
        for group in ("[功能]", "[回归]", "[边界]"):
            self.assertIn(group, verifier)
            self.assertIn(group, runner)
        for function in (
            "functional01SeedAndModelContract",
            "functional02ListRendersTwelveSeedSessions",
            "functional05FilterByTimeRange",
            "functional06NavigateToDetailAndRenderFields",
            "functional09OrientationAndSafeArea",
            "functional10AntiGamingCustomFixture",
            "functional11PerformanceP95",
            "regression01SeedRecordsIncludingInvalidPreserved",
            "boundary01ExactBreakpoints",
            "boundary05TimeRangeInclusiveCutoff",
        ):
            self.assertIn(function, verifier)
        # 反规避：固定返回被自定义夹具拦截；跳过断言 / 用例数量不足判失败
        self.assertIn("rawJson", verifier)
        self.assertIn("skipped", runner)
        self.assertIn("_expectedCheckCount", runner)
        self.assertIn("const int _expectedCheckCount = 22;", runner)
        # 多解兼容 + 缺陷样例目录
        self.assertTrue((REPO / "alternatives/alt_correct/lib/pages/session_list_page.dart").is_file())
        for defect in (
            "defects/fixed_return",
            "defects/bad_breakpoints",
            "defects/drop_invalid",
            "defects/no_safe_area",
            "defects/fake_target_tests",
        ):
            self.assertTrue((REPO / defect / "pubspec.yaml").is_file(), defect)

    def test_license_sources_complete(self) -> None:
        """验收标准 5：来源与授权说明逐项覆盖，且无生产数据/凭证/隐私。"""
        license_text = (REPO / "LICENSE.sources.md").read_text(encoding="utf-8")
        self.assertIn("sessions.json", license_text)
        self.assertIn("LICENSE.sources.md", license_text)
        self.assertIn("BSD-3-Clause", license_text)
        self.assertIn("Apache-2.0", license_text)
        self.assertIn("MIT", license_text)
        self.assertIn("CC0-1.0", license_text)
        self.assertIn("AI 训练", license_text)
        self.assertIn("不含真实生产数据", license_text.replace("**", ""))

        # 种子数据合规扫描：无邮箱、手机号、私钥、常见云凭证
        seed_text = (REPO / "flutter_workspace/assets/data/sessions.json").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", seed_text))
        self.assertIsNone(re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", seed_text))

        forbidden_patterns = [
            r"AKIA[0-9A-Z]{16}",
            r"BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY",
            r"sk-[A-Za-z0-9]{20,}",
            r"(?i)password\s*[:=]\s*['\"][^'\"]{6,}['\"]",
        ]
        scanned = 0
        for root_name in ("flutter_workspace", "reference", "alternatives", "defects", "verifier"):
            root = REPO / root_name
            if not root.exists():
                continue
            for path in root.rglob("*"):
                if not path.is_file() or ".dart_tool" in path.parts or "build" in path.parts:
                    continue
                if path.suffix not in {".dart", ".json", ".yaml", ".md"}:
                    continue
                scanned += 1
                text = path.read_text(encoding="utf-8", errors="ignore")
                for pattern in forbidden_patterns:
                    self.assertIsNone(
                        re.search(pattern, text),
                        f"{path.relative_to(REPO)} 命中禁止模式 {pattern}",
                    )
        self.assertGreater(scanned, 20)


if __name__ == "__main__":
    unittest.main()
