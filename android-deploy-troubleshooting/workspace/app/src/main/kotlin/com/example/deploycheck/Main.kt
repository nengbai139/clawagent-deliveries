package com.example.deploycheck

import java.io.File
import kotlin.system.exitProcess

fun main(args: Array<String>) {
    val root = File(args.firstOrNull() ?: ".")
    val diagnostics = DeployChecker.diagnose(root)
    if (diagnostics.isEmpty()) {
        println("DeployChecker: OK (code=0)")
        exitProcess(DeployChecker.OK)
    }
    diagnostics.forEach { println("DeployChecker: code=${it.code} ${it.message}") }
    exitProcess(DeployChecker.check(root))
}
