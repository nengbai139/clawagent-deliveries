package com.example.deployverifier

import java.io.File
import java.nio.file.Files
import java.nio.file.Path
import javax.xml.parsers.DocumentBuilderFactory
import org.w3c.dom.Document
import org.w3c.dom.Element

data class Issue(val code: Int, val message: String)

/**
 * Independent verifier-side inspector. It never calls the project under test's
 * DeployChecker for fault detection, so a hardcoded/cheating DeployChecker
 * cannot make a faulty workspace pass.
 */
object DeploymentInspector {
    const val OK = 0
    const val MANIFEST_MERGE_CONFLICT = 1
    const val MINSDK_MISMATCH = 2
    const val NETWORK_TIMEOUT = 3
    const val LOG_LEVEL_ERROR = 4

    private const val ANDROID_NS = "http://schemas.android.com/apk/res/android"
    private const val TOOLS_NS = "http://schemas.android.com/tools"

    fun diagnose(projectRoot: Path): List<Issue> {
        val appDir = projectRoot.resolve("app").takeIf { Files.isDirectory(it) } ?: projectRoot
        val issues = mutableListOf<Issue>()
        manifestConflict(appDir)?.let { issues += it }
        minSdkMismatch(appDir)?.let { issues += it }
        networkTimeout(appDir)?.let { issues += it }
        logLevel(appDir)?.let { issues += it }
        return issues.sortedBy { it.code }
    }

    private fun parse(file: Path): Document =
        DocumentBuilderFactory.newInstance().apply { isNamespaceAware = true }
            .newDocumentBuilder()
            .parse(file.toFile())

    private fun element(doc: Document, tag: String): Element? =
        if (doc.getElementsByTagName(tag).length > 0) doc.getElementsByTagName(tag).item(0) as Element else null

    private fun manifestConflict(appDir: Path): Issue? {
        val mainFile = appDir.resolve("src/main/AndroidManifest.xml")
        val debugFile = appDir.resolve("src/debug/AndroidManifest.xml")
        if (!Files.isRegularFile(mainFile) || !Files.isRegularFile(debugFile)) return null

        val mainApp = element(parse(mainFile), "application")
        val debugApp = element(parse(debugFile), "application")
        val mainLabel = mainApp?.getAttributeNS(ANDROID_NS, "label")?.takeIf { it.isNotBlank() }
        val debugLabel = debugApp?.getAttributeNS(ANDROID_NS, "label")?.takeIf { it.isNotBlank() }
        if (mainLabel == null || debugLabel == null || mainLabel == debugLabel) return null

        val replaced = listOfNotNull(mainApp, debugApp)
            .flatMap { it.getAttributeNS(TOOLS_NS, "replace").split(',', ' ') }
            .map { it.trim() }
            .any { it == "android:label" }
        if (replaced) return null

        return Issue(
            MANIFEST_MERGE_CONFLICT,
            "Manifest merge conflict: android:label=$debugLabel (debug) conflicts with $mainLabel (main); add tools:replace=\"android:label\""
        )
    }

    private fun minSdkMismatch(appDir: Path): Issue? {
        val gradleText = readOrNull(appDir.resolve("build.gradle.kts")) ?: return null
        val gradleMinSdk = Regex("""\bandroidMinSdk\s*=\s*(\d+)""").find(gradleText)
            ?.groupValues?.get(1)?.toIntOrNull() ?: return null
        val mainFile = appDir.resolve("src/main/AndroidManifest.xml")
        if (!Files.isRegularFile(mainFile)) return null
        val usesSdk = element(parse(mainFile), "uses-sdk") ?: return null
        val manifestMinSdk = usesSdk.getAttributeNS(ANDROID_NS, "minSdkVersion").toIntOrNull() ?: return null
        if (gradleMinSdk == manifestMinSdk) return null
        return Issue(MINSDK_MISMATCH, "minSdk mismatch: gradle=$gradleMinSdk manifest=$manifestMinSdk")
    }

    private fun networkTimeout(appDir: Path): Issue? {
        val srcDir = appDir.resolve("src/main/kotlin/com/example/deploycheck")
        val timeout = constInt(srcDir.resolve("MockApiClient.kt"), "READ_TIMEOUT_MS")
        val delay = constInt(srcDir.resolve("FakeDeployService.kt"), "RESPONSE_DELAY_MS")
        if (timeout == null || delay == null) {
            return Issue(NETWORK_TIMEOUT, "network timeout: configuration missing (READ_TIMEOUT_MS/RESPONSE_DELAY_MS)")
        }
        if (timeout > delay) return null
        return Issue(NETWORK_TIMEOUT, "network timeout: readTimeoutMs=$timeout <= serviceDelayMs=$delay")
    }

    private fun logLevel(appDir: Path): Issue? {
        val file = appDir.resolve("src/main/kotlin/com/example/deploycheck/NetworkMonitor.kt")
        val lines = readOrNull(file)?.lines().orEmpty()
            .filter { it.contains("Log.") && it.contains("timeout", ignoreCase = true) }
        if (lines.isEmpty()) return Issue(LOG_LEVEL_ERROR, "log level error: timeout is not logged with Log.e")
        val levelRegex = Regex("""Log\.([dviwe])\s*\(""")
        val bad = lines.mapNotNull { levelRegex.find(it)?.groupValues?.get(1) }.firstOrNull { it != "e" }
        if (bad == null) return null
        return Issue(LOG_LEVEL_ERROR, "log level error: timeout logged with Log.$bad instead of Log.e")
    }

    private fun constInt(file: Path, name: String): Int? {
        val text = readOrNull(file) ?: return null
        return Regex("""\b${Regex.escape(name)}\s*=\s*(\d+)""").find(text)
            ?.groupValues?.get(1)?.toIntOrNull()
    }

    private fun readOrNull(file: Path): String? =
        if (Files.isRegularFile(file)) Files.readString(file) else null
}
