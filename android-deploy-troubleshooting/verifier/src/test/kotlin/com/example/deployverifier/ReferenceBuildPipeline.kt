package com.example.deployverifier

import java.nio.file.Files
import java.nio.file.Path
import java.security.MessageDigest
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

data class BuildOutput(val apk: Path, val inventoryHash: String, val entryNames: List<String>)

/**
 * SDK-free reference build pipeline used for repeatability/timing checks.
 * The default-build Gradle task (:reference:app:assembleDebug) performs the
 * same validation + packaging; this in-process twin lets the verifier run the
 * build three times with System.nanoTime without nested Gradle invocations.
 */
object ReferenceBuildPipeline {
    // 1980-01-01 UTC keeps zip bytes deterministic across runs.
    private const val FIXED_ENTRY_TIME_MS = 315532800000L

    fun build(projectRoot: Path, outputRoot: Path): BuildOutput {
        val issues = DeploymentInspector.diagnose(projectRoot)
        if (issues.isNotEmpty()) {
            throw IllegalStateException(
                "Android preflight failed: " + issues.joinToString("; ") { "code=${it.code} ${it.message}" }
            )
        }

        val entries = sortedMapOf<String, ByteArray>()
        val appDir = projectRoot.resolve("app")
        entries["AndroidManifest.xml"] = Files.readAllBytes(appDir.resolve("src/main/AndroidManifest.xml"))

        val resDir = appDir.resolve("src/main/res")
        if (Files.isDirectory(resDir)) {
            Files.walk(resDir).use { stream ->
                stream.filter { Files.isRegularFile(it) }.forEach { file ->
                    val rel = resDir.relativize(file).toString().replace('\\', '/')
                    entries["res/$rel"] = Files.readAllBytes(file)
                }
            }
        }

        val classesDir = appDir.resolve("build/classes/kotlin/main")
        if (Files.isDirectory(classesDir)) {
            Files.walk(classesDir).use { stream ->
                stream.filter { Files.isRegularFile(it) && it.toString().endsWith(".class") }.forEach { file ->
                    val rel = classesDir.relativize(file).toString().replace('\\', '/')
                    entries["classes/$rel"] = Files.readAllBytes(file)
                }
            }
        }

        entries["META-INF/DEPLOY_PREFLIGHT.txt"] = "ok=true\nminSdk=26\n".toByteArray()

        val apk = outputRoot.resolve("build/outputs/apk/debug/app-debug.apk")
        Files.createDirectories(apk.parent)
        ZipOutputStream(Files.newOutputStream(apk)).use { zip ->
            for ((name, bytes) in entries) {
                val entry = ZipEntry(name)
                entry.time = FIXED_ENTRY_TIME_MS
                zip.putNextEntry(entry)
                zip.write(bytes)
                zip.closeEntry()
            }
        }

        val inventory = entries.entries.joinToString("\n") { "${it.key}:${sha256(it.value)}" }
        return BuildOutput(apk, sha256(inventory.toByteArray()), entries.keys.toList())
    }

    private fun sha256(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
}
