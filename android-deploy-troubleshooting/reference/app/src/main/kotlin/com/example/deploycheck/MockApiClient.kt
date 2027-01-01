package com.example.deploycheck

object MockApiClient {
    /** Read timeout for the simulated deploy API, in milliseconds. */
    // FIX: raised above FakeDeployService.RESPONSE_DELAY_MS (1500 ms).
    const val READ_TIMEOUT_MS = 3000

    fun readTimeoutMs(): Int = READ_TIMEOUT_MS

    /**
     * Simulated request: if the simulated service latency exceeds the read
     * timeout the request fails with a timeout and is recorded by NetworkMonitor.
     */
    fun fetchDeployStatus(): String {
        return if (FakeDeployService.RESPONSE_DELAY_MS > READ_TIMEOUT_MS) {
            NetworkMonitor.recordTimeout("/api/deploy/status", READ_TIMEOUT_MS.toLong())
            "TIMEOUT"
        } else {
            FakeDeployService.handle("/api/deploy/status")
        }
    }
}
