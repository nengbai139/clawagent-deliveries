# 题目：B5 部署排障 · Kotlin Android（中等）

## 任务说明

一个 Kotlin Android 工程的调试构建与部署预检失败了。初始工程在
`workspace/app`，其中存在 4 处彼此独立的故障，覆盖构建期与运行期排障：

| 编号 | 故障点 | 入口文件 |
|---|---|---|
| 1 | Manifest 合并冲突 | `workspace/app/src/main/AndroidManifest.xml`、`workspace/app/src/debug/AndroidManifest.xml` |
| 2 | `minSdk` 不一致 | `workspace/app/build.gradle.kts`、`workspace/app/src/main/AndroidManifest.xml` |
| 3 | 模拟接口超时 | `workspace/app/src/main/kotlin/com/example/deploycheck/MockApiClient.kt`、`FakeDeployService.kt` |
| 4 | 日志级别错误 | `workspace/app/src/main/kotlin/com/example/deploycheck/NetworkMonitor.kt` |

你的目标：修复 `workspace/app` 中的全部 4 处故障，使：

1. `./gradlew :workspace:app:assembleDebug` 构建成功并产出
   `workspace/app/build/outputs/apk/debug/app-debug.apk`；
2. `DeployChecker` 对 `workspace` 工程返回 `0`（`OK`），且 4 类故障提示均不再出现；
3. 不破坏工程已有结构与公开行为（故障码契约保持不变）。

参考解在 `reference/app`；verifier 在 `verifier/`，用 `./gradlew :verifier:test` 运行。

## 目录结构

```
android-deploy-troubleshooting/
├── README.md                  # 本题面
├── workspace/app/             # 初始工程（含 4 处故障）
├── reference/app/             # 参考解（4 处故障均已修复）
├── verifier/                  # 独立 verifier（JUnit 5，9 条检查）
├── sdk-shim/                  # android.util.Log 的 JVM 替身（无 Android SDK 降级路径）
├── gradle/libs.versions.toml  # 版本锁定：Gradle 8.5 / Kotlin 1.9.22 / JVM 17
├── SOURCES.md                 # 来源与授权逐文件说明
└── LICENSE.md                 # MIT 许可（允许 AI 训练与改写）
```

## 故障码契约（`DeployChecker`）

`DeployChecker.diagnose(projectDir)` 返回 `List<Diagnostic>`，每条含 `code` 与
`message`；`check(projectDir)` 返回第一条的 `code`，无故障返回 `0`。

| code | 含义 | 精确 message |
|---|---|---|
| 0 | 通过 | （无诊断项） |
| 1 | Manifest 合并冲突 | `Manifest merge conflict: android:label=<debug> (debug) conflicts with <main> (main); add tools:replace="android:label"` |
| 2 | `minSdk` 不一致 | `minSdk mismatch: gradle=<gradle> manifest=<manifest>` |
| 3 | 网络超时 | `network timeout: readTimeoutMs=<client> <= serviceDelayMs=<service>` |
| 4 | 日志级别错误 | `log level error: timeout logged with Log.<level> instead of Log.e` |

## 环境与降级路径

- 需要 JDK 17+（本仓库按 JVM 17 字节码编译）；Gradle Wrapper 固定 Gradle 8.5，
  Kotlin 1.9.22，依赖版本见 `gradle/libs.versions.toml`。首次运行需联网下载
  Wrapper 与 Maven Central 依赖。
- **无 Android SDK 的降级路径**：评审环境无需安装 Android SDK / AGP。题目用
  Kotlin/JVM 工程 + `validateAndroid` / `packageDebugApk` 两个 Gradle 任务模拟
  Manifest 合并检查、`minSdk` 校验与 APK 打包（输出 zip 内含
  `AndroidManifest.xml`、`res/`、`classes/`）；`android.util.Log` 由 `sdk-shim`
  提供 JVM 替身，真机构建时由平台同名类替代。全部数据为本地虚构
  （`FakeDeployService` / `MockApiClient`），无需外部账号、数据库或网络服务
  （仅首次拉取依赖需要 Maven Central）。

## 快速开始

在 `android-deploy-troubleshooting/` 目录下执行：

```bash
# 初始工程：构建应失败并指出 Manifest 冲突 / minSdk 不一致
./gradlew :workspace:app:assembleDebug

# 参考解：构建应成功并产出 APK
./gradlew :reference:app:assembleDebug

# 运行 9 条 verifier 检查
./gradlew :verifier:test
```

单独运行参考解 `DeployChecker`：

```bash
./gradlew :reference:app:run --args="$(pwd)/reference"
./gradlew :reference:app:run --args="$(pwd)/workspace"
```

## 评分口径

- 初始 `workspace` 运行 verifier 必须有检查失败（4 条故障检出检查覆盖 4 处故障）；
- 修复后的 `workspace` 或 `reference` 必须通过全部 9 条检查：4 条故障检出 + 4 条
  回归/稳健性（参考解通过、APK 存在、部分修复与硬编码绕过不通过而不同正确解通过、
  连续 3 次构建稳定且单次耗时 < 120 秒）+ 1 条交付合规（题面/来源/授权齐全）。
