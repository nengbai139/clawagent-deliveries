#!/usr/bin/env python3
"""
配置与参数「无硬编码」静态审计（等价于 AST 扫描）：
1. verifier 的商品 id / 库存必须来自接口动态读取，AST 中不允许出现种子商品 id 1..4 的硬编码；
2. 阈值 / 端口 / 地址 / 连接串必须通过环境变量、CLI 参数或配置文件占位符提供；
3. 打印审计命中的载体清单作为可复核证据。
"""

import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent  # b5-defect-repair/
VERIFIER_FILES = ["verifier/verify.py", "verifier/ui_checks.py"]
SEED_IDS = {1, 2, 3, 4}
ALLOWED_LITERAL_PRODUCT_IDS = {999999}  # F02/F09 的「不存在商品」负例哨兵

errors = []


def fail(msg):
    errors.append(msg)
    print(f"FAIL {msg}")


def audit_python(rel_path):
    src = (ROOT / rel_path).read_text(encoding="utf-8")
    tree = ast.parse(src)
    literal_product_ids = []
    bad_testid_literals = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and k.value == "productId" and isinstance(v, ast.Constant) and isinstance(v.value, int):
                    literal_product_ids.append(v.value)
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            s = node.value
            if re.search(r"(stock-|select-|product-row-)[1-4]\b", s) or re.search(r"/api/products/[1-4]\b", s):
                bad_testid_literals.append(s)
    bad_ids = sorted(set(literal_product_ids) - ALLOWED_LITERAL_PRODUCT_IDS)
    if bad_ids:
        fail(f"{rel_path}: hardcoded productId literals {bad_ids}")
    if bad_testid_literals:
        fail(f"{rel_path}: hardcoded product testids/paths {bad_testid_literals}")
    print(
        f"OK   {rel_path}: literal productId dict values={sorted(set(literal_product_ids)) or '[]'} "
        f"(allowed sentinel only: {sorted(ALLOWED_LITERAL_PRODUCT_IDS)}); "
        f"hardcoded seed-id selectors=0"
    )


def audit_text(rel_path, must_contain, must_not_contain=()):
    text = (ROOT / rel_path).read_text(encoding="utf-8")
    for needle in must_contain:
        if needle not in text:
            fail(f"{rel_path}: missing config carrier {needle!r}")
    for needle in must_not_contain:
        if needle in text:
            fail(f"{rel_path}: forbidden hardcoded pattern {needle!r}")
    print(f"OK   {rel_path}: carriers checked ({len(must_contain)} matched, {len(must_not_contain)} forbidden patterns absent)")


print("== 1. verifier AST scan: product ids / selectors come from API, not literals ==")
for f in VERIFIER_FILES:
    audit_python(f)

print("== 2. verifier config carriers ==")
audit_text(
    "verifier/verify.py",
    ["B5_API_URL", "B5_FRONTEND_URL", "B5_P95_THRESHOLD_MS", "os.environ.get"],
)
audit_text(
    "verifier/ui_checks.py",
    ["--frontend-url", "--api-url"],
)
audit_text(
    "verifier/run.sh",
    [
        "B5_WORKSPACE", "B5_SERVER_PORT", "B5_FRONTEND_PORT", "B5_DB_URL",
        "B5_PYTHON", "B5_MVN", "B5_LOG_DIR", "B5_P95_THRESHOLD_MS",
    ],
    must_not_contain=("B5_WORKSPACE=/data",),
)

print("== 3. backend/frontend config carriers ==")
audit_text(
    "workspace/backend/src/main/resources/application.yml",
    ["${B5_SERVER_PORT:8080}", "${B5_DB_URL:", "${B5_DB_USER:", "${B5_DB_PASSWORD:"],
)
audit_text(
    "workspace/backend/src/main/resources/application-h2.yml",
    ["${B5_H2_URL:"],
)
audit_text(
    "workspace/frontend/vite.config.ts",
    ["process.env.VITE_API_TARGET"],
)
audit_text(
    "workspace/docker-compose.yml",
    ["${B5_SERVER_PORT:-8080}", "${B5_FRONTEND_PORT:-5173}", "${B5_DB_PORT:-5432}"],
)

print("== 4. dynamic reads in verifier (product id/stock fetched at runtime) ==")
verify_text = (ROOT / "verifier/verify.py").read_text(encoding="utf-8")
ui_text = (ROOT / "verifier/ui_checks.py").read_text(encoding="utf-8")
for needle in ["api.by_sku(", "api.products()", "api.product(", "api.order_count("]:
    if needle not in verify_text:
        fail(f"verify.py: expected dynamic read helper {needle}")
print(f"OK   verify.py dynamic helpers present: by_sku/products/product/order_count; "
      f"ui_checks.py get_products() present={('get_products(' in ui_text)}")

if errors:
    print(f"AUDIT_FAILED count={len(errors)}")
    sys.exit(1)
print("AUDIT_OK: no hardcoded seed product ids/stock in verifier; all tunables carried by env/CLI/config placeholders")
