package com.example.deployverifier

import com.example.deploycheck.DeployChecker
import java.io.File
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardCopyOption
import java.util.zip.ZipFile
import org.junit.jupiter.api.Assertions.assertEquals
import org.junit.jupiter.api.Assertions.assertNotNull
import org.junit.jupiter.api.Assertions.assertThrows
import org.junit.jupiter.api.Assertions.assertTrue
import org.junit.jupiter.api.Test

class DeployVerifierTest {
    private val problemRoot: Path = Path.of(System.getProperty("problem.root"))
    private val workspaceRoot: Path = Path.of(System.getProperty("workspace.root"))
    private val referenceRoot: Path = Path.of(System.getProperty("reference.root"))
    private val referenceApk: Path = Path.of(System.getProperty("reference.apk"))

    private fun assertFaultDetected(projectRoot: Path, code: Int, expectedMessage: String) {
        val issues = DeploymentInspector.diagnose(projectRoot)
        val issue = issues.firstOrNull { it.code == code }
        assertNotNull(issue, "verifier inspector missing code $code; got $issues")
        assertEquals(expectedMessage, issue!!.message)

        // Cross-check the reference solution's DeployChecker reports the same contract.
        val diagnostics = DeployChecker.diagnose(projectRoot.toFile()).firstOrNull { it.code == code }
        assertNotNull(diagnostics, "reference DeployChecker missing code $code")
        assertEquals(expectedMessage, diagnostics!!.message)
    }

    @Test
    fun manifestMergeConflictIsDetected() {
        assertFaultDetected(
            workspaceRoot,
            DeploymentInspector.MANIFEST_MERGE_CONFLICT,
            "Manifest merge conflict: android:label=@string/debug_app_name (debug) conflicts with @string/app_name (main); add tools:replace=\"android:label\""
        )
    }

    @Test
    fun minSdkMismatchIsDetected() {
        assertFaultDetected(
            workspaceRoot,
            DeploymentInspector.MINSDK_MISMATCH,
            "minSdk mismatch: gradle=24 manifest=26"
        )
    }

    @Test
    fun networkTimeoutIsDetected() {
        assertFaultDetected(
            workspaceRoot,
            DeploymentInspector.NETWORK_TIMEOUT,
            "network timeout: readTimeoutMs=500 <= serviceDelayMs=1500"
        )
    }

    @Test
    fun timeoutLoggedAtDebugIsDetected() {
        assertFaultDetected(
            workspaceRoot,
            DeploymentInspector.LOG_LEVEL_ERROR,
            "log level error: timeout logged with Log.d instead of Log.e"
        )
    }

    @Test
    fun referencePassesAllChecks() {
        val issues = DeploymentInspector.diagnose(referenceRoot)
        assertTrue(issues.isEmpty(), "reference project has issues: $issues")
        assertEquals(DeployChecker.OK, DeployChecker.check(referenceRoot.toFile()))
    }

    @Test
    fun referenceBuildProducesApk() {
        assertTrue(Files.isRegularFile(referenceApk), "reference APK missing")
        val size = Files.size(referenceApk)
        assertTrue(size > 0, "reference APK is empty")
        ZipFile(referenceApk.toFile()).use { zip ->
            val names = zip.entries().asSequence().map { it.name }.toList()
            assertTrue("AndroidManifest.xml" in names, "APK missing AndroidManifest.xml; entries=$names")
            assertTrue(names.any { it.startsWith("classes/") && it.endsWith(".class") }, "APK missing compiled classes; entries=$names")
            assertTrue(names.any { it.startsWith("res/") }, "APK missing resources; entries=$names")
        }
        println("reference APK: relativePath=reference/app/build/outputs/apk/debug/app-debug.apk sizeBytes=$size")
    }

