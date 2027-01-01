# 来源与授权说明（SOURCES）

本题目全部内容为自写代码与虚构数据，不含真实生产数据、有效凭证、个人隐私或
无权对外交付的第三方内容。未使用任何第三方素材、图片、数据集或代码片段。

## 逐文件来源

| 文件 | 来源 | 授权/说明 |
|---|---|---|
| `README.md` | 自写 | 随本仓库 LICENSE（MIT） |
| `workspace/app/build.gradle.kts` | 自写 | 题目初始工程（含故障 2） |
| `workspace/app/src/main/AndroidManifest.xml` | 自写 | Android 公开 XML 格式；题目初始工程 |
| `workspace/app/src/debug/AndroidManifest.xml` | 自写 | 题目初始工程（含故障 1） |
| `workspace/app/src/main/res/values/strings.xml` | 自写 | 虚构文案 `DeployChecker` |
| `workspace/app/src/debug/res/values/strings.xml` | 自写 | 虚构文案 `DeployChecker Debug` |
| `workspace/app/src/main/kotlin/com/example/deploycheck/DeployChecker.kt` | 自写 | 故障码 0–4 契约实现 |
| `workspace/app/src/main/kotlin/com/example/deploycheck/Main.kt` | 自写 | CLI 入口 |
| `workspace/app/src/main/kotlin/com/example/deploycheck/MockApiClient.kt` | 自写 | 虚构模拟客户端（含故障 3） |
| `workspace/app/src/main/kotlin/com/example/deploycheck/FakeDeployService.kt` | 自写 | 本地虚构替身数据（延迟 1500 ms） |
| `workspace/app/src/main/kotlin/com/example/deploycheck/NetworkMonitor.kt` | 自写 | 题目初始工程（含故障 4） |
| `reference/app/build.gradle.kts` | 自写 | 参考解（故障 2 已修复） |
| `reference/app/src/main/AndroidManifest.xml` | 自写 | 参考解 |
| `reference/app/src/debug/AndroidManifest.xml` | 自写 | 参考解（故障 1 已修复） |
| `reference/app/src/main/res/values/strings.xml`、`reference/app/src/debug/res/values/strings.xml` | 自写 | 虚构文案 |
| `reference/app/src/main/kotlin/com/example/deploycheck/DeployChecker.kt` | 自写 | 故障码 0–4 契约实现 |
| `reference/app/src/main/kotlin/com/example/deploycheck/Main.kt` | 自写 | CLI 入口 |
| `reference/app/src/main/kotlin/com/example/deploycheck/MockApiClient.kt` | 自写 | 参考解（故障 3 已修复，3000 ms） |
| `reference/app/src/main/kotlin/com/example/deploycheck/FakeDeployService.kt` | 自写 | 本地虚构替身数据 |
| `reference/app/src/main/kotlin/com/example/deploycheck/NetworkMonitor.kt` | 自写 | 参考解（故障 4 已修复，`Log.e`） |
| `verifier/build.gradle.kts` | 自写 | verifier 工程 |
| `verifier/src/test/kotlin/com/example/deployverifier/DeploymentInspector.kt` | 自写 | 独立故障检测器（不依赖被测 DeployChecker） |
| `verifier/src/test/kotlin/com/example/deployverifier/ReferenceBuildPipeline.kt` | 自写 | SDK 无关的构建/打包/计时实现 |
| `verifier/src/test/kotlin/com/example/deployverifier/DeployVerifierTest.kt` | 自写 | 9 条 JUnit 5 检查 |
| `sdk-shim/src/main/kotlin/android/util/Log.kt` | 自写 | `android.util.Log` 的 JVM 替身（无 Android SDK 时编译用） |
| `settings.gradle.kts`、`build.gradle.kts`、`gradle.properties` | 自写 | Gradle 工程装配 |
| `gradle/libs.versions.toml` | 自写 | 版本锁定（Gradle 8.5、Kotlin 1.9.22、JUnit 5.10.2、JVM 17、Android API 34/26） |
| `gradle/wrapper/*`、`gradlew`、`gradlew.bat` | Gradle 8.5 官方 wrapper 生成 | 未修改；按 Gradle 项目惯例随仓库分发（Apache-2.0） |
| `docs/orders/20544.md`（仓库根目录） | 自写 | 交付说明 |
| `LICENSE.md` | 自写（MIT 文本） | 允许 AI 模型训练与评测及改写加工 |

## 数据来源

- 所有业务数据均为虚构：`FakeDeployService` 仅返回固定字符串并模拟 1500 ms 延迟；
  `MockApiClient` 不发起任何真实网络请求。
- 不包含任何真实生产数据、有效凭证、个人隐私或第三方内容。
- 不需要外部账号、数据库或 SSO；首次构建仅从 Maven Central 拉取公开构建依赖
  （Kotlin Gradle Plugin、kotlin-stdlib、JUnit 5）。

## 第三方依赖与许可证

| 依赖 | 版本 | 许可证 |
|---|---|---|
| Gradle | 8.5 | Apache License 2.0 |
| Kotlin Gradle Plugin / kotlin-stdlib | 1.9.22 | Apache License 2.0 |
| JUnit Jupiter / JUnit Platform | 5.10.2 / 1.10.2 | Eclipse Public License 2.0 |

以上依赖仅作为构建与测试工具使用，未复制其源码进本仓库。
