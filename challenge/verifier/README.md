# verifier 说明

独立黑盒验证器：只通过 HTTP 与无头浏览器（Playwright Chromium）观察被测实现，不读取被测代码的变量名或内部结构；唯一例外是 package 级 P06 用 `acorn` AST 扫描参考解的配置读取（证明无硬编码）。

## 运行

```bash
# 在仓库根目录
bash challenge/verifier/check.sh
# 或
cd challenge/verifier && bash check.sh
```

`check.sh` 会自动完成：

1. 在 `verifier/` 安装依赖（`playwright`、`acorn`、`acorn-jsx`）；若本机未下载 Chromium，则运行 `npx playwright install chromium`。
2. 在 `workspace/`、`reference/` 与 `verifier/.tmp/<variant>` 安装依赖并 `npm run build`（依赖同一份 `node_modules`，不重复下载）。
3. 依次运行 6 个用例并生成 `verifier/reports/*.json`：
   - `package`：P01–P06（路径齐全、workspace/reference 隔离、SOURCES 覆盖、编排、TASK 口径、AST 配置/硬编码扫描）
   - `reference`（端口 4310）：应 20/20 PASS
   - `alt-correct`（端口 4320）：另一种独立实现，应 20/20 PASS
   - `workspace`（端口 4330）：初始不完整实现，应 FAIL
   - `no-responsive`（端口 4340）：去掉 768px 断点与媒体查询，应 FAIL（U04/U05/U07/U08）
   - `hardcoded-seed`（端口 4350）：参考解去掉 `SEED_DIR` 环境变量支持（check.sh 运行时打补丁生成），应 FAIL（S10/U10）
4. 由 `summarize.mjs` 核对对照矩阵并输出 `catalog: 26 checks; uncovered: 0` 与 `overall: PASS`。

## 环境与端口

- Node.js >= 18（本机实测 `v26.13.1` / npm `11.20.0`），Ubuntu 24.04 arm64。
- 被测应用统一由 verifier 以 `PORT=<4310+> HOST=127.0.0.1 SEED_DIR=<dir>` 启动；默认端口可用 `PORT_BASE=4410` 覆盖。
- 审计报告写入 `verifier/reports/`，临时构建位于 `verifier/.tmp/`，均已在 `.gitignore` 中忽略。
- 若沙箱无 root 且缺少 Chromium 所需共享库（`libatk`/`libgbm`/`libasound` 等），`check.sh` 会用 `apt-get download` + `dpkg-deb -x` 解到 `verifier/.browser-libs/` 并通过 `LD_LIBRARY_PATH` 使用，不修改系统目录。

## 断言编号

| 编号 | 覆盖点 |
|---|---|
| P01–P06 | 交付物齐全、workspace/参考解隔离、SOURCES 授权、编排与变体、TASK 契约、AST 无硬编码 |
| S01–S02 | 15s 健康检查/版本环境变量；静态资源、SPA 回退、未知 API 404 JSON |
| S03–S05 | 会话/轨迹列表公开字段白名单、排序、过滤、404/400 错误分支 |
| S06–S07 | POST 201/Location/track_id 自增/默认字段；校验失败不消耗 id 不落库；非法 JSON 与超大 body |
| S08 | 核心接口 3 轮回归（中位数耗时）与数据一致性 |
| S09 | 20 次 `GET /api/sessions`：P95 = 排序后第 19 个 ≤ 800ms，错误率 0 |
| S10 | 临时 `SEED_DIR` 哨兵种子 + `APP_VERSION` / `MAX_TITLE_LENGTH` / `MAX_DURATION_MIN` 环境变量覆盖 |
| U01–U03 | 桌面 1280x800 布局、会话↔轨迹联动、表单 400 报错与 201 入列/清空标题 |
| U04 | 断点边界 768px 桌面 / 767px 移动 |
| U05–U08 | 移动 375/320 抽屉（打开/遮罩/Esc/选会话/关闭按钮/aria-expanded）、表单提交与刷新保持、resize 切换、无横向溢出 |
| U09 | 接口失败展示 `role=alert`，不白屏 |
| U10 | 哨兵种子在页面端同样渲染（防前端硬编码） |
