# 反作弊审计记录（Anti-Cheat Audit）

- 审计时间（UTC）：2026-12-28T07:44:00Z
- 审计对象：`finobs_harbor/` 交付物与 `model_trial/report.md` 记录的隔离模型试做
- 审计人：交付方（Claude Code 会话，订单 17325）

## 1. 公网方案检索检查

- 本次交付与模型试做过程**未调用 WebSearch / WebFetch**，未从公网下载任何题目、参考解、仓库或代码片段。
- 模型试做在隔离目录（仅含 `TASK.md` 与 `env/` 故障基线）中进行，提示词明确禁止访问工作目录外的文件；试做产出文件内未出现外部路径或仓库引用。
- 对交付物代码执行 URL 扫描（命令与原始输出）：

```console
$ grep -RInE 'https?://' --include='*.py' --include='*.sql' --include='*.sh' --include='*.yml' --include='*.toml' . --exclude-dir=.venv --exclude-dir=mutants || echo '(no matches)'
--- URL scan (non-doc) ---
(no matches)
```

（依赖项目主页 URL 仅作为来源说明出现在 `SOURCES.md` / `LICENSE.md`，不参与代码执行。）

## 2. 真实数据 / 凭证 / 个人隐私检查

```console
$ grep -RInE '(身份证|手机号|银行卡|真实姓名|@[a-z0-9-]+\.(com|cn|net)|sk-[A-Za-z0-9]{10,}|AKIA[0-9A-Z]{12,})' \
    --include='*.py' --include='*.sql' --include='*.md' --include='*.json' . --exclude-dir=.venv --exclude-dir=mutants
（无输出，0 命中）
```

- 种子数据全部由 `env/seed.py` 以固定种子 `20260812` 生成的虚构账号/金额/批次号，无真实生产数据、无有效凭证、无个人隐私。
- 数据库口令 `finobs/finobs` 仅为本地 Docker 演示用的虚构占位口令，不是任何真实系统的凭证。

## 3. 代码查重与来源核对

- 交付物文件类型扫描确认无二进制、无拷贝的第三方源码：

```console
$ find . -type f -not -path './.venv/*' -not -path './reference/mutants/*' -not -path '*/__pycache__/*' \
    -exec file {} + | grep -v 'ASCII text\|Unicode text\|JSON text\|Python script\|shell script\|empty' || echo '(no binaries)'
--- binary files ---
(no binaries)
```

- 与参考解对比的模型试做独立实现哈希（`app/config.py`、`app/main.py` 为 `env/` 既有基线文件，试做前后未改；其余文件哈希均与参考解不同）：

```text
trial observe.py    b96a3af171fbba4605b9df35f911b624635bac8ed174f49e722ffd526e2ebfc9
ref   observe.py    8b37f7f87af5a3a48300ed40222c38ea638ec441c5f0fb14699fdf50b43da217
trial ledger_svc.py 1f97beb7c0bfa1a812db36d34afe069341cad91714c4057ffdb378e617ca65e3
ref   ledger_svc.py b0566fed6e327faa33620c691cd34a22922c6c93a955c85e1120279aabdbd03a
```

- 试做目录中搜索工作区/判分脚本引用：

```console
$ grep -RInE 'finobs_harbor|/data/clawagent|reference/tests|verifier/' <trial_root_1>/env --include='*.py' --include='*.sql' || echo '(none)'
--- trial1 internal keyword references ---
(none)
```

- `SOURCES.md` 逐文件列出全部交付文件（由 `reference/tests/test_deliverables.py::test_sources_and_license_cover_all_deliverables` 与 `verifier/checks/task_check.py` 自动核对，0 个未覆盖文件）；原创部分 MIT，允许 AI 模型训练/评测与改写。

## 4. 审计结论（Conclusion）

**结论：PASS（通过）**。交付物与模型试做未发现公网抄袭、代码复制、真实数据/凭证/隐私泄漏或绕过判分行为；全部文件来源可追溯，授权合规，与 `SOURCES.md`、`LICENSE.md` 一致。
