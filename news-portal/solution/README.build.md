# 参考成品 · 构建与运行说明

## 1. 技术栈

- 语言：HTML5 + CSS3 + 原生 JavaScript（ES5 兼容写法，无模块加载器）
- 构建：**无需构建**（没有打包、转译、依赖安装步骤）
- 运行时：Chrome 115+ / Firefox 115+ / Safari 16+ 的现代浏览器
- 数据：`js/data.js` 内置 12 条虚构新闻（UMD 封装，浏览器与 Node.js 通用）
- 网络：**零外部请求**，不引用 CDN、外部字体或远程图片

## 2. 目录结构

```text
solution/
├── index.html            首页（头条、分类卡片、最新列表）
├── list.html             列表页（搜索、分类筛选、分页、空态）
├── detail.html           详情页（按 ?id= 渲染，含错误态与相关阅读）
├── README.build.md       本说明
├── assets/
│   └── logo.svg          品牌标志（自绘 SVG，CC0-1.0）
├── css/
│   └── portal.css        设计令牌、响应式（960px / 640px）、无障碍样式
└── js/
    ├── data.js           站点信息、运行时配置、6 个栏目、12 条虚构新闻
    └── portal.js         纯函数（搜索/筛选/分页/参数）+ 页面初始化
```

## 3. 快速开始（任选一种）

### 方式 A：仓库根目录启动静态服务器（推荐）

在 **`news-portal/`** 目录执行（端口固定 8000）：

```bash
python3 -m http.server 8000 --directory solution
```

打开：

- 首页：<http://localhost:8000/index.html>
- 列表：<http://localhost:8000/list.html>
- 详情：<http://localhost:8000/detail.html?id=qh-001>

### 方式 B：进入 solution 目录

```bash
cd solution && python3 -m http.server 8000
```

同样访问 <http://localhost:8000/index.html>。

### 方式 C：无 Python 环境

- 用 `npx serve -l 8000 solution`（Node.js 18+），或
- 直接双击 `solution/index.html`（`file://` 打开；页面会忽略无法写入的 history 状态，其余功能不受影响）。

> 三种方式访问的端口/页面必须一致：服务器方式均为 **8000**，页面入口均为 `index.html`。

## 4. 页面功能索引

| 页面 | 入口 | 主要行为 |
|---|---|---|
| 首页 | `index.html` | 头条渲染、6 个分类卡片（含篇数）、最新 6 条列表 |
| 列表页 | `list.html` | 关键词搜索（150ms 防抖）、分类筛选、每页 6 条分页、URL 同步、空态「无匹配新闻」 |
| 详情页 | `detail.html?id=qh-001` | 标题/摘要/时间/来源/标签/正文/相关阅读；缺失或无效 ID 显示「未找到该新闻」 |

## 5. 参数与配置（非硬编码）

| 参数 | 载体 | 默认值 | 生效方式 | 回滚值 |
|---|---|---|---|---|
| 搜索防抖毫秒数 | `js/data.js` → `config.searchDebounceMs` | `150` | 刷新页面即生效；`portal.js` 通过 `resolveConfig(data)` 读取 | `150` |
| 每页条数（首页最新列表与列表分页共用） | `js/data.js` → `config.pageSize` | `6` | 刷新页面即生效 | `6` |
| 响应式断点 | `css/portal.css` → `@media (max-width: 960px)` / `@media (max-width: 640px)` | `960px` / `640px` | 改 CSS 后刷新 | `960px` / `640px` |
| 主题色与对比度令牌 | `css/portal.css` → `:root` 自定义属性 | `--brand: #0b4fd6` 等 | 改 CSS 后刷新 | 见 `:root` 原值 |
| 新闻与栏目数据 | `js/data.js` → `categories` / `articles` | 6 栏目、12 条 | 修改后刷新 | 以仓库版本为准 |

运行时覆盖 `config` 的验证见 `scripts/check_logic.js` 与 `scripts/check_dom.js`：把 `pageSize` 改为 2、`searchDebounceMs` 改为 40 后，分页变为 6 页、防抖定时器间隔变为 40ms，说明行为由配置驱动而非写死常量。

## 6. 测试与验证

在 `news-portal/` 目录：

```bash
python3 scripts/verify_portal.py      # 纯标准库 12 项自检
node scripts/check_logic.js           # 纯函数行为检查（可选，Node.js 18+）
node scripts/check_dom.js             # 交互/渲染行为检查（可选，Node.js 18+）
```

在仓库根目录（需按根 `requirements.txt` 安装依赖）：

```bash
python3 -m pytest -v tests/news_portal
```

## 7. 环境与版本（本地实测）

- 平台：Linux x86_64
- Python 3.12.3（`verify_portal.py` 仅用标准库）
- pytest 9.2.0
- Node.js v26.13.1（`check_logic.js` / `check_dom.js` 仅用内置 `assert`）
- 浏览器：按验收环境使用 Chrome 115+ 或 Firefox 115+；本题无构建工具、无 npm 依赖
