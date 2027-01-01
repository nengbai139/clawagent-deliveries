package com.example.deploycheck

/**
 * Local stand-in for the deploy status API. All data is fictitious and
 * generated locally; no network access or external credentials are required.
 */
object FakeDeployService {
    /** Simulated downstream latency, in milliseconds. */
    const val RESPONSE_DELAY_MS = 1500

    fun handle(request: String): String = "OK $request"
}
