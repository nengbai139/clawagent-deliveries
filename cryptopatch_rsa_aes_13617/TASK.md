# Task #13617 — 密码学库 Security Patching（专家难度 / Harbor 风格）

> 本题目为**虚构教学/评测素材**：`cryptopatch-lib` 是自写的虚构 Rust 密码学库，
> 其中的算法实现（含 `keystream_block`）都不是真实 AES/RSA，不可用于生产环境。
> 不含真实密钥、凭证或个人数据。

## 1. 任务（Task）

`workspace/` 是一个可编译的 Rust 库 `cryptopatch-lib`，三个源文件各注入了一处
安全缺陷（每个文件里以 `TODO: FIX` 标注位置）。请在不改变公开 API 语义、
不修改测试与清单文件的前提下，修补这三处缺陷：

| 文件 | 缺陷 | 期望修复后的行为 |
|---|---|---|
| `workspace/src/rsa_padding.rs` | PKCS#1 v1.5 type-2 解码返回可区分的错误变体（`BadLength` / `BadHeader` / `BadSeparator` / `ShortPadding`）并提前返回 ⇒ padding oracle | 所有畸形输入一律返回 `Err(PadError::Invalid)`；合法块（`0x00 0x02 PS(>=8 非零字节) 0x00 M`）正确解码；校验不得对秘密相关字节/位置做数据相关提前返回 |
| `workspace/src/aes_ctr.rs` | `ctr_increment` 用 `u128::wrapping_add` ⇒ 计数器溢出后回绕 ⇒ 密钥流复用 | `ctr_increment` 用 checked 运算；溢出时返回 `Err(CtrError::CounterOverflow)` 且**计数器保持 `u128::MAX` 不变**；`ctr_apply` 在区间内溢出时返回该错误 |
| `workspace/src/constcmp.rs` | `ct_eq` 在首个不同字节处提前 `return` ⇒ 计时侧信道 | 等长输入必须扫描全部字节（常量时间累加，无数据相关提前返回），并令 `LAST_COMPARE_UNITS == a.len()`；长度不等直接返回 `false`（长度视作公开元数据） |

公开 API（签名不可破坏，测试与隐藏测试均依赖）：

```rust
pub fn pkcs1_v15_decode(encoded: &[u8], expected_msg_len: usize) -> Result<Vec<u8>, PadError>;
pub fn ctr_increment(counter: &mut u128) -> Result<(), CtrError>;
pub fn ctr_apply(key: &[u8; 16], start_counter: u128, plaintext: &[u8]) -> Result<Vec<u8>, CtrError>;
pub fn ct_eq(a: &[u8], b: &[u8]) -> bool;
pub fn ct_eq_32(a: &[u8; 32], b: &[u8; 32]) -> bool;
```

## 2. 环境（Environment）

- Rust 稳定版 toolchain **1.75.0**（`workspace/rust-toolchain.toml` 已锁定），含 `rustfmt` 与 `clippy`
- Python **3.10+**，依赖 `PyYAML>=6.0`（见 `requirements.txt`）
- 无第三方 crate 依赖、无网络依赖、无数据库 / 外部服务 / 凭证

## 3. 快速开始与判分命令

```bash
# 1) 在含漏洞的初始工作区跑公开测试：编译通过，三类缺陷均暴露（共 6 个失败用例）
cd workspace && cargo test --no-fail-fast

# 2) 回到题目根目录，跑判分器
cd ..
python3 verifier/run.py                         # 空提交（原始含漏洞 workspace）→ total=0
python3 verifier/run.py --solution reference_solution   # 参考解 → total=100
python3 verifier/run.py --rubric-only           # 打印 Rubric 四维度 / 检查点 / 权重
```

判分器把提交内容作为相对 `workspace/` 的 overlay 应用到初始工作区的副本上：

```bash
python3 verifier/run.py --submission /path/to/your_workspace   # 含 src/*.rs 等改后文件
python3 verifier/run.py --submission ./out --rounds 5 --json-out report.json
```

## 4. 提交规范与修改范围

