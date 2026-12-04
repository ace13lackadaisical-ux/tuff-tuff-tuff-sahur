package com.privacyreader

import android.accessibilityservice.AccessibilityService
import android.util.Log
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch
import java.util.concurrent.atomic.AtomicBoolean

/**
 * TcAccessibilityService — the heart of the app.
 *
 * It is notified whenever the screen content changes in ANY app. When it sees
 * a screen that looks like Terms & Conditions / a privacy policy, it:
 *   1. Collects the visible text from that screen.
 *   2. Sends it to our /analyze backend.
 *   3. Shows a warning overlay/notification with the privacy score.
 *
 * Limits (by Android design):
 *   - Only reads what is VISIBLE on screen (long policies need scrolling).
 *   - The user must grant Accessibility permission manually.
 */
class TcAccessibilityService : AccessibilityService() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    // Guards so we don't fire dozens of scans for the same screen.
    private val busy = AtomicBoolean(false)
    private var lastAnalyzedText: String = ""

    // Keywords that suggest a screen is about T&Cs / privacy.
    private val keywords = listOf(
        "terms and conditions", "terms of service", "terms of use",
        "privacy policy", "privacy notice", "i agree", "by continuing",
        "user agreement", "end user license"
    )

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        event ?: return
        // Only react to content/window changes.
        if (event.eventType != AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED &&
            event.eventType != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED
        ) return

        // Ignore our own app so we don't scan the scanner.
        val pkg = event.packageName?.toString() ?: return
        if (pkg == packageName) return

        val root = rootInActiveWindow ?: return
        val screenText = collectText(root)
        if (screenText.length < 40) return   // too little text to be a policy

        val lower = screenText.lowercase()
        val looksLikeTc = keywords.any { lower.contains(it) }
        if (!looksLikeTc) return

        // Simple de-dupe: skip if it's basically the same text we just analyzed.
        if (screenText == lastAnalyzedText) return
        if (!busy.compareAndSet(false, true)) return   // a scan is already running

        lastAnalyzedText = screenText

        scope.launch {
            try {
                val result = ApiClient.analyze(screenText.take(12000))
                onResult(result, pkg)
            } catch (e: Exception) {
                Log.w(TAG, "analyze failed: ${e.message}")
            } finally {
                busy.set(false)
            }
        }
    }

    /** Walk the accessibility tree and concatenate all visible text. */
    private fun collectText(node: AccessibilityNodeInfo?): String {
        if (node == null) return ""
        val sb = StringBuilder()
        val stack = ArrayDeque<AccessibilityNodeInfo>()
        stack.addLast(node)
        var guard = 0
        while (stack.isNotEmpty() && guard < 4000) {
            val n = stack.removeLast()
            guard++
            n.text?.toString()?.let { if (it.isNotBlank()) sb.append(it).append('\n') }
            n.contentDescription?.toString()?.let { if (it.isNotBlank()) sb.append(it).append('\n') }
            for (i in 0 until n.childCount) {
                n.getChild(i)?.let { stack.addLast(it) }
            }
        }
        return sb.toString()
    }

    /** Called when the backend returns a scan result. Show the warning. */
    private fun onResult(result: ApiClient.ScanResult, sourcePkg: String) {
        val verdict = if (result.privacyConcern) "WARNING" else "OK"
        Log.i(TAG, "Scan[$sourcePkg] ${result.appName} score=${result.score} verdict=$verdict flags=${result.flagCount}")
        // We log for now. The overlay UI is added in the next phase (see readme/plan).
    }

    override fun onInterrupt() {
        // Nothing to clean up here.
    }

    override fun onDestroy() {
        super.onDestroy()
        scope.cancel()
    }

    companion object {
        private const val TAG = "PrivacyReader"
    }
}