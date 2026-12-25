# 青禾资讯 · 新闻资讯门户（Visual Coding · 困难）

> 订单 8424 交付包。本目录是一道**完整题目**：原始需求、输入素材、参考成品、rubric 四部分齐全，可独立评审、独立复现。
>
> 所有新闻、人物、机构、日期与事件均为**虚构示例数据**，不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。

## 1. 目录结构

```text
news-portal/
├── README.md                    本文件：场景、启动、功能索引、验收入口
├── requirements/
│   └── brief.md                 原始需求（三轮演进 + F1–F7 功能编号 + 边界）
├── assets/
│   ├── reference-home.png       首页参考图（1200×1000，自绘）
│   ├── reference-detail.png     详情页参考图（1200×1000，自绘）
│   └── LICENSE.assets.md        素材来源与授权表（含训练/改写许可与 SHA-256）
├── solution/
│   ├── index.html               首页
│   ├── list.html                列表页（搜索/筛选/分页/空态）
│   ├── detail.html              详情页（内容/错误态/相关阅读）
│   ├── README.build.md          构建与运行说明（端口 8000）
│   ├── assets/logo.svg          品牌标志
│   ├── css/portal.css           响应式、无障碍、对比度令牌
│   └── js/
│       ├── data.js              12 条虚构新闻、6 个栏目、运行时配置
│       └── portal.js            搜索/筛选/分页/详情/错误态渲染
├── rubric/
│   └── rubric.md                三维 rubric（视觉 4 / 功能 5 / 定量 3，全部是/否）
└── scripts/
    ├── verify_portal.py         纯标准库 12 项交付自检
    ├── generate_assets.py       参考图生成脚本（字节可复现）
    ├── check_logic.js           Node.js 纯函数行为检查
    └── check_dom.js             Node.js 交互/渲染行为检查
```

## 2. 快速开始

### 2.1 启动参考成品

在 **`news-portal/`** 目录执行：

```bash
python3 -m http.server 8000 --directory solution
```

然后打开 <http://localhost:8000/index.html>。端口固定 **8000**，与 `solution/README.build.md` 及交付说明一致。

无 Python 时可用 `npx serve -l 8000 solution`，或直接双击 `solution/index.html`。**无需构建、无需安装依赖、无外部网络请求。**

### 2.2 跑测试

在 `news-portal/` 目录：

```bash
python3 scripts/verify_portal.py
node scripts/check_logic.js
node scripts/check_dom.js
```

在仓库根目录（需按 `requirements.txt` 安装依赖）：

```bash
python3 -m pytest -v tests/news_portal
```

本地实测环境：Linux x86_64、Python 3.12.3、pytest 9.2.0、Node.js v26.13.1。详细输出与原始证据见 `docs/orders/8424.md`。

## 3. 功能索引

| 功能 | 位置 | 说明 |
|---|---|---|
| 首页头条/分类/最新 | `solution/index.html` + `js/portal.js::initHome` | 头条、6 个分类卡片（含篇数）、最新 6 条 |
| 搜索（150ms 防抖） | `solution/list.html` + `js/portal.js::initList` | 匹配标题/摘要/正文/标签/来源/栏目，多关键词全部命中 |
| 分类筛选 | `solution/list.html` | 6 个栏目，可与关键词叠加；空词展示全部 12 条 |
| 分页 | `solution/list.html` | 每页 6 条，共 2 页，越界回退，URL 同步 |
| 详情页 | `solution/detail.html` + `js/portal.js::initDetail` | `?id=qh-001`，缺失/无效 ID 走「未找到该新闻」 |
| 响应式 | `solution/css/portal.css` | 960px / 640px 断点 |
| 无障碍 | 三个 HTML + `portal.css` | skip link、语义地标、焦点可见、`aria-live`、AA 对比度、图片 alt |
| 空态/错误态 | `list.html` / `detail.html` | 「无匹配新闻」+ 重置；「未找到该新闻」+ 返回列表 |

## 4. 验收标准 ↔ 交付物

| 验收标准 | 交付物 |
|---|---|
| 1. 四部分齐全 | `requirements/brief.md`、`assets/`、`solution/`、`rubric/rubric.md` |
| 2. 干净环境可启动且对应需求 | `solution/` 三页 + `solution/README.build.md` + 功能编号 F1–F7 |
| 3. rubric 三维是/否判据 | `rubric/rubric.md`（12 条，视觉 4 / 功能 5 / 定量 3） |
| 4. 素材来源与授权 | `assets/LICENSE.assets.md`（3 项素材 + 虚构数据，均允许训练与改写） |
| 5. 场景唯一不重复 | `requirements/brief.md` 独立编号、`qh-*` 新闻 ID、自绘参考图与生成脚本 |

完整测试对应表见 `docs/orders/8424.md` 与 `rubric/rubric.md`。
