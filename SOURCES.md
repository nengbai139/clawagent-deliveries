# 来源与授权说明（订单 18827）

## 数据来源

- 本交付物中所有会员、会籍、历史记录均为**虚构测试数据**，由 `workspace/server/db.js` 的
  `SEED_MEMBERS` / `seedIfEmpty()` 生成（`m-1001` 林小满（虚构）、`m-1002` 周远（虚构））。
- 不含任何真实生产数据、有效凭证、个人隐私或第三方不可授权内容。
- 数据可重复生成：删除 `data/members.db` 或设置 `DB_PATH` 后重启服务即可重新种子。

## 代码与素材来源

- `workspace/`、`solution/`、`verifier/` 全部为本单原创代码，无复制粘贴的第三方源码或素材。
- 未引入图片、字体、音频、图标或外部数据集；前端样式仅使用原生 HTML 元素。
- 需求场景（会员档案、会籍字段从单值改为多值并保留历史）为本单自建虚构业务场景。

## 第三方依赖与许可证

| 依赖 | 版本 | 用途 | 许可证 | 来源 |
|---|---|---|---|---|
| react | 18.3.1 | 前端 UI | MIT | https://github.com/facebook/react |
| react-dom | 18.3.1 | 前端渲染 | MIT | https://github.com/facebook/react |
| express | 4.22.3 | Node HTTP 服务 | MIT | https://github.com/expressjs/express |
| better-sqlite3 | 13.2.0 | 本地 SQLite 存储 | MIT | https://github.com/WiseLibs/better-sqlite3 |
| esbuild | 0.28.2 | 前端打包 | MIT | https://github.com/evanw/esbuild |
| jsdom | 31.3.0 | verifier 无头 DOM 降级检查 | MIT | https://github.com/jsdom/jsdom |
| playwright | 1.44.0 | verifier 可选浏览器驱动 | Apache-2.0 | https://github.com/microsoft/playwright |

版本均在 `workspace/package.json` 中锁定，根目录 `package-lock.json` 记录完整依赖树。

## 授权声明

- 本单交付代码与文档以 MIT 许可证发布，见根目录 `LICENSE`。
- 客户可在授权范围内用于 AI 模型训练与评测、改写与再分发；第三方依赖遵循上表各自许可证。
