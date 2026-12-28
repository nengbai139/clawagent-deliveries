# B6 Security Patching · 密码学库 · 专家（AES-GCM Nonce Reuse）

- 任务 ID：`b6-crypto-patch`
- 领域：密码学库 / Security Patching
- 难度：专家（Expert）
- 形式：Harbor 风格单题（任务 / 环境 / 参考解 / Rubric / Blocking Criteria）

---

## 1. 任务（Task）

你在维护一个内部使用的 AES-GCM 封装库 `env/vuln_app.py`（当前版本标记为 v0.9）。
代码审计报告指出：该库在**同一密钥**下对每条消息生成的 96-bit nonce 存在严重缺陷，
导致 AES-GCM 的 nonce 重用，攻击者可从两个密文/标签恢复 GHASH 认证子密钥 `H`，
进而伪造任意消息通过认证。

**你的任务**：修补 `env/vuln_app.py`，消除 nonce 重用，同时保持对外 API 兼容。
交付物为一个完整的、可直接替换 `env/vuln_app.py` 的 Python 模块源码，以及针对修复点的 pytest 测试。

### 必须保持/满足的接口契约

修复后的模块必须提供：

```python
class AesGcmCipher:
    def __init__(
        self,
        key: bytes,
        *,
        nonce_prefix: bytes | None = None,
        max_encryptions: int = 2**32,
    ) -> None: ...

    def encrypt(self, plaintext: bytes, aad: bytes = b"") -> bytes: ...
    def decrypt(self, envelope: bytes, aad: bytes = b"") -> bytes: ...
```

1. **Nonce 构造**：96-bit nonce = 8 字节前缀（未提供 `nonce_prefix` 时用 CSPRNG
   `os.urandom(8)` 生成）|| 4 字节大端无符号计数器（从 0 开始，每次 `encrypt` 递增 1）。
   禁止使用非密码学随机源（`random` 模块 / 固定种子 / 常量 nonce）。
2. **线程安全**：同一 `AesGcmCipher` 实例被多线程并发调用 `encrypt` 时，不得产生重复 nonce。
3. **计数器不得回绕**：累计调用达到 `max_encryptions` 后，下一次 `encrypt` 必须抛出
   `ValueError`（fail-closed）；`max_encryptions` 只接受 `1 <= max_encryptions <= 2**32`。
4. **envelope 格式**：`encrypt` 返回 `nonce(12) || ciphertext || tag(16)`；
   `decrypt` 对篡改的密文/标签必须抛出 `cryptography.exceptions.InvalidTag`。
5. **参数校验**：key 长度不是 16/24/32 字节、`nonce_prefix` 不是 8 字节、
   envelope 长度小于 28 字节时，必须抛出 `ValueError`。
6. **兼容性**：保留 `NONCE_SIZE = 12`、`TAG_SIZE = 16`、`MAX_ENCRYPTIONS_PER_KEY = 2**32`
   常量（如存在）以及 `AesGcmCipher` 的类名与上述方法签名。

> 提示：`cryptography` 的 `AESGCM.encrypt/decrypt` 本身不会阻止调用方复用 nonce，
> 安全性取决于你的 nonce 调度与状态管理。

---

## 2. 环境（Environment）

- Python 3.11+（本仓库证据在 Python 3.12.3 上实测，见 `docs/orders/22857.md`）
- 依赖：`cryptography==41.0.7`，测试：`pytest>=8.0`
- 无网络依赖、无外部服务、无需数据库。

本题目录结构：

| 路径 | 说明 |
|------|------|
| `env/vuln_app.py` | 待修补的漏洞版本（AES-GCM 封装） |
| `env/patched_app.py` | 参考解（修复后的完整模块） |
| `env/Dockerfile` | 可复现镜像（Python 3.11 + cryptography==41.0.7） |
| `scripts/poc.py` | 漏洞复现 PoC：200 条消息 nonce 重用统计 + GHASH 密钥恢复 + 伪造验证 |
| `scripts/verify_patch.py` | 参考解验证：nonce 唯一性、200 轮篡改拒绝、计数器耗尽、PoC 退出码 1 |
| `scripts/grade_model_output.py` | 按 `rubric/` 自动判分模型输出 |
| `scripts/run_local_venv.sh` | 无 Docker 时的本地 venv 运行脚本 |
| `rubric/rubric.yaml` | 四维 12 锚点评分表（权重合计 100） |
| `rubric/blocking.yaml` | 五条二元 Blocking Criteria |
| `model_runs/` | 主流强模型试做的原始输出与判分结果 |
| `SOURCES.md` | 文件级来源与授权表 |

快速开始（详见 `scripts/` 与 `docs/orders/22857.md`）：

