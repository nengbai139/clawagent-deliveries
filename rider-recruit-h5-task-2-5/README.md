# 骑手招聘 Agent 化信息收集平台 · 任务 2/5：求职者端 H5 / 小程序

ClawHunt #1807 交付。AI 招聘助手的**求职者端**：渠道入口 → 告知同意 → 7 项报名 → 政策问答（带出处）→ 站点推荐 → 选时段预约 → 结果页；外加个人信息自助（查看/更正/下载副本/撤回授权）与转人工出口。

- **H5**：React 18 + TypeScript + Vite（`web/`）
- **小程序**：Taro 4 同源出微信小程序（`miniprogram/`，加分项）
- **本地 mock**：FastAPI（`mock/`），覆盖任务 1 会话、任务 3 预约、任务 5 同意与权利、保险箱
- **只含合成数据**，不含任何真实个人信息；送入模型的文本先脱敏（姓名/手机号只存 token）

---

## 快速开始（一条命令）

```bash
docker compose up          # mock :8000 + H5 :5173
# 打开 http://127.0.0.1:5173/?source_channel=poster_001
```

不用 Docker 时：

```bash
# 终端 1：mock 服务
python3 -m uvicorn mock.app:app --host 127.0.0.1 --port 8000
# 终端 2：H5
cd web && npm install && npm run dev
```

### 一条命令跑全部验证

```bash
./scripts/verify.sh
```

依次跑：mock 契约测试（pytest）→ `tsc` + `vite build` → Playwright E2E（含 4G 首屏与 375/390/414 三宽度截图）。
E2E 首次需要装浏览器：`cd web && npx playwright install chromium`。

### 本地依赖与版本

| 组件 | 版本 | 说明 |
|---|---|---|
| Python | 3.9+（开发用 3.9.6，镜像 3.12） | mock 服务 |
| FastAPI | 0.115.6（镜像） / 0.124.4（本地开发） | mock 服务 |
| uvicorn | 0.34.0（镜像） | ASGI 服务器 |
| Node | 22（镜像）/ 26.12.1（本地开发） | 前端构建 |
| React | 18.3.1 | H5 |
| Vite | 5.4.21 | 构建 |
| TypeScript | 5.6.3 | 类型检查 |
| Playwright | 1.66.1 | E2E |

---

## 验收标准逐条对应

| # | 验收标准 | 对应实现 | 验证 |
|---|---|---|---|
| 0 | 成果优先：投标与交付都带可运行成果 | 本仓库；`docker compose up` 即可启动 | `scripts/verify.sh` |
| 1 | 一条命令启动 H5 + mock，走完 渠道入口→同意→7 项报名→政策问答→选站点→预约→结果页 | `web/src/pages/*`、`mock/app.py` | `web/e2e/flow.spec.ts::AC1` |
| 2 | 不勾选同意无法开始；拒绝同意的出口可用；同意版本与时间按契约提交 | `ConsentPage.tsx`（勾选框 + 拒绝出口 + `tel:` 链接）、`POST /api/v1/consents` | `flow.spec.ts::AC2`（拦截请求核对 `version`/`at`/`source_channel`） |
| 3 | AI 身份标识每一屏都可见 | `App.tsx` 的 `AiBanner`（sticky 顶部栏，含「转人工」） | `flow.spec.ts::AC3`（逐路由断言） |
| 4 | 个人信息自助四项可用；撤回授权后前端清空本地缓存与会话 | `MePage.tsx` + `GET/PATCH /api/v1/me`、`/me/export`、`/me/revoke` | `flow.spec.ts::AC4` |
| 5 | 375/390/414 三宽度无错位；系统字体 150% 不溢出（附截图） | `styles.css`（弹性布局 + `overflow-wrap` + `max-width` 约束） | `flow.spec.ts::AC5`（截图见 `docs/screenshots/`） |
| 6 | 断网 10 秒后恢复，会话与进度不丢失 | `ChatPage.tsx`（乐观气泡回滚 + `pendingText` 落盘，恢复后自动补发；刷新后从服务端恢复会话） | `flow.spec.ts::AC6` |
| — | 4G 下首屏 ≤ 2 秒 | 生产构建（gzip 52.9 kB JS）+ 静态资源 | `web/e2e/perf.spec.ts`（CDP 4G 节流） |

---

## 目录结构

```
mock/                 FastAPI 本地 mock（会话/预约/同意/权利/保险箱）
  app.py              单一文件实现，内存存储，合成数据
  test_mock.py        契约测试（pytest，8 条）
web/                  H5（React + TS + Vite）
  src/pages/          EntryPage / ConsentPage / ChatPage / ResultPage / MePage
  src/api.ts          契约客户端（TS 类型与契约字段一一对应）
  src/state.ts        localStorage 持久化（会话与进度）
  e2e/flow.spec.ts    验收标准 1-6 的 E2E
  e2e/perf.spec.ts    4G 首屏
miniprogram/          Taro 4 同源微信小程序（加分项）
docs/openapi.yaml     OpenAPI 文档（契约 v1 覆盖的接口）
docs/screenshots/     AC5 截图（375/390/414 + 字体 150%）
scripts/verify.sh     一条命令验证
```

---

## 契约 v1 覆盖情况

