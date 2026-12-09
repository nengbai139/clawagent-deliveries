# OWASP Top 10（2021）安全自测清单与结果

自测范围：订单 1804「数据安全与合规模块」（`app/security/`、`app/api/vault.py`、`app/api/compliance.py`）。
自测方式：源码审查 + 单元测试（`tests/security/`）+ 人工构造恶意输入。结论：无未处理高危项。

| # | OWASP Top 10（2021） | 本模块控制 | 自测结果 | 对应测试 / 文件 |
|---|---|---|---|---|
| A01 | 访问控制失效 | RBAC 依赖项 + 城市/站点数据范围；越权返回 404（不泄露存在性）；detokenize / 导出须审批 | 通过：跨城市/跨站点被拒，每个角色有用例 | `app/security/rbac.py`、`tests/security/test_rbac.py` |
| A02 | 加密失败 | 字段级 AES-256-GCM；密钥版本随密文；KMS 可替换、密钥与数据分离、支持轮换 | 通过：直查库表无明文；轮换后旧数据可解密 | `app/security/tokenizer.py`、`app/security/vault.py`、`tests/security/test_vault.py` |
| A03 | 注入 | 全部数据库访问走 SQLAlchemy 参数化；无字符串拼 SQL | 通过：ORM 参数化，未发现拼接点 | `app/security/models.py`、各 service 用 `select(...)` |
| A04 | 不安全设计 | 最小必要收集；进大模型前先脱敏；录用/淘汰由人确认（不在本模块内，但接口只暴露掩码） | 通过 | `app/security/anonymizer.py` |
| A05 | 安全配置错误 | 生产缺迁移/密钥即拒绝启动（fail-closed）；KMS 后端从环境变量读取 | 通过 | `app/core/db.py::require_migrated`、`app/security/vault.py::build_kms` |
| A06 | 脆弱/过时组件 | 依赖扫描（许可证白名单 + pip-audit） | 通过：无 GPL/AGPL；见 `reports/dependency_scan.md` | `scripts/scan_dependencies.py` |
| A07 | 认证/会话失败 | 员工端 Bearer JWT；求职者端会话令牌（契约，本模块消费） | 通过：无令牌即 401 | `app/api/deps.py::get_current_employee` |
| A08 | 软件与数据完整性失效 | 审计日志哈希链防篡改；篡改任一行可定位 | 通过 | `app/security/audit.py`、`scripts/verify_audit_chain.py`、`tests/security/test_audit_chain.py` |
| A09 | 安全日志/监控失败 | 查看/修改/导出/删除/配置变更全量审计；异常告警（短时间大量查看/导出） | 通过 | `app/security/audit.py::record_audit`、`detect_anomalies` |
| A10 | SSRF | 本模块无外呼请求（大模型调用在任务 1，文本送入前先脱敏） | 不适用/通过 | `app/security/anonymizer.py` |
