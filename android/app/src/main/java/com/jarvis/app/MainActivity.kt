package com.jarvis.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.view.Gravity
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import androidx.core.content.ContextCompat
import androidx.core.app.ActivityCompat
import android.app.Activity
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import com.jarvis.app.music.NativeMusicPlayer
import com.jarvis.app.updates.KnowledgeUpdateScheduler
import java.util.Locale
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class MainActivity : Activity(), TextToSpeech.OnInitListener {
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()
    private lateinit var transcript: TextView
    private lateinit var input: EditText
    private lateinit var status: TextView
    private var speechRecognizer: SpeechRecognizer? = null
    private var textToSpeech: TextToSpeech? = null
    private var pendingReportText: String? = null
    @Volatile private var pythonReady = false
    private val exportReportRequestCode = 704

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        NativeMusicPlayer.initialize(applicationContext)
        textToSpeech = TextToSpeech(this, this)
        buildInterface()
        requestRuntimePermissions()
        initializeJarvis()
        KnowledgeUpdateScheduler.schedule(applicationContext)
    }

    private fun buildInterface() {
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(24, 28, 24, 20)
            setBackgroundColor(0xFFF5F7FC.toInt())
        }
        val heading = TextView(this).apply {
            text = "JARVIS 7.0.3"
            textSize = 26f
            setTextColor(0xFF17213A.toInt())
        }
        status = TextView(this).apply {
            text = "Starting local Brain..."
            textSize = 13f
            setTextColor(0xFF667085.toInt())
            setPadding(0, 6, 0, 18)
        }
        transcript = TextView(this).apply {
            text = "JARVIS: Your private assistant is starting.\n"
            textSize = 16f
            setTextColor(0xFF17213A.toInt())
            setPadding(14, 14, 14, 14)
        }
        val scroll = ScrollView(this).apply {
            addView(transcript)
            setBackgroundColor(0xFFFFFFFF.toInt())
        }
        root.addView(heading)
        root.addView(status)
        root.addView(scroll, LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f
        ))

        input = EditText(this).apply {
            hint = "Ask JARVIS or say: Play Jhol"
            textSize = 16f
            singleLine = false
            minLines = 1
            maxLines = 4
        }
        root.addView(input)
        val actionRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        actionRow.addView(makeButton("Send", { submitCommand(input.text.toString()) }, 1f))
        actionRow.addView(makeButton("Voice", { startVoiceInput() }, 1f))
        root.addView(actionRow)

        val controlsTop = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        listOf("Previous" to "previous song", "Pause" to "pause music", "Resume" to "resume music")
            .forEach { (label, command) ->
                controlsTop.addView(makeButton(label, { submitCommand(command, speak = false) }, 1f))
            }
        root.addView(controlsTop)
        val controlsBottom = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        listOf("Next" to "next song", "Stop" to "stop music", "Loop" to ":loop")
            .forEach { (label, command) ->
                controlsBottom.addView(makeButton(label, { submitCommand(command, speak = false) }, 1f))
            }
        root.addView(controlsBottom)
        val exportRow = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER
        }
        exportRow.addView(makeButton("Export Research TXT", { exportLastReport() }, 1f))
        root.addView(exportRow)
        setContentView(root)
    }

    private fun makeButton(label: String, action: () -> Unit, weight: Float = 0f): Button {
        return Button(this).apply {
            text = label
            textSize = 11f
            setOnClickListener { action() }
            if (weight > 0f) {
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, weight)
            }
        }
    }

    private fun initializeJarvis() {
        executor.execute {
            try {
                if (!Python.isStarted()) Python.start(AndroidPlatform(applicationContext))
                val module = Python.getInstance().getModule("android_bridge")
                val message = module.callAttr("initialize", filesDir.absolutePath, com.jarvis.app.BuildConfig.JARVIS_JAMENDO_CLIENT_ID).toString()
                pythonReady = true
                runOnUiThread {
                    status.text = "Local Brain ready · Online research and streaming available"
                    appendMessage("JARVIS", message)
                }
            } catch (error: Exception) {
                runOnUiThread {
                    status.text = "Startup failed"
                    appendMessage("JARVIS", "I could not start the local Brain: ${error.message}")
                }
            }
        }
    }

    private fun submitCommand(command: String, speak: Boolean = true) {
        val cleaned = command.trim()
        if (cleaned.isEmpty()) return
        input.setText("")
        appendMessage("You", cleaned)
        executor.execute {
            try {
                if (!pythonReady) throw IllegalStateException("JARVIS is still starting")
                val response = Python.getInstance().getModule("android_bridge")
                    .callAttr("process", cleaned).toString()
                runOnUiThread {
                    appendMessage("JARVIS", response)
                    val musicResponse = response.startsWith("Now playing", ignoreCase = true) ||
                        response.startsWith("Music paused", ignoreCase = true) ||
                        response.startsWith("Music resumed", ignoreCase = true) ||
                        response.startsWith("Music stopped", ignoreCase = true)
                    if (speak && !musicResponse) {
                        try {
                            val spoken = Python.getInstance().getModule("android_bridge")
                                .callAttr("speech_text", response).toString()
                            if (spoken.isNotBlank()) {
                                textToSpeech?.speak(spoken, TextToSpeech.QUEUE_FLUSH, null, "jarvis-answer")
                            }
                        } catch (_: Exception) {
                            // Keep the on-screen answer available even if speech cleanup fails.
                        }
                    }
                }
            } catch (error: Exception) {
                runOnUiThread { appendMessage("JARVIS", "Request failed: ${error.message}") }
            }
        }
    }

    private fun appendMessage(speaker: String, message: String) {
        transcript.append("\n$speaker: $message\n")
        val parent = transcript.parent
        if (parent is ScrollView) parent.post { parent.fullScroll(View.FOCUS_DOWN) }
    }


    private fun exportLastReport() {
        if (!pythonReady) {
            appendMessage("JARVIS", "The local Brain is still starting. Please try again shortly.")
            return
        }
        executor.execute {
            try {
                val content = Python.getInstance().getModule("android_bridge")
                    .callAttr("get_last_report_text").toString()
                runOnUiThread {
                    if (content.isBlank()) {
                        appendMessage("JARVIS", "There is no completed research report to export yet. Run a research query first.")
                    } else {
                        pendingReportText = content
                        val intent = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                            addCategory(Intent.CATEGORY_OPENABLE)
                            type = "text/plain"
                            putExtra(Intent.EXTRA_TITLE, "JARVIS_Research_Report.txt")
                        }
                        startActivityForResult(intent, exportReportRequestCode)
                    }
                }
            } catch (error: Exception) {
                runOnUiThread { appendMessage("JARVIS", "Could not prepare the research report: ${error.message}") }
            }
        }
    }

    @Deprecated("Uses the Android document picker for API 24 compatibility")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != exportReportRequestCode) return
        val content = pendingReportText
        pendingReportText = null
        val uri = data?.data
        if (resultCode != RESULT_OK || uri == null || content == null) {
            appendMessage("JARVIS", "Research report export was cancelled.")
            return
        }
        try {
            contentResolver.openOutputStream(uri)?.use { output ->
                output.write(content.toByteArray(Charsets.UTF_8))
            } ?: throw IllegalStateException("Could not open the selected document.")
            appendMessage("JARVIS", "Research report exported successfully.")
        } catch (error: Exception) {
            appendMessage("JARVIS", "Research report export failed: ${error.message}")
        }
    }

    private fun requestRuntimePermissions() {
        val missing = mutableListOf<String>()
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            missing += Manifest.permission.RECORD_AUDIO
        }
        if (android.os.Build.VERSION.SDK_INT >= 33 &&
            ContextCompat.checkSelfPermission(this, Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            missing += Manifest.permission.POST_NOTIFICATIONS
        }
        if (missing.isNotEmpty()) ActivityCompat.requestPermissions(this, missing.toTypedArray(), 703)
    }

    private fun startVoiceInput() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            requestRuntimePermissions()
            appendMessage("JARVIS", "Please grant microphone permission, then try Voice again.")
            return
        }
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            appendMessage("JARVIS", "Speech recognition is not available on this device. You can still type commands.")
            return
        }
        speechRecognizer?.destroy()
        speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this).also { recognizer ->
            recognizer.setRecognitionListener(object : RecognitionListener {
                override fun onReadyForSpeech(params: Bundle?) { runOnUiThread { status.text = "Listening..." } }
                override fun onBeginningOfSpeech() {}
                override fun onRmsChanged(rmsdB: Float) {}
                override fun onBufferReceived(buffer: ByteArray?) {}
                override fun onEndOfSpeech() { runOnUiThread { status.text = "Processing voice..." } }
                override fun onError(error: Int) {
                    runOnUiThread { status.text = "Ready"; appendMessage("JARVIS", "I could not recognize that speech. Please try again or type your request.") }
                }
                override fun onResults(results: Bundle?) {
                    val text = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                    runOnUiThread { status.text = "Ready" }
                    if (!text.isNullOrBlank()) submitCommand(text)
                }
                override fun onPartialResults(partialResults: Bundle?) {}
                override fun onEvent(eventType: Int, params: Bundle?) {}
            })
            val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
                putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-IN")
                putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
                putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
            }
            recognizer.startListening(intent)
        }
    }

    override fun onInit(statusCode: Int) {
        if (statusCode == TextToSpeech.SUCCESS) {
            textToSpeech?.language = Locale("en", "IN")
        }
    }

    override fun onDestroy() {
        speechRecognizer?.destroy()
        textToSpeech?.stop()
        textToSpeech?.shutdown()
        executor.shutdownNow()
        super.onDestroy()
    }
}
