package com.example.deploycheck

import android.util.Log

object NetworkMonitor {
    private const val TAG = "NetworkMonitor"

    fun recordTimeout(endpoint: String, elapsedMs: Long) {
        // FIX: error level so ERROR-level Logcat filters surface the timeout.
        Log.e(TAG, "request timeout endpoint=$endpoint elapsedMs=$elapsedMs")
    }
}