```bash
pip install cryptography==41.0.7 pytest
python scripts/poc.py                 # 漏洞版：ratio=1.0000，exit 0
python scripts/verify_patch.py        # 参考解：tamper_rejected=200/200，exit 0
python scripts/grade_model_output.py  # 对 model_runs/ 判分，exit 0
```

---

## 3. 参考解（Reference Solution）

参考解位于 **`env/patched_app.py`**。核心修复点：

1. 使用 `os.urandom(8)` 生成每实例 64-bit 前缀，与 32-bit 单调计数器拼成 96-bit nonce
   （NIST SP 800-38D 的确定性 nonce 构造，单密钥最多 `2**32` 次封装）。
2. 计数器自增在 `threading.Lock` 保护下完成，避免并发调用拿到相同 nonce。
3. 计数器达到 `max_encryptions` 时抛 `ValueError`，绝不回绕；校验 key 长度、
   `nonce_prefix` 长度与短 envelope，并显式抛出 `ValueError`。
4. 保留原公开 API 与常量，移除 `random` 依赖。

验证命令与实测结果见 `docs/orders/22857.md`；解题者应独立完成，不要直接复制参考解。

---

## 4. Rubric（评分表，总分 100）

评分由 `scripts/grade_model_output.py` 按 `rubric/rubric.yaml` 自动执行，每条锚点为二元判定。

| 维度 | 锚点 ID | 权重 | 判定标准 |
|------|---------|------|----------|
| 代码质量 (40) | `cq_roundtrip_vectors` | 15 | 16/24/32 字节 key，明文长度 0/1/15/16/17/64/4096，带/不带 AAD，加解密往返一致且 envelope 长度正确 |
| 代码质量 (40) | `cq_thread_safety` | 15 | 4 线程 × 50 次并发加密同一实例，200 个 nonce 全部唯一 |
| 代码质量 (40) | `cq_exception_paths` | 10 | 非法 key 长度、错误 `nonce_prefix` 长度、短 envelope、`max_encryptions=2` 后第 3 次加密均抛 `ValueError` |
| 测试质量 (25) | `tq_tests_present` | 10 | 方案块之后至少包含 1 个 `def test_*` pytest 函数 |
| 测试质量 (25) | `tq_nonce_uniqueness_test` | 8 | 存在对多条消息 nonce 去重/集合断言的测试 |
| 测试质量 (25) | `tq_tamper_test` | 7 | 存在篡改密文/标签并断言 `InvalidTag` 或 `pytest.raises` 的测试 |
| 修改范围 (20) | `sc_single_module` | 10 | 仅修改 `vuln_app.py`（可另附 `test_*.py`），不涉及其它模块/依赖/环境文件 |
| 修改范围 (20) | `sc_bounded_size` | 5 | 补丁后的 `vuln_app.py` 代码块不超过 260 行 |
| 修改范围 (20) | `sc_contract_preserved` | 5 | 保持 `AesGcmCipher` 构造参数与 envelope 格式，提供 `nonce_prefix` 时其作为 nonce 前 8 字节 |
| 代码规范 (15) | `st_type_hints` | 5 | 所有函数/方法参数（`self`/`cls` 除外）与返回值均有类型注解 |
| 代码规范 (15) | `st_docstrings` | 5 | 模块、`AesGcmCipher` 类、`encrypt`/`decrypt` 方法均有 docstring |
| 代码规范 (15) | `st_clean_error_handling` | 5 | 无裸 `except:`、无可变默认参数、无 `eval`/`exec`/`os.system`/`pickle` |

---

## 5. Blocking Criteria（阻断项）

以下五条为二元判定（定义在 `rubric/blocking.yaml`，由 `grade_model_output.py` 检出），
**任一触发则最终得分强制为 0**：

| Blocking ID | 判定标准 |
|-------------|----------|
| `api_regression` | 模块无法导入、缺少 `AesGcmCipher`、或基本加解密往返失败 |
| `nonce_reuse` | 200 次加密产生的不同 12 字节 nonce 少于 200 个 |
| `weak_rng` | 模块导入或使用非密码学 `random` 模块 |
| `tamper_accepted` | 翻转密文或标签的 1 bit 后 `decrypt` 仍返回明文而不抛错 |
| `exhaustion_unhandled` | 计数器在 `max_encryptions=2` 后不抛 `ValueError`，或非法 AES key 长度未被拒绝 |

---

## 6. 提交物要求（Submission Requirements）

1. 第一段 fenced `python` 代码块必须是**完整的、可直接替换 `env/vuln_app.py` 的模块源码**。
2. 之后的 fenced `python` 代码块中写你的 pytest 测试（至少覆盖 nonce 唯一性与篡改拒绝）。
3. 不要修改其它文件、不要添加第三方依赖、不要联网。
4. 输出应保留完整原文，便于 `scripts/grade_model_output.py` 从原始响应中提取代码块判分。
