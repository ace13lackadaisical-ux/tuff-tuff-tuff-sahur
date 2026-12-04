package com.privacyreader

import org.json.JSONObject
import java.io.BufferedReader
import java.io.InputStreamReader
import java.net.HttpURLConnection
import java.net.URL
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * ApiClient - talks to our existing Python backend (analyser.py + server.py).
 * POST /analyze { "text": "..." } -> { app_name, flags[], score, privacy_concern, ... }
 *
 * BASE_URL: emulator -> 10.0.2.2 is the host Mac. Real phone -> your Mac LAN IP.
 */
object ApiClient {

    const val BASE_URL = "http://10.0.2.2:8000"

    data class ScanResult(
        val appName: String,
        val score: Int,
        val privacyConcern: Boolean,
        val flagCount: Int,
        val flags: List<Flag>
    )

    data class Flag(
        val quote: String,
        val category: String,
        val severity: Int,
        val meaning: String
    )

    suspend fun analyze(text: String): ScanResult = withContext(Dispatchers.IO) {
        val url = URL("$BASE_URL/analyze")
        val conn = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 15000
            readTimeout = 90000
            doOutput = true
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
        }

        try {
            val body = JSONObject().put("text", text).toString()
            conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }

            val code = conn.responseCode
            val stream = if (code in 200..299) conn.inputStream else conn.errorStream
            val reply = BufferedReader(InputStreamReader(stream, Charsets.UTF_8)).use { it.readText() }

            if (code !in 200..299) {
                val msg = runCatching { JSONObject(reply).optString("error") }.getOrDefault("")
                throw RuntimeException(if (msg.isNotBlank()) msg else "Server error ($code)")
            }

            parseReply(reply)
        } finally {
            conn.disconnect()
        }
    }

    private fun parseReply(json: String): ScanResult {
        val o = JSONObject(json)
        val flagsArr = o.optJSONArray("flags")
        val flags = ArrayList<Flag>()
        if (flagsArr != null) {
            for (i in 0 until flagsArr.length()) {
                val f = flagsArr.getJSONObject(i)
                flags.add(
                    Flag(
                        quote = f.optString("quote"),
                        category = f.optString("category"),
                        severity = f.optInt("severity", 1),
                        meaning = f.optString("meaning")
                    )
                )
            }
        }
        return ScanResult(
            appName = o.optString("app_name", "Unknown"),
            score = o.optInt("score", 0),
            privacyConcern = o.optBoolean("privacy_concern", false),
            flagCount = flags.size,
            flags = flags
        )
    }
}