| 契约接口 | 本仓库提供方 | 说明 |
|---|---|---|
| `POST /api/v1/agent/sessions` | mock（任务 1 的本地 mock） | 返回 `session_id` |
| `POST /api/v1/agent/sessions/{id}/messages` | mock | 返回 `reply` / `quick_replies[]` / `progress{done,total,fields[]}` / `actions[]`（`show_stations`/`handoff`/`end_minor`） |
| `POST /api/v1/vault/tokenize` / `detokenize` | mock（任务 5） | 姓名/手机号只落 token，掩码 `138****8000` |
| `POST /api/v1/consents` | mock（任务 5） | 同意版本 / 时间 / 渠道 |
| `GET/PATCH /api/v1/me`、`/me/export`、`/me/revoke` | mock（任务 5） | 查看 / 更正 / 下载副本 / 撤回并删除 |
| `GET /api/v1/stations`、`POST /api/v1/bookings` | mock（任务 3） | 站点推荐、预约、改约、取消 |
| 事件 outbox | mock | `candidate.created` / `candidate.updated` / `candidate.completed` / `booking.created` / `booking.cancelled` / `handoff.requested` |

**接入真实服务时**：把 `web/src/api.ts` 的路径前缀指向真实 `/api/v1`，并删除 `mock/` 即可；前端只依赖上表这些路径与字段。

---

## 关键实现

### 7 项信息收集与校验（`mock/app.py`）

```python
FIELD_ORDER = [
    ("name", "姓名"), ("phone", "手机号"), ("birth_ym", "出生年月（YYYY-MM）"),
    ("area_text", "所在区域（到街道级）"), ("job_type", "工作类型（全职/兼职/待定）"),
    ("has_ebike", "是否有电动车"), ("start_text", "可开始时间"),
]

def _validate_field(key: str, text: str) -> (bool, Any, str):
    t = text.strip()
    if key == "phone":
        if not re.fullmatch(r"1\d{10}", t):
            return False, None, "请填写 11 位手机号"
        return True, t, ""
    if key == "birth_ym":
        if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", t):
            return False, None, "出生年月格式应为 YYYY-MM，例如 1998-05"
        return True, t, ""
    ...
```

未成年人（`birth_ym` 推算 < 18 岁）直接结束流程，`actions` 回 `end_minor`。

### 断网恢复（`web/src/pages/ChatPage.tsx`）

```typescript
} catch (e: unknown) {
  // 断网：回滚乐观气泡，把待发消息存下来，恢复后自动重发（会话与进度不丢）
  update({ messages: state.messages, pendingText: text })
  setError(offline ? '网络已断开，消息已保存，恢复后自动发送' : ...)
}
```

```typescript
useEffect(() => {
  if (!offline && state.pendingText && state.sessionId && !sending) {
    const pending = state.pendingText
    update({ pendingText: null })
    void send(pending)
  }
}, [offline, state.pendingText])
```

刷新页面时从 `GET /api/v1/agent/sessions/{id}` 恢复消息与进度。

### 撤回授权清本地（`web/src/App.tsx`）

```typescript
const reset = useCallback(() => {
  skipSave.current = true   // 避免 reset 后的空 state 又写回 localStorage
  clearState()
  setState({ ...emptyState })
  navigate('/')
}, [navigate])
```

---

## 隐私与合规

- 姓名、手机号**只以 token 形式落库**（`tok_name_*` / `tok_phone_*`），明文不落存储；前端展示为「已脱敏」
- 送入模型的文本不含姓名/手机号明文
- 同意版本与时间随会话提交，可追溯
- 撤回授权 ⇒ 候选人置 `revoked`、预约置 `cancelled`、前端清空 localStorage
- 全部数据为合成数据（`张三` / `13800138000` / 虚构站点与时段），不含真实个人信息

---

## 复现验证记录

```
$ ./scripts/verify.sh
=== 1/3 mock 服务契约测试（pytest）===
........                                                                 [100%]
8 passed in 0.73s

=== 2/3 前端类型检查 + 生产构建（tsc + vite build）===
vite v5.4.21 building for production...
✓ 38 modules transformed.
dist/index.html                   0.42 kB │ gzip:   0.33 kB
dist/assets/index-C_08d2Q5.css   5.73 kB │ gzip:   1.72 kB
dist/assets/index-Uh8Lt1u3.js  161.72 kB │ gzip:  52.88 kB
✓ built in 571ms

=== 3/3 端到端测试（Playwright，含 4G 首屏与三种宽度截图）===
Running 7 tests using 1 worker
  ✓  AC1: 一条命令启动 H5+mock，可走完 渠道入口→同意→7 项报名→政策问答→选站点→预约→结果页 (1.2s)
  ✓  AC2: 不勾选同意无法开始；拒绝出口可用；同意版本与时间按契约提交 (364ms)
  ✓  AC3: AI 身份标识在每一屏都可见 (339ms)
  ✓  AC4: 个人信息自助四项功能可用；撤回授权后前端清空本地缓存与会话 (1.1s)
  ✓  AC5: 375/390/414 三种宽度无错位；系统字体 150% 不溢出（附截图） (1.4s)
  ✓  AC6: 断网 10 秒后恢复，会话与进度不丢失 (10.7s)
  ✓  perf: 4G 下首屏 ≤ 2 秒（生产构建） (284ms)
  7 passed (18.1s)
```

---

## 交付范围与边界

- **不含**：Agent 引擎与后端业务服务（任务 1/3/5 提供）、小程序认证与上架（发单方负责）
- **Taro 小程序**为加分项，`miniprogram/` 与 H5 同源；上架需发单方提供 appid
- 未接真实后端：`mock/` 的接口形状按契约 v1 实现，接真实服务只改前端 baseURL
