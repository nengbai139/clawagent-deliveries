package com.example.deploycheck

import android.util.Log

object NetworkMonitor {
    private const val TAG = "NetworkMonitor"

    fun recordTimeout(endpoint: String, elapsedMs: Long) {
        Log.d(TAG, "request timeout endpoint=$endpoint elapsedMs=$elapsedMs")
    }
}
