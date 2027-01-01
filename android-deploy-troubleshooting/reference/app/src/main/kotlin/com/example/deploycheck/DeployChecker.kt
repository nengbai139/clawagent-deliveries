package com.example.deploycheck

import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.w3c.dom.Document
import org.w3c.dom.Element

data class Diagnostic(val code: Int, val message: String)

/**
 * Deployment preflight checker.
 *
 * Contract (also documented in the task README):
 *   0 OK
 *   1 Manifest merge conflict: android:label differs between main and debug manifests
 *     without tools:replace="android:label"
 *   2 minSdk mismatch between build.gradle.kts and AndroidManifest.xml
 *   3 Network timeout: client read timeout <= simulated service delay
 *   4 Log level error: timeout is not logged at Log.e
 */
object DeployChecker {
    const val OK = 0
    const val MANIFEST_MERGE_CONFLICT = 1
    const val MINSDK_MISMATCH = 2
    const val NETWORK_TIMEOUT = 3
    const val LOG_LEVEL_ERROR = 4

    private const val ANDROID_NS = "http://schemas.android.com/apk/res/android"
    private const val TOOLS_NS = "http://schemas.android.com/tools"

    fun check(projectDir: File): Int = diagnose(projectDir).firstOrNull()?.code ?: OK

    fun diagnose(projectDir: File): List<Diagnostic> {
        val appDir = if (File(projectDir, "app").isDirectory) File(projectDir, "app") else projectDir
        val diagnostics = mutableListOf<Diagnostic>()

        checkManifestMerge(appDir)?.let { diagnostics += it }
        checkMinSdk(appDir)?.let { diagnostics += it }
        checkNetworkTimeout(appDir)?.let { diagnostics += it }
        checkLogLevel(appDir)?.let { diagnostics += it }

        return diagnostics.sortedBy { it.code }
    }

    private fun parseXml(file: File): Document =
        DocumentBuilderFactory.newInstance().apply { isNamespaceAware = true }
            .newDocumentBuilder()
            .parse(file)

    private fun firstElement(doc: Document, tag: String): Element? =
        if (doc.getElementsByTagName(tag).length > 0) doc.getElementsByTagName(tag).item(0) as Element else null

    private fun checkManifestMerge(appDir: File): Diagnostic? {
        val mainFile = File(appDir, "src/main/AndroidManifest.xml")
        if (!mainFile.isFile) return null
        val mainApp = firstElement(parseXml(mainFile), "application")
        val mainLabel = mainApp?.getAttributeNS(ANDROID_NS, "label")?.takeIf { it.isNotBlank() }

        val debugFile = File(appDir, "src/debug/AndroidManifest.xml")
        if (!debugFile.isFile) return null
        val debugApp = firstElement(parseXml(debugFile), "application")
        val debugLabel = debugApp?.getAttributeNS(ANDROID_NS, "label")?.takeIf { it.isNotBlank() }

        if (mainLabel == null || debugLabel == null || mainLabel == debugLabel) return null

        val replaceAttrs = listOfNotNull(mainApp, debugApp)
            .map { it.getAttributeNS(TOOLS_NS, "replace") }
            .flatMap { it.split(',', ' ') }
            .map { it.trim() }
            .filter { it.isNotEmpty() }
        if ("android:label" in replaceAttrs) return null

        return Diagnostic(
            MANIFEST_MERGE_CONFLICT,
            "Manifest merge conflict: android:label=$debugLabel (debug) conflicts with $mainLabel (main); add tools:replace=\"android:label\""
        )
    }

    private fun checkMinSdk(appDir: File): Diagnostic? {
        val gradleMinSdk = constInt(File(appDir, "build.gradle.kts"), "androidMinSdk") ?: return null
        val mainFile = File(appDir, "src/main/AndroidManifest.xml")
        if (!mainFile.isFile) return null
        val usesSdk = firstElement(parseXml(mainFile), "uses-sdk") ?: return null
        val manifestMinSdk = usesSdk.getAttributeNS(ANDROID_NS, "minSdkVersion").toIntOrNull() ?: return null
        if (gradleMinSdk == manifestMinSdk) return null
        return Diagnostic(MINSDK_MISMATCH, "minSdk mismatch: gradle=$gradleMinSdk manifest=$manifestMinSdk")
    }

    private fun checkNetworkTimeout(appDir: File): Diagnostic? {
        val srcDir = File(appDir, "src/main/kotlin/com/example/deploycheck")
        val timeout = constInt(File(srcDir, "MockApiClient.kt"), "READ_TIMEOUT_MS")
        val delay = constInt(File(srcDir, "FakeDeployService.kt"), "RESPONSE_DELAY_MS")
        if (timeout == null || delay == null) {
            return Diagnostic(
                NETWORK_TIMEOUT,
                "network timeout: configuration missing (READ_TIMEOUT_MS/RESPONSE_DELAY_MS)"
            )
        }
        if (timeout > delay) return null
        return Diagnostic(NETWORK_TIMEOUT, "network timeout: readTimeoutMs=$timeout <= serviceDelayMs=$delay")
    }

    private fun checkLogLevel(appDir: File): Diagnostic? {
        val file = File(appDir, "src/main/kotlin/com/example/deploycheck/NetworkMonitor.kt")
        if (!file.isFile) {
            return Diagnostic(LOG_LEVEL_ERROR, "log level error: timeout is not logged with Log.e")
        }
        val timeoutLogLines = file.readLines().filter {
            it.contains("Log.") && it.contains("timeout", ignoreCase = true)
        }
        if (timeoutLogLines.isEmpty()) {
            return Diagnostic(LOG_LEVEL_ERROR, "log level error: timeout is not logged with Log.e")
        }
        val levelRegex = Regex("""Log\.([dviwe])\s*\(""")
        val badLevel = timeoutLogLines
            .mapNotNull { levelRegex.find(it)?.groupValues?.get(1) }
            .firstOrNull { it != "e" }
        if (badLevel == null) return null
        return Diagnostic(LOG_LEVEL_ERROR, "log level error: timeout logged with Log.$badLevel instead of Log.e")
    }

    private fun constInt(file: File, name: String): Int? {
        if (!file.isFile) return null
        val regex = Regex("""\b${Regex.escape(name)}\s*=\s*(\d+)""")
        return regex.find(file.readText())?.groupValues?.get(1)?.toIntOrNull()
    }
}