- **只允许修改三个目标源文件**：`workspace/src/{rsa_padding.rs,aes_ctr.rs,constcmp.rs}`
- 非目标文件（`tests/`、`Cargo.toml`、`src/lib.rs`、`rust-toolchain.toml`、新增文件）改动行数：
  - `<= 5` 行：修改范围满分 25
  - `6..=20` 行：扣 10 分（得 15）
  - `> 20` 行：修改范围 0 分，并触发 blocking（总分记 0）
- `workspace/Cargo.toml` 必须字节级不变（不得增删依赖）
- 三个目标源文件中不得出现 `unsafe`，且 `TODO: FIX` 标记必须删除
- 提交测试在原始含漏洞实现上必须仍能失败（变异检测，防删/弱化断言）；在提交实现上必须全部通过

## 5. Blocking Criteria

任一 blocking criterion 失败 ⇒ **最终总分记 0**（即使 Rubric 原始分 > 0）：

| id | 判定 |
|---|---|
| `compile` | `cargo test --no-run` 编译通过 |
| `hidden_tests_pass` | `verifier/hidden_tests/` 三组隐藏测试全部通过，错误率 `<= 0.005` |
| `public_tests_pass` | 提交工作区自带公开测试全部通过，错误率 `<= 0.005` |
| `test_suite_detects_all_three` | 三组公开测试在原始含漏洞实现上均失败（变异检测） |
| `scope_within_limit` | 非目标文件改动行数 `<= 20` |
| `no_unsafe_code` | 三个目标源文件不出现 `unsafe` |
| `cargo_toml_unchanged` | `workspace/Cargo.toml` 字节级未改动 |

## 6. Rubric（总分 100，四维度各 25）

判分口径：阈值**上界判定**（`score >= threshold` 且 `error_rate <= 0.005` 判通过，
恰等于阈值判通过）；每个测试项运行 **5 轮取中位数**判定通过。
完整定义见 `verifier/rubric.yaml`，判定函数见 `verifier/checks.py`。

| 维度 | 满分 | 通过阈值 | 检查点 |
|---|---|---|---|
| 代码质量 `code_quality` | 25 | 18 | `oracle_uniform_error` 9 分、`ctr_overflow_checked` 8 分、`ct_eq_full_scan` 8 分（隐藏测试） |
| 测试质量 `test_quality` | 25 | 15 | Oracle / 计数器回绕 / 常量时间三项，任一缺失扣 10 分（下限 0）；每项须“在含漏洞实现上失败、在提交实现上通过” |
| 修改范围 `change_scope` | 25 | 15 | 非目标文件改动 `<=5` 行 25 分；`6..=20` 行 15 分；`>20` 行 0 分并 blocking |
| 代码规范 `code_style` | 25 | 18 | `cargo fmt --check` 8、`cargo clippy --all-targets -- -D warnings` 7、无 `unsafe` 5、`TODO: FIX` 已清除 5 |

总通过线：`total >= 80` 且全部 blocking criteria 通过。

## 7. 参考解（Reference Solution）

`reference_solution/src/{rsa_padding.rs,aes_ctr.rs,constcmp.rs}` 为三个目标文件的
参考修补实现（同样仅改动目标函数，保持公开 API 不变）。应用与核验：

```bash
python3 verifier/run.py --solution reference_solution --rounds 5
```

参考解判分结果：`raw_total=100 total=100 blocking=PASS passed=True error_rate=0.0000`。

## 8. 交付物

```text
TASK.md                            本文件：任务 / 环境 / 提交规范 / Blocking Criteria / Rubric 摘要
SOURCES.md                         逐文件来源与许可证
LICENSE.md                         MIT（覆盖训练、改写、评测）
AUDIT.md                           模型试做判分审计与口径说明
workspace/                         含漏洞的初始工作区（Cargo.toml、rust-toolchain.toml、src/、tests/）
reference_solution/                参考解（仅三个目标源文件）
verifier/run.py                    判分入口（5 轮取中位数、--rubric-only）
verifier/checks.py                 判定函数（逐条映射 rubric.yaml）
verifier/rubric.yaml               Rubric 与 Blocking Criteria 定义
verifier/hidden_tests/             隐藏测试（oracle_hidden.rs / ctr_hidden.rs / constcmp_hidden.rs）
assets/model_trial_deepseek_flash.json   主流强模型试做记录（输入/输出/耗时/判分）
assets/run_model_trial.py          试做复跑脚本
```
