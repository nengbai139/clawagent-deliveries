import org.gradle.api.tasks.testing.logging.TestExceptionFormat
import org.jetbrains.kotlin.gradle.dsl.JvmTarget

plugins {
    alias(libs.plugins.kotlin.jvm)
}

dependencies {
    testImplementation(project(":reference:app"))
    testImplementation(libs.junit.jupiter)
    testRuntimeOnly(libs.junit.platform.launcher)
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

tasks.test {
    useJUnitPlatform()
    // The real Gradle-built reference APK is checked by referenceBuildProducesApk.
    dependsOn(":reference:app:assembleDebug")
    systemProperty("problem.root", rootProject.projectDir.absolutePath)
    systemProperty("workspace.root", rootProject.file("workspace").absolutePath)
    systemProperty("reference.root", rootProject.file("reference").absolutePath)
    systemProperty("reference.apk", rootProject.file("reference/app/build/outputs/apk/debug/app-debug.apk").absolutePath)
    testLogging {
        events("passed", "failed", "skipped")
        showStandardStreams = true
        exceptionFormat = TestExceptionFormat.FULL
    }
}
