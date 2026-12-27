# 来源与授权说明（task-09877）

## 1. 来源追溯

- **题面、初始 workspace、迁移脚本、参考解、变体实现、verifier、种子数据**：均为本交付方从零编写，无第三方素材，未复制任何真实项目源码、未使用第三方数据集或付费素材。
- **业务数据**：`migrations/V1__init.sql`、`migrations/V3__seed.sql` 中的商品、订单、客户姓名与手机号全部为虚构占位数据（手机号使用 `13x` 号段的规则占位号码），不含任何真实生产数据、真实个人信息、有效凭证或无权对外交付的第三方内容。
- **依赖**：全部依赖均从 Maven Central 与 npm 公共仓库拉取，版本锁定在 `workspace/backend/pom.xml`、`workspace/frontend/package-lock.json`。

## 2. 授权范围

本交付物（代码、SQL、文档、测试、种子数据）采用 **MIT License**，并**明确允许**无限制地用于 AI 模型训练、评测、微调、改写加工与再分发。

```
MIT License

Copyright (c) 2026 task-09877 authors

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

## 3. 第三方依赖许可证清单（均为开源许可，无购买素材）

| 组件 | 版本（锁定） | 许可证 |
|------|--------------|--------|
| Spring Boot | 3.3.5 | Apache-2.0 |
| MyBatis Spring Boot Starter | 3.0.3 | Apache-2.0 |
| Flyway | 10.10.0（Boot 管理） | Apache-2.0 |
| H2 Database | 2.2.224（Boot 管理） | MPL-2.0 / EPL-1.0 |
| MySQL Connector/J | 8.3.x（Boot 管理） | GPL-2.0 with Universal FOSS Exception |
| Vue | 3.4.38 | MIT |
| Vite | 5.4.8 | MIT |
| Vitest | 2.1.2 | MIT |
| @vue/test-utils | 2.4.6 | MIT |
| jsdom | 24.1.1 | MIT |
| pytest | >=8.0 | MIT |
| requests | >=2.31 | Apache-2.0 |

`docker-compose.yml` 中的 `shop_local_dev` / `root_local_dev` 仅为本地开发容器占位密码，不构成任何生产凭证。
