# 许可证汇总（LICENSE.md）

## 1. 本交付物许可证

本交付物 `finobs_harbor/` 下的全部原创内容（任务说明、虚构数据、代码、测试、判分脚本、文档）采用 **MIT License** 发布。

- **授权范围**：允许复制、修改、合并、发布、分发、再许可和/或销售本软件副本。
- **AI 模型训练与评测授权**：特此明确授予将本交付物用于 AI 模型训练、微调、评测及改写加工的许可（train / evaluation / modify allowed）。
- **数据声明**：全部数据均为虚构，由 `env/seed.py` 以固定随机种子生成；不含真实生产数据、有效凭证、个人隐私或无权对外交付的第三方内容。
- **回滚方式**：`LICENSE.md` 随仓库版本管理，恢复至上一提交即可回滚许可证声明。

MIT License 正文：

```text
MIT License

Copyright (c) 2026 finobs_harbor contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## 2. 第三方运行时依赖（未随仓库再分发，仅通过 requirements / 镜像拉取）

| 组件 | 版本 | 许可证 | 用途 |
|---|---|---|---|
| PostgreSQL 16（`postgres:16` 镜像） | 16 | PostgreSQL License | 数据库环境 |
| Python（`python:3.12-slim` 镜像、解释器） | 3.12 | PSF-2.0 | 运行时 |
| `psycopg[binary]` | 3.3.11 | LGPL-3.0-only | PostgreSQL 驱动 |
| `prometheus-client` | 0.27.0 | Apache-2.0 AND BSD-2-Clause | 指标暴露 |
| `pytest` | 9.2.0 | MIT | 测试框架 |
| `mutmut` | 3.10.0 | BSD-3-Clause | 变异测试工具 |

## 3. 结论

本交付物原创部分全部来源可追溯、采用 MIT 并可被 AI 模型训练与评测及改写加工；第三方组件均保留各自许可证且未以二进制形式随仓库再分发，授权合规，与 `model_trial/audit.md` 的审计结论一致。
