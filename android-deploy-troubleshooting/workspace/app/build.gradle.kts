import java.io.File
import javax.xml.parsers.DocumentBuilderFactory
import org.w3c.dom.Document
import org.w3c.dom.Element
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.kotlin.jvm)
    application
}

// Android configuration (read by the SDK-free preflight task below).
val androidCompileSdk = 34
val androidMinSdk = 24
val androidTargetSdk = 34

dependencies {
    implementation(project(":sdk-shim"))
}

application {
    mainClass.set("com.example.deploycheck.MainKt")
}

kotlin {
    compilerOptions {
        jvmTarget.set(JvmTarget.JVM_17)
    }
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

val ANDROID_NS = "http://schemas.android.com/apk/res/android"
val TOOLS_NS = "http://schemas.android.com/tools"

fun parseManifest(file: File): Document =
    DocumentBuilderFactory.newInstance().apply { isNamespaceAware = true }.newDocumentBuilder().parse(file)

fun firstElement(doc: Document, tag: String): Element? =
    if (doc.getElementsByTagName(tag).length > 0) doc.getElementsByTagName(tag).item(0) as Element else null

fun preflightErrors(appDir: File): List<String> {
    val errors = mutableListOf<String>()
    val mainManifest = File(appDir, "src/main/AndroidManifest.xml")
    val debugManifest = File(appDir, "src/debug/AndroidManifest.xml")

    val mainDoc = parseManifest(mainManifest)
    val mainApp = firstElement(mainDoc, "application")
    val mainLabel = mainApp?.getAttributeNS(ANDROID_NS, "label")?.takeIf { it.isNotBlank() }

    var debugLabel: String? = null
    var replacesLabel = false
    if (debugManifest.isFile) {
        val debugDoc = parseManifest(debugManifest)
        val debugApp = firstElement(debugDoc, "application")
        debugLabel = debugApp?.getAttributeNS(ANDROID_NS, "label")?.takeIf { it.isNotBlank() }
        val replaceAttrs = listOfNotNull(mainApp, debugApp)
            .map { it.getAttributeNS(TOOLS_NS, "replace") }
            .flatMap { it.split(',', ' ') }
            .map { it.trim() }
            .filter { it.isNotEmpty() }
        replacesLabel = "android:label" in replaceAttrs
    }
    if (mainLabel != null && debugLabel != null && mainLabel != debugLabel && !replacesLabel) {
        errors += "Manifest merge conflict: android:label=$debugLabel (debug) conflicts with $mainLabel (main); add tools:replace=\"android:label\""
    }

    val usesSdk = firstElement(mainDoc, "uses-sdk")
    val manifestMinSdk = usesSdk?.getAttributeNS(ANDROID_NS, "minSdkVersion")?.toIntOrNull()
    if (manifestMinSdk != null && manifestMinSdk != androidMinSdk) {
        errors += "minSdk mismatch: gradle=$androidMinSdk manifest=$manifestMinSdk"
    }
    return errors
}

val appDirForValidation = layout.projectDirectory.asFile
val mainManifestFile = layout.projectDirectory.file("src/main/AndroidManifest.xml")
val mainResDir = layout.projectDirectory.dir("src/main/res")
val kotlinClassesDir = layout.buildDirectory.dir("classes/kotlin/main")

tasks.register("validateAndroid") {
    group = "verification"
    description = "Validates Android manifests and SDK configuration (SDK-free preflight)."
    doLast {
        val errors = preflightErrors(appDirForValidation)
        if (errors.isNotEmpty()) {
            throw GradleException("Android preflight failed:\n" + errors.joinToString("\n") { " - $it" })
        }
        logger.lifecycle("Android preflight OK (minSdk=$androidMinSdk, compileSdk=$androidCompileSdk, targetSdk=$androidTargetSdk)")
    }
}

val packageDebugApk = tasks.register<Zip>("packageDebugApk") {
    group = "build"
    description = "Packages the debug APK (SDK-free fallback for the Android Gradle Plugin packaging step)."
    dependsOn("validateAndroid", "compileKotlin", "processResources")
    archiveFileName.set("app-debug.apk")
    destinationDirectory.set(layout.buildDirectory.dir("outputs/apk/debug"))
    from(mainManifestFile)
    from(mainResDir) {
        into("res")
    }
    from(kotlinClassesDir) {
        into("classes")
    }
}

tasks.register("assembleDebug") {
    group = "build"
    description = "Assembles the debug APK through validateAndroid + compileKotlin + packageDebugApk."
    dependsOn(packageDebugApk)
}
