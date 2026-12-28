# 来源与授权清单（SOURCES）

本目录全部文件为本项目原创编写；数据全部由 `mockApi.js` 内联生成的虚构商品，不含真实生产数据、
有效凭证或个人隐私。下表逐文件列出来源、许可证、是否可用于 AI 模型训练与是否允许改写加工。

| 文件 | 来源 | 许可证 | 可训练 | 可改写 |
| --- | --- | --- | --- | --- |
| `TASK.md` | 本项目原创 | MIT | 是 | 是 |
| `SOURCES.md` | 本项目原创 | MIT | 是 | 是 |
| `LICENSE.md` | 本项目原创 | MIT | 是 | 是 |
| `workspace/app.js` | 本项目原创 | MIT | 是 | 是 |
| `workspace/app.json` | 本项目原创 | MIT | 是 | 是 |
| `workspace/project.config.json` | 本项目原创 | MIT | 是 | 是 |
| `workspace/pages/productList/productList.js` | 本项目原创 | MIT | 是 | 是 |
| `workspace/pages/productList/productList.wxml` | 本项目原创 | MIT | 是 | 是 |
| `workspace/pages/productList/productList.wxss` | 本项目原创 | MIT | 是 | 是 |
| `workspace/pages/productList/productList.json` | 本项目原创 | MIT | 是 | 是 |
| `workspace/pages/productDetail/productDetail.js` | 本项目原创 | MIT | 是 | 是 |
| `workspace/pages/productDetail/productDetail.wxml` | 本项目原创 | MIT | 是 | 是 |
| `workspace/pages/productDetail/productDetail.wxss` | 本项目原创 | MIT | 是 | 是 |
| `workspace/pages/productDetail/productDetail.json` | 本项目原创 | MIT | 是 | 是 |
| `workspace/utils/mockApi.js` | 本项目原创；虚构数据内联生成 | MIT | 是 | 是 |
| `reference_solution/pages/productList/productList.js` | 本项目原创 | MIT | 是 | 是 |
| `reference_solution/utils/mockApi.js` | 本项目原创；与 workspace 同口径虚构数据 | MIT | 是 | 是 |
| `verifier/run.js` | 本项目原创 | MIT | 是 | 是 |
| `verifier/harness.js` | 本项目原创 | MIT | 是 | 是 |
| `verifier/config.js` | 本项目原创 | MIT | 是 | 是 |
| `verifier/configCheck.js` | 本项目原创 | MIT | 是 | 是 |
| `verifier/manifestCheck.js` | 本项目原创 | MIT | 是 | 是 |
| `verifier/baselineCheck.js` | 本项目原创 | MIT | 是 | 是 |
| `verifier/variantMatrix.js` | 本项目原创 | MIT | 是 | 是 |
| `verifier/checks/functionalCheck.js` | 本项目原创 | MIT | 是 | 是 |
| `verifier/checks/regressionCheck.js` | 本项目原创 | MIT | 是 | 是 |
| `verifier/checks/perfCheck.js` | 本项目原创；滚动帧率使用确定性模型 | MIT | 是 | 是 |
| `verifier/fixtures/positive_alt/pages/productList/productList.js` | 本项目原创（正例 2） | MIT | 是 | 是 |
| `verifier/fixtures/negative_serial/pages/productList/productList.js` | 本项目原创（负例：未并发） | MIT | 是 | 是 |
| `verifier/fixtures/negative_full_setdata/pages/productList/productList.js` | 本项目原创（负例：未分页 setData） | MIT | 是 | 是 |
| `verifier/fixtures/negative_no_lazy/pages/productList/productList.js` | 本项目原创（负例：未懒加载） | MIT | 是 | 是 |

## 第三方依赖

无。verifier 仅使用 Node.js 内置模块（`assert`、`fs`、`path`、`vm`、`perf_hooks`、`child_process`）；
微信小程序侧无 npm 包、无后端、无外部网络、无数据库。