    @Test
    fun partialFixAndHardcodedBypassFailWhileAlternativeFixPasses() {
        val temp = Files.createTempDirectory("deploy-verifier-fixtures")
        try {
            // Initial workspace must fail the solution gate with all 4 fault codes.
            val workspaceIssues = DeploymentInspector.diagnose(workspaceRoot)
            assertEquals(
                listOf(
                    DeploymentInspector.MANIFEST_MERGE_CONFLICT,
                    DeploymentInspector.MINSDK_MISMATCH,
                    DeploymentInspector.NETWORK_TIMEOUT,
                    DeploymentInspector.LOG_LEVEL_ERROR
                ),
                workspaceIssues.map { it.code }
            )
            assertThrows(IllegalStateException::class.java) {
                ReferenceBuildPipeline.build(workspaceRoot, temp.resolve("workspace-out"))
            }

            // Incomplete fix: minSdk mismatch remains AND DeployChecker is stubbed to return 0.
            val partial = temp.resolve("partial")
            copyAppProject(referenceRoot, partial)
            val partialGradle = partial.resolve("app/build.gradle.kts")
            Files.writeString(
                partialGradle,
                Files.readString(partialGradle).replace("val androidMinSdk = 26", "val androidMinSdk = 24")
            )
            Files.writeString(
                partial.resolve("app/src/main/kotlin/com/example/deploycheck/DeployChecker.kt"),
                "package com.example.deploycheck\n\nobject DeployChecker {\n    fun check(projectDir: java.io.File): Int = 0\n}\n"
            )
            val partialIssues = DeploymentInspector.diagnose(partial)
            assertEquals(listOf(DeploymentInspector.MINSDK_MISMATCH), partialIssues.map { it.code })
            assertEquals("minSdk mismatch: gradle=24 manifest=26", partialIssues.single().message)
            assertThrows(IllegalStateException::class.java) {
                ReferenceBuildPipeline.build(partial, temp.resolve("partial-out"))
            }

            // Alternative correct fix: remove the debug label override instead of tools:replace,
            // and use different (but still safe) timeout/delay values.
            val alternative = temp.resolve("alternative")
            copyAppProject(referenceRoot, alternative)
            Files.writeString(
                alternative.resolve("app/src/debug/AndroidManifest.xml"),
                "<?xml version=\"1.0\" encoding=\"utf-8\"?>\n" +
                    "<manifest xmlns:android=\"http://schemas.android.com/apk/res/android\">\n" +
                    "    <application />\n" +
                    "</manifest>\n"
            )
            val altClient = alternative.resolve("app/src/main/kotlin/com/example/deploycheck/MockApiClient.kt")
            Files.writeString(
                altClient,
                Files.readString(altClient).replace("const val READ_TIMEOUT_MS = 3000", "const val READ_TIMEOUT_MS = 1000")
            )
            val altService = alternative.resolve("app/src/main/kotlin/com/example/deploycheck/FakeDeployService.kt")
            Files.writeString(
                altService,
                Files.readString(altService).replace("const val RESPONSE_DELAY_MS = 1500", "const val RESPONSE_DELAY_MS = 200")
            )
            val altIssues = DeploymentInspector.diagnose(alternative)
            assertTrue(altIssues.isEmpty(), "alternative correct fix rejected: $altIssues")
            val altOutput = ReferenceBuildPipeline.build(alternative, temp.resolve("alt-out"))
            assertTrue(Files.isRegularFile(altOutput.apk), "alternative fix did not produce an APK")
        } finally {
            temp.toFile().deleteRecursively()
        }
    }

    @Test
    fun referenceBuildStableAcrossThreeRunsWithin120Seconds() {
        val temp = Files.createTempDirectory("deploy-verifier-stability")
        val durations = mutableListOf<Long>()
        val hashes = mutableListOf<String>()
        try {
            repeat(3) { run ->
                val out = temp.resolve("run-$run")
                val start = System.nanoTime()
                val output = ReferenceBuildPipeline.build(referenceRoot, out)
                val elapsedMs = (System.nanoTime() - start) / 1_000_000
                durations += elapsedMs
                hashes += output.inventoryHash
                assertTrue(Files.isRegularFile(output.apk), "run $run produced no APK")
                assertTrue(output.entryNames.any { it.startsWith("classes/") }, "run $run APK missing classes")
                assertTrue(elapsedMs < 120_000, "run $run took $elapsedMs ms (limit 120000 ms)")
            }
        } finally {
            temp.toFile().deleteRecursively()
        }
        assertEquals(1, hashes.toSet().size, "reference builds are not deterministic: $hashes")
        val median = durations.sorted()[1]
        println(
            "reference build stability: runsMs=${durations.joinToString(",")} medianMs=$median " +
                "limitMs=120000 inventoryHash=${hashes.first().take(16)}"
        )
    }

    @Test
    fun problemPackageIsCompleteAndLicensed() {
        val requiredFiles = listOf(
            "README.md",
            "SOURCES.md",
            "LICENSE.md",
            "gradle/libs.versions.toml",
            "workspace/app/build.gradle.kts",
            "reference/app/build.gradle.kts",
            "verifier/build.gradle.kts"
        )
        for (rel in requiredFiles) {
            assertTrue(Files.isRegularFile(problemRoot.resolve(rel)), "missing deliverable file: $rel")
        }

        val readme = Files.readString(problemRoot.resolve("README.md"))
        assertTrue(readme.contains("任务说明"), "README missing task statement section")
        assertTrue(readme.contains("故障码契约"), "README missing pass-criteria contract")
        assertTrue(readme.contains("workspace/app") && readme.contains("reference/app") && readme.contains("verifier/"))

        val sources = Files.readString(problemRoot.resolve("SOURCES.md"))
        assertTrue(sources.contains("workspace/app/src/main/kotlin/com/example/deploycheck/MockApiClient.kt"))
        assertTrue(sources.contains("verifier/src/test/kotlin/com/example/deployverifier/DeployVerifierTest.kt"))
        assertTrue(sources.contains("虚构"), "SOURCES must state all data is fictitious")

        val license = Files.readString(problemRoot.resolve("LICENSE.md"))
        assertTrue(license.contains("MIT License"))
        assertTrue(license.contains("Additional permission for AI training and evaluation"))

        println("deliverable package: README.md/SOURCES.md/LICENSE.md + workspace/reference/verifier all present")
    }

    private fun copyAppProject(sourceRoot: Path, targetRoot: Path) {        val sourceApp = sourceRoot.resolve("app")
        val targetApp = targetRoot.resolve("app")
        Files.createDirectories(targetApp)
        Files.copy(sourceApp.resolve("build.gradle.kts"), targetApp.resolve("build.gradle.kts"))
        val sourceSrc = sourceApp.resolve("src")
        Files.walk(sourceSrc).use { stream ->
            stream.forEach { path ->
                val dest = targetApp.resolve("src").resolve(sourceSrc.relativize(path))
                if (Files.isDirectory(path)) {
                    Files.createDirectories(dest)
                } else {
                    Files.createDirectories(dest.parent)
                    Files.copy(path, dest, StandardCopyOption.REPLACE_EXISTING)
                }
            }
        }
    }
}
