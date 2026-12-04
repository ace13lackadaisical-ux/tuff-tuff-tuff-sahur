package com.privacyreader

import android.content.Intent
import android.os.Bundle
import android.provider.Settings
import android.text.TextUtils
import android.widget.Button
import android.widget.EditText
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.launch

/**
 * MainActivity - home screen.
 *   1. Turn the Accessibility service (screen reading) on/off.
 *   2. Manual "paste a T&C and scan" fallback.
 */
class MainActivity : AppCompatActivity() {

    private lateinit var statusText: TextView
    private lateinit var input: EditText
    private lateinit var resultText: TextView
    private lateinit var analyzeBtn: Button

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        statusText = findViewById(R.id.tvAccessibilityStatus)
        input = findViewById(R.id.etInput)
        resultText = findViewById(R.id.tvResult)
        analyzeBtn = findViewById(R.id.btnAnalyze)

        findViewById<Button>(R.id.btnAccessibility).setOnClickListener {
            startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
        }

        analyzeBtn.setOnClickListener { runManualScan() }
    }

    override fun onResume() {
        super.onResume()
        updateAccessibilityStatus()
    }

    private fun updateAccessibilityStatus() {
        val enabled = isAccessibilityServiceEnabled()
        statusText.text = if (enabled)
            "Status: ON - PrivacyReader will watch for T&C screens."
        else
            "Status: OFF - tap the button above to enable screen reading."
    }

    private fun isAccessibilityServiceEnabled(): Boolean {
        val expected = packageName + "/" + TcAccessibilityService::class.java.name
        val enabledServices = Settings.Secure.getString(
            contentResolver,
            Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES
        ) ?: return false
        val splitter = TextUtils.SimpleStringSplitter(':')
        splitter.setString(enabledServices)
        while (splitter.hasNext()) {
            if (splitter.next().equals(expected, ignoreCase = true)) return true
        }
        return false
    }

    private fun runManualScan() {
        val text = input.text.toString().trim()
        if (text.isEmpty()) {
            resultText.text = "Paste some Terms & Conditions text first."
            return
        }
        analyzeBtn.isEnabled = false
        resultText.text = "Analyzing... this can take a few seconds."

        lifecycleScope.launch {
            try {
                val r = ApiClient.analyze(text)
                val verdict = if (r.privacyConcern) "Privacy concern" else "No major concern"
                val top = r.flags.take(3).joinToString("\n") { "- " + it.meaning + " (" + it.category + ")" }
                resultText.text = buildString {
                    append("App: " + r.appName + "\n")
                    append("Score: " + r.score + "/10 - " + verdict + "\n")
                    append(r.flagCount.toString() + " risky statements\n")
                    if (top.isNotBlank()) append("\n" + top)
                }
            } catch (e: Exception) {
                resultText.text = "Error: " + e.message
            } finally {
                analyzeBtn.isEnabled = true
            }
        }
    }
}
