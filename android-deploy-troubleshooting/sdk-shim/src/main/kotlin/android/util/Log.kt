package android.util

/**
 * SDK-free JVM shim for `android.util.Log`.
 *
 * On a real Android device this class is provided by the platform. The
 * verification environment in this repository has no Android SDK, so the
 * shim keeps app sources compilable on a plain JVM while preserving the
 * `Log.d` / `Log.e` call sites that the deployment checker inspects.
 */
object Log {
    data class Entry(val level: String, val tag: String, val message: String)

    private val sink = mutableListOf<Entry>()

    fun entries(): List<Entry> = sink.toList()

    fun reset() {
        sink.clear()
    }

    @JvmStatic
    fun d(tag: String, msg: String): Int {
        sink += Entry("D", tag, msg)
        return 0
    }

    @JvmStatic
    fun i(tag: String, msg: String): Int {
        sink += Entry("I", tag, msg)
        return 0
    }

    @JvmStatic
    fun w(tag: String, msg: String): Int {
        sink += Entry("W", tag, msg)
        return 0
    }

    @JvmStatic
    fun e(tag: String, msg: String): Int {
        sink += Entry("E", tag, msg)
        return 0
    }
}
