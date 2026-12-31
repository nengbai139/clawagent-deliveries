# SOURCES · 来源与授权说明（订单 20762 / BlazorB5）

本交付物全部源码、测试、任务说明与文档均为**自写原创**，无第三方商用素材、无开源素材拷贝、
无真实生产数据、无有效凭证、无个人隐私。种子数据完全虚构（`Member 001`..`Member 200`、
`memberNNN@example.test`、`Seeded trace #N`），由 `SeedData.cs` 在首次启动时确定性生成。
文件级来源逐项列在下方（路径均为仓库相对路径）；文件不在此列表内即视为不在交付范围。

## 1. 题目与任务说明

| 文件 | 来源 | 说明 |
|---|---|---|
| `docs/tasks/blazor-b5/README.md` | 自写 | 题目说明：接口契约、页面契约、配置项、验证器入口与阈值口径 |
| `docs/orders/20762.md` | 自写 | 本订单交付说明（验收标准逐条对应、复现步骤、实测证据） |

## 2. 初始 workspace（`src/BlazorB5.Initial/`）

| 文件 | 来源 | 说明 |
|---|---|---|
| `src/BlazorB5.Initial/BlazorB5.Initial.csproj` | 自写 | .NET 8 Web SDK 工程，仅引用 EF Core SQLite（MIT） |
| `src/BlazorB5.Initial/appsettings.json` | 自写 | 默认配置（虚构 Key、端口、分页/限流/种子参数） |
| `src/BlazorB5.Initial/Program.cs` | 自写 | 启动装配：SQLite 建库 + 种子、Razor 组件、控制器；`ASPNETCORE_URLS` 覆盖监听地址 |
| `src/BlazorB5.Initial/Models/Member.cs` | 自写 | 会员实体（id/name/email/tier/joinedAt） |
| `src/BlazorB5.Initial/Models/TraceRecord.cs` | 自写 | 轨迹实体（id/memberId/action/detail/occurredAt/idempotencyKey） |
| `src/BlazorB5.Initial/Models/CreateTraceRequest.cs` | 自写 | `POST /api/traces` 请求 DTO |
| `src/BlazorB5.Initial/Models/PageResult.cs` | 自写 | 分页信封 DTO |
| `src/BlazorB5.Initial/Data/AppDbContext.cs` | 自写 | EF Core 上下文：唯一索引 `IdempotencyKey`、会员-轨迹外键 |
| `src/BlazorB5.Initial/Data/SeedData.cs` | 自写 | 虚构种子：200 会员 + 500 轨迹，按 id 幂等补种 |
| `src/BlazorB5.Initial/Security/` | — | 初始工程不含安全中间件（待实现内容） |
| `src/BlazorB5.Initial/Controllers/MembersController.cs` | 自写 | 空壳：`GET /api/members` 返回 501 |
| `src/BlazorB5.Initial/Controllers/TracesController.cs` | 自写 | 空壳：`GET /api/traces/{memberId}`、`POST /api/traces` 返回 501 |
| `src/BlazorB5.Initial/Components/App.razor` | 自写 | Blazor 根组件 |
| `src/BlazorB5.Initial/Components/Routes.razor` | 自写 | Router 路由表 |
| `src/BlazorB5.Initial/Layout/MainLayout.razor` | 自写 | 页面布局与导航 |
| `src/BlazorB5.Initial/_Imports.razor` | 自写 | Razor 全局 using |
| `src/BlazorB5.Initial/Pages/Members.razor` | 自写 | 空壳页面：仅 `data-testid="placeholder"` 占位 |
| `src/BlazorB5.Initial/Pages/Traces.razor` | 自写 | 空壳页面：仅 `data-testid="placeholder"` 占位 |

## 3. 参考解（`src/BlazorB5.Reference/`）

| 文件 | 来源 | 说明 |
|---|---|---|
| `src/BlazorB5.Reference/BlazorB5.Reference.csproj` | 自写 | .NET 8 Web SDK 工程，仅引用 EF Core SQLite（MIT） |
| `src/BlazorB5.Reference/appsettings.json` | 自写 | 配置载体：Urls / 连接串 / Auth / Api / RateLimit / Seed |
| `src/BlazorB5.Reference/Program.cs` | 自写 | 装配：EF Core SQLite + 种子、API Key 中间件、固定窗口限流、HttpClient 命名客户端、Razor 组件 |
| `src/BlazorB5.Reference/Options/AppOptions.cs` | 自写 | 强类型配置绑定（AuthOptions/ApiOptions/RateLimitOptions/SeedOptions） |
| `src/BlazorB5.Reference/Models/Member.cs` | 自写 | 会员实体 |
| `src/BlazorB5.Reference/Models/TraceRecord.cs` | 自写 | 轨迹实体 |
| `src/BlazorB5.Reference/Models/CreateTraceRequest.cs` | 自写 | 写入轨迹 DTO |
| `src/BlazorB5.Reference/Models/PageResult.cs` | 自写 | 分页信封 DTO |
| `src/BlazorB5.Reference/Data/AppDbContext.cs` | 自写 | EF Core 上下文与索引/外键定义 |
| `src/BlazorB5.Reference/Data/SeedData.cs` | 自写 | 确定性虚构种子 + 缺行补种 + 轨迹归属规则 |
| `src/BlazorB5.Reference/Security/ApiKeyMiddleware.cs` | 自写 | `/api` X-Api-Key 鉴权（常量时间比较，fail-closed 401） |
| `src/BlazorB5.Reference/Controllers/MembersController.cs` | 自写 | 会员分页查询（默认 20 / 上限 50 / 参数校验 400） |
| `src/BlazorB5.Reference/Controllers/TracesController.cs` | 自写 | 轨迹分页查询 + 幂等写入（唯一索引 + 并发兜底） |
| `src/BlazorB5.Reference/Components/App.razor` | 自写 | Blazor 根组件（InteractiveServer） |
| `src/BlazorB5.Reference/Components/Routes.razor` | 自写 | 路由表 |
| `src/BlazorB5.Reference/Layout/MainLayout.razor` | 自写 | 布局与导航 |
| `src/BlazorB5.Reference/_Imports.razor` | 自写 | Razor 全局 using |
| `src/BlazorB5.Reference/Pages/Members.razor` | 自写 | 会员分页页：经 API 取数、`member-row` 行标记、翻页链接 |
| `src/BlazorB5.Reference/Pages/Traces.razor` | 自写 | 轨迹分页页：经 API 取数、`trace-row` 行标记、翻页链接 |

## 4. 验证器与测试（`tests/`）

| 文件 | 来源 | 说明 |
|---|---|---|
| `tests/BlazorB5.Verifier/BlazorB5.Verifier.csproj` | 自写 | 独立控制台验证器工程（无第三方包） |
| `tests/BlazorB5.Verifier/Program.cs` | 自写 | 黑盒 HTTP 验证器：401/种子/分页/幂等/P95/429/页面交互 |
| `tests/BlazorB5.Verifier/VerifierReport.md` | 自写 | 验证项与阈值口径（P95 取位、错误率公式、状态码） |
| `tests/BlazorB5.UnitTests/BlazorB5.UnitTests.csproj` | 自写 | xUnit + Microsoft.AspNetCore.Mvc.Testing 工程 |
| `tests/BlazorB5.UnitTests/ReferenceFactory.cs` | 自写 | WebApplicationFactory，隔离临时 SQLite 库 |
| `tests/BlazorB5.UnitTests/ReferenceApiTests.cs` | 自写 | 8 个单元/回归测试（鉴权、分页、幂等、种子、限流） |
| `tests/order20762/test_blazor_b5_task.py` | 自写 | pytest 工程师复核：冷启动、补种、配置覆盖、变异体反作弊、替代实现 |

## 5. 工程与授权文件

| 文件 | 来源 | 说明 |
|---|---|---|
| `BlazorB5.sln` | 自写（`dotnet new sln` 生成） | 4 个 .NET 工程解决方案 |
| `Directory.Packages.props` | 自写 | NuGet 中央包版本声明 |
| `LICENSE.md` | 自写 | MIT License + AI 训练/评测/改写加工授权 |
| `SOURCES.md` | 自写 | 本文件 |
| `README.md` | 原仓库已有（本单仅增加索引行） | 多订单交付索引 |
| `docs/orders/20762.md` | 自写 | 订单 20762 交付说明 |

## 6. 第三方依赖（均为 NuGet 官方包，不随仓库分发）

| 包 | 版本 | 许可 | 用途 |
|---|---|---|---|
| `Microsoft.EntityFrameworkCore.Sqlite` | 8.0.11 | MIT | SQLite ORM |
| `Microsoft.AspNetCore.Mvc.Testing` | 8.0.11 | MIT | 单元测试内存宿主 |
| `Microsoft.NET.Test.Sdk` | 17.11.1 | MIT | `dotnet test` 运行器 |
| `xunit` | 2.9.2 | Apache-2.0 | 单元测试框架 |
| `xunit.runner.visualstudio` | 2.8.2 | Apache-2.0 | xUnit VS 适配器 |

## 7. 合规声明

- 全部素材可追溯：本仓库内所有 `.cs` / `.razor` / `.md` / `.json` / `.py` 文件均由本交付方编写，
  无复制粘贴的第三方代码，无未附许可证的开源素材。
- 无真实生产数据：会员姓名/邮箱/轨迹均以 `example.test` 域名和顺序编号虚构生成。
- 无有效凭证：`Auth:ApiKey` 的 `b5-dev-key` 为本地演示用虚构字符串，不指向任何真实系统。
- 无个人隐私：不包含任何真实自然人的姓名、邮箱、手机号、地址或身份标识。
- 授权覆盖 AI 模型训练（training）、评测（evaluation）与改写加工（adaptation），见 `LICENSE.md`。