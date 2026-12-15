package com.jarvis.app

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Bundle
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import android.speech.tts.TextToSpeech
import android.util.AtomicFile
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.compose.setContent
import androidx.core.app.ActivityCompat
import androidx.core.content.ContextCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsControllerCompat
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import com.jarvis.app.music.NativeMusicPlayer
import com.jarvis.app.ui.JarvisHomeScreen
import com.jarvis.app.ui.JarvisMessage
import com.jarvis.app.ui.LibraryItem
import org.json.JSONArray
import org.json.JSONObject
import com.jarvis.app.ui.theme.JarvisTheme
import com.jarvis.app.updates.KnowledgeUpdateScheduler
import java.io.File
import java.io.FileOutputStream
import java.util.Locale
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors

class MainActivity : ComponentActivity(), TextToSpeech.OnInitListener {
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()
    private val messages = mutableStateListOf<JarvisMessage>()
    private var statusLabel by mutableStateOf("Starting local Brain...")
    private var isProcessing by mutableStateOf(false)
    private var isListening by mutableStateOf(false)
    private var composerText by mutableStateOf("")
    private var activeDestination by mutableStateOf("CHAT")
    private var activeRequestIsResearch = false
    private var libraryItems by mutableStateOf<List<LibraryItem>>(emptyList())
    private var libraryStatus by mutableStateOf("Connect to the local Brain to load your Library.")
    private var researchQuery by mutableStateOf("")
    private var researchStatus by mutableStateOf("Ready for a research question.")
    private var researchResult by mutableStateOf("")
    private var autoSpeakEnabled by mutableStateOf(true)
    private var autoResearchEnabled by mutableStateOf(true)
    private var speechRecognizer: SpeechRecognizer? = null
    private var isVoiceSessionActive = false
    private var textToSpeech: TextToSpeech? = null
    private var microphonePermissionRequestPending = false
    private val microphonePermissionLauncher = registerForActivityResult(
        ActivityResultContracts.RequestPermission()
    ) { granted ->
        microphonePermissionRequestPending = false
        if (granted) {
            beginVoiceRecognition()
        } else {
            statusLabel = "Ready"
            val canAskAgain = ActivityCompat.shouldShowRequestPermissionRationale(
                this, Manifest.permission.RECORD_AUDIO
            )
            val message = if (canAskAgain) {
                "Microphone access is optional. Tap Voice again when you are ready to allow speech input. Text chat remains available."
            } else {
                "Microphone access is disabled. To use Voice, open Android Settings > Apps > JARVIS > Permissions and allow Microphone. Text chat remains available."
            }
            appendMessage("JARVIS", message)
        }
    }
    private var pendingReportText: String? = null
    @Volatile private var pythonReady = false
    private val exportReportRequestCode = 704

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Android 16 enforces edge-to-edge for targetSdk 36. Compose applies safe-drawing
        // insets at the app shell so chat, navigation and the composer remain unobscured.
        WindowCompat.setDecorFitsSystemWindows(window, false)
        window.statusBarColor = android.graphics.Color.TRANSPARENT
        window.navigationBarColor = android.graphics.Color.TRANSPARENT
        WindowInsetsControllerCompat(window, window.decorView).apply {
            isAppearanceLightStatusBars = false
            isAppearanceLightNavigationBars = false
        }
        NativeMusicPlayer.initialize(applicationContext)
        val preferences = getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
        autoSpeakEnabled = preferences.getBoolean("auto_speak", true)
        autoResearchEnabled = preferences.getBoolean("auto_research", true)
        activeDestination = validDestination(
            savedInstanceState?.getString("active_destination")
                ?: preferences.getString("active_destination", "CHAT")
        )
        composerText = savedInstanceState?.getString("composer_text")
            ?: preferences.getString("draft_message", "").orEmpty()
        researchQuery = savedInstanceState?.getString("research_query")
            ?: preferences.getString("research_query", "").orEmpty()
        researchResult = restoreResearchResult()
        researchStatus = savedInstanceState?.getString("research_status")
            ?: preferences.getString("research_status", null)
            ?: if (researchResult.isNotBlank()) {
                "Previous research report restored from this device."
            } else {
                "Ready for a research question."
            }
        restoreMessages()
        if (savedInstanceState?.getBoolean("was_processing", false) == true) {
            statusLabel = "Previous request interrupted · Ready to retry"
            if (savedInstanceState.getBoolean("was_researching", false)) {
                researchStatus = "Previous research was interrupted. Your last completed report is preserved."
            }
        } else if (savedInstanceState?.getBoolean("was_listening", false) == true) {
            statusLabel = "Voice input ended · Ready"
        }
        textToSpeech = TextToSpeech(this, this)

        setContent {
            JarvisTheme {
                JarvisHomeScreen(
                    messages = messages,
                    status = statusLabel,
                    isProcessing = isProcessing,
                    isListening = isListening || isVoiceSessionActive,
                    composer = composerText,
                    onComposerChange = { value ->
                        composerText = value
                        preferences.edit().putString("draft_message", value).apply()
                    },
                    onSend = { submitCommand(composerText) },
                    onVoice = { startVoiceInput() },
                    onMusicAction = { command -> submitCommand(command, speak = false) },
                    onExportReport = { exportLastReport() },
                    destination = activeDestination,
                    onDestinationChange = { destination ->
                        activeDestination = validDestination(destination)
                        preferences.edit().putString("active_destination", activeDestination).apply()
                    },
                    onOpenHistory = { prompt ->
                        composerText = prompt
                        activeDestination = "CHAT"
                        preferences.edit()
                            .putString("draft_message", prompt)
                            .putString("active_destination", "CHAT")
                            .apply()
                    },
                    onClearHistory = { clearConversationHistory() },
                    libraryItems = libraryItems,
                    libraryStatus = libraryStatus,
                    onRefreshLibrary = { loadLibrary() },
                    researchQuery = researchQuery,
                    onResearchQueryChange = { value ->
                        researchQuery = value
                        preferences.edit().putString("research_query", value).apply()
                    },
                    researchStatus = researchStatus,
                    researchResult = researchResult,
                    onRunResearch = { startResearch() },
                    autoSpeak = autoSpeakEnabled,
                    onAutoSpeakChange = { updateAutoSpeak(it) },
                    autoResearch = autoResearchEnabled,
                    onAutoResearchChange = { updateAutoResearch(it) }
                )
            }
        }

        initializeJarvis()
        KnowledgeUpdateScheduler.schedule(applicationContext)
    }

    private fun initializeJarvis() {
        executor.execute {
            try {
                if (!Python.isStarted()) Python.start(AndroidPlatform(applicationContext))
                val module = Python.getInstance().getModule("android_bridge")
                val message = module.callAttr(
                    "initialize",
                    filesDir.absolutePath,
                    BuildConfig.JARVIS_JAMENDO_CLIENT_ID
                ).toString()
                pythonReady = true
                module.callAttr("set_auto_research", autoResearchEnabled)
                runOnUiThread {
                    statusLabel = "Local Brain ready · Online research and streaming available"
                    appendMessage("JARVIS", message)
                    loadLibrary()
                }
            } catch (error: Exception) {
                runOnUiThread {
                    statusLabel = "Startup failed"
                    appendMessage("JARVIS", "I could not start the local Brain: ${error.message}")
                }
            }
        }
    }

    private fun submitCommand(command: String, speak: Boolean = true, research: Boolean = false) {
        val cleaned = command.trim()
        if (cleaned.isEmpty() || isProcessing) return
        isProcessing = true
        activeRequestIsResearch = research
        composerText = ""
        getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
            .edit().putString("draft_message", "").apply()
        appendMessage("You", cleaned)
        statusLabel = "Processing..."
        executor.execute {
            try {
                if (!pythonReady) throw IllegalStateException("JARVIS is still starting")
                val bridge = Python.getInstance().getModule("android_bridge")
                val response = bridge.callAttr("process", cleaned).toString()
                val musicResponse = response.startsWith("Now playing", ignoreCase = true) ||
                    response.startsWith("Choose a track", ignoreCase = true) ||
                    response.startsWith("Online matches", ignoreCase = true) ||
                    response.startsWith("Music paused", ignoreCase = true) ||
                    response.startsWith("Music resumed", ignoreCase = true) ||
                    response.startsWith("Music stopped", ignoreCase = true) ||
                    response.startsWith("Single-track loop", ignoreCase = true) ||
                    response.startsWith("Download ", ignoreCase = true)
                val spoken = if (speak && autoSpeakEnabled && !musicResponse) {
                    try { bridge.callAttr("speech_text", response).toString() } catch (_: Exception) { "" }
                } else ""
                val reportPersisted = !research || persistResearchResult(response)
                runOnUiThread {
                    isProcessing = false
                    activeRequestIsResearch = false
                    statusLabel = "Ready"
                    appendMessage("JARVIS", response)
                    if (research) {
                        researchResult = response
                        researchStatus = if (reportPersisted) {
                            "Research completed · Report saved on this device"
                        } else {
                            "Research completed · Could not save a restart-safe copy"
                        }
                        getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
                            .edit().putString("research_status", researchStatus).apply()
                        loadLibrary()
                    }
                    if (spoken.isNotBlank()) {
                        textToSpeech?.speak(spoken, TextToSpeech.QUEUE_FLUSH, null, "jarvis-answer")
                    }
                }
            } catch (error: Exception) {
                runOnUiThread {
                    isProcessing = false
                    activeRequestIsResearch = false
                    statusLabel = if (pythonReady) "Ready" else "Starting local Brain..."
                    if (research) {
                        researchStatus = "Research failed: ${error.message}"
                        getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
                            .edit().putString("research_status", researchStatus).apply()
                    }
                    appendMessage("JARVIS", "Request failed: ${error.message}")
                }
            }
        }
    }

    private fun validDestination(value: String?): String {
        return value?.takeIf { it in setOf("CHAT", "HISTORY", "LIBRARY", "RESEARCH", "SETTINGS") } ?: "CHAT"
    }

    private fun persistResearchResult(content: String): Boolean {
        val store = AtomicFile(File(filesDir, "latest_research_result.txt"))
        var output: FileOutputStream? = null
        return try {
            val stream = store.startWrite()
            output = stream
            stream.write(content.toByteArray(Charsets.UTF_8))
            store.finishWrite(stream)
            true
        } catch (_: Exception) {
            output?.let { store.failWrite(it) }
            false
        }
    }

    private fun restoreResearchResult(): String {
        return try {
            AtomicFile(File(filesDir, "latest_research_result.txt"))
                .openRead().bufferedReader(Charsets.UTF_8).use { it.readText() }
        } catch (_: Exception) {
            ""
        }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putString("active_destination", activeDestination)
        outState.putString("composer_text", composerText)
        outState.putString("research_query", researchQuery)
        outState.putString("research_status", researchStatus)
        outState.putBoolean("was_processing", isProcessing)
        outState.putBoolean("was_researching", isProcessing && activeRequestIsResearch)
        outState.putBoolean("was_listening", isVoiceSessionActive)
        super.onSaveInstanceState(outState)
    }

    private fun appendMessage(speaker: String, message: String) {
        messages.add(JarvisMessage(speaker = speaker, content = message))
        while (messages.size > 300) messages.removeAt(0)
        persistMessages()
    }

    private fun restoreMessages() {
        val stored = getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
            .getString("conversation_history", "[]") ?: "[]"
        try {
            val array = JSONArray(stored)
            for (index in 0 until array.length()) {
                val item = array.getJSONObject(index)
                messages.add(
                    JarvisMessage(
                        speaker = item.optString("speaker", "JARVIS"),
                        content = item.optString("content", ""),
                        timestamp = item.optLong("timestamp", System.currentTimeMillis())
                    )
                )
            }
        } catch (_: Exception) {
            messages.clear()
        }
    }

    private fun clearConversationHistory() {
        messages.clear()
        getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
            .edit().remove("conversation_history").apply()
    }

    private fun persistMessages() {
        val array = JSONArray()
        messages.forEach { message ->
            array.put(JSONObject().apply {
                put("speaker", message.speaker)
                put("content", message.content)
                put("timestamp", message.timestamp)
            })
        }
        getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
            .edit().putString("conversation_history", array.toString()).apply()
    }

    private fun loadLibrary() {
        if (!pythonReady) {
            libraryStatus = "The local Brain is still starting."
            return
        }
        libraryStatus = "Refreshing from local databases…"
        executor.execute {
            try {
                val payload = Python.getInstance().getModule("android_bridge")
                    .callAttr("get_library_items").toString()
                val root = JSONObject(payload)
                val array = root.optJSONArray("items") ?: JSONArray()
                val loaded = ArrayList<LibraryItem>(array.length())
                for (index in 0 until array.length()) {
                    val item = array.getJSONObject(index)
                    loaded += LibraryItem(
                        title = item.optString("title"),
                        detail = item.optString("detail"),
                        category = item.optString("category", "Knowledge"),
                        source = item.optString("source")
                    )
                }
                val counts = root.optJSONObject("counts") ?: JSONObject()
                runOnUiThread {
                    libraryItems = loaded
                    libraryStatus = "${loaded.size} items · ${counts.optInt("memory")} memories · " +
                        "${counts.optInt("knowledge")} knowledge · ${counts.optInt("research")} researched pages"
                }
            } catch (error: Exception) {
                runOnUiThread { libraryStatus = "Could not load Library: ${error.message}" }
            }
        }
    }

    private fun startResearch() {
        if (isProcessing) return
        val cleaned = researchQuery.trim()
        if (cleaned.isEmpty()) return
        researchStatus = "Researching… JARVIS is gathering and checking sources."
        activeDestination = "RESEARCH"
        getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
            .edit().putString("active_destination", "RESEARCH")
            .putString("research_query", researchQuery).apply()
        submitCommand("research $cleaned", speak = false, research = true)
    }

    private fun updateAutoSpeak(enabled: Boolean) {
        autoSpeakEnabled = enabled
        getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
            .edit().putBoolean("auto_speak", enabled).apply()
    }

    private fun updateAutoResearch(enabled: Boolean) {
        autoResearchEnabled = enabled
        getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
            .edit().putBoolean("auto_research", enabled).apply()
        if (!pythonReady) return
        executor.execute {
            try {
                Python.getInstance().getModule("android_bridge")
                    .callAttr("set_auto_research", enabled)
            } catch (error: Exception) {
                runOnUiThread {
                    statusLabel = "Settings update failed"
                    appendMessage("JARVIS", "Could not update automatic research: ${error.message}")
                }
            }
        }
    }

    private fun exportLastReport() {
        val savedResult = researchResult
        if (!pythonReady && savedResult.isBlank()) {
            appendMessage("JARVIS", "The local Brain is still starting. Please try again shortly.")
            return
        }
        executor.execute {
            val brainReport = if (pythonReady) {
                try {
                    Python.getInstance().getModule("android_bridge")
                        .callAttr("get_last_report_text").toString()
                } catch (_: Exception) {
                    ""
                }
            } else {
                ""
            }
            val content = brainReport.ifBlank { savedResult }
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

    private fun startVoiceInput() {
        if (isProcessing) return
        // A recognition session remains active until final results/error arrive. Android
        // calls onEndOfSpeech before delivering that terminal callback, so isListening
        // alone is not a safe guard against starting a second recognizer.
        if (isVoiceSessionActive) {
            speechRecognizer?.let { releaseSpeechRecognizer(it, cancel = true) }
            statusLabel = "Ready"
            return
        }
        if (microphonePermissionRequestPending) return
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            val preferences = getSharedPreferences("jarvis_preferences", MODE_PRIVATE)
            val requestedBefore = preferences.getBoolean("microphone_permission_requested", false)
            val canAskAgain = ActivityCompat.shouldShowRequestPermissionRationale(
                this, Manifest.permission.RECORD_AUDIO
            )
            if (requestedBefore && !canAskAgain) {
                appendMessage(
                    "JARVIS",
                    "Microphone access is disabled. To use Voice, open Android Settings > Apps > JARVIS > Permissions and allow Microphone. Text chat remains available."
                )
                return
            }
            preferences.edit().putBoolean("microphone_permission_requested", true).apply()
            microphonePermissionRequestPending = true
            microphonePermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)
            return
        }
        beginVoiceRecognition()
    }

    private fun beginVoiceRecognition() {
        if (isProcessing || isVoiceSessionActive) return
        if (!SpeechRecognizer.isRecognitionAvailable(this)) {
            appendMessage("JARVIS", "Speech recognition is not available on this device. You can still type commands.")
            return
        }

        val recognizer = try {
            SpeechRecognizer.createSpeechRecognizer(this)
        } catch (error: Exception) {
            appendMessage("JARVIS", "Could not create voice input: ${error.message}")
            return
        }
        speechRecognizer = recognizer
        isVoiceSessionActive = true
        recognizer.setRecognitionListener(object : RecognitionListener {
            override fun onReadyForSpeech(params: Bundle?) {
                runOnUiThread {
                    if (speechRecognizer !== recognizer) return@runOnUiThread
                    isListening = true
                    statusLabel = "Listening..."
                }
            }

            override fun onBeginningOfSpeech() = Unit
            override fun onRmsChanged(rmsdB: Float) = Unit
            override fun onBufferReceived(buffer: ByteArray?) = Unit

            override fun onEndOfSpeech() {
                runOnUiThread {
                    if (speechRecognizer !== recognizer) return@runOnUiThread
                    // Keep the session lock until onResults/onError. A second tap can
                    // still cancel it through isVoiceSessionActive.
                    isListening = false
                    statusLabel = "Processing voice..."
                }
            }

            override fun onError(error: Int) {
                runOnUiThread {
                    if (speechRecognizer !== recognizer) return@runOnUiThread
                    releaseSpeechRecognizer(recognizer)
                    statusLabel = "Ready"
                    val reason = when (error) {
                        SpeechRecognizer.ERROR_AUDIO -> "Microphone audio failed. Check the microphone and try again."
                        SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> "Microphone permission is required for voice input."
                        SpeechRecognizer.ERROR_NETWORK,
                        SpeechRecognizer.ERROR_NETWORK_TIMEOUT -> "Speech recognition could not reach its recognition service. Check connectivity or type your request."
                        SpeechRecognizer.ERROR_NO_MATCH,
                        SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> "I did not catch that. Please speak clearly and try again."
                        SpeechRecognizer.ERROR_RECOGNIZER_BUSY -> "Voice recognition is busy. Please try again in a moment."
                        else -> "Voice recognition stopped unexpectedly. Please try again or type your request."
                    }
                    appendMessage("JARVIS", reason)
                }
            }

            override fun onResults(results: Bundle?) {
                val text = results?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull()
                runOnUiThread {
                    if (speechRecognizer !== recognizer) return@runOnUiThread
                    releaseSpeechRecognizer(recognizer)
                    statusLabel = "Ready"
                    if (text.isNullOrBlank()) {
                        appendMessage("JARVIS", "I did not catch that. Please try again or type your request.")
                    } else {
                        submitCommand(text)
                    }
                }
            }

            override fun onPartialResults(partialResults: Bundle?) = Unit
            override fun onEvent(eventType: Int, params: Bundle?) = Unit
        })

        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-IN")
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        }
        try {
            recognizer.startListening(intent)
            isListening = true
            statusLabel = "Listening..."
        } catch (error: Exception) {
            releaseSpeechRecognizer(recognizer)
            statusLabel = "Ready"
            appendMessage("JARVIS", "Could not start voice input: ${error.message}")
        }
    }

    private fun releaseSpeechRecognizer(recognizer: SpeechRecognizer, cancel: Boolean = false) {
        // Ignore late callbacks from an old recognizer. This also makes release
        // idempotent when Activity teardown races a terminal callback.
        if (speechRecognizer !== recognizer) return
        speechRecognizer = null
        isVoiceSessionActive = false
        isListening = false
        if (cancel) {
            try {
                recognizer.cancel()
            } catch (_: Exception) {
                // The recognizer may already have stopped.
            }
        }
        try {
            recognizer.destroy()
        } catch (_: Exception) {
            // The recognizer may already have been released by Activity teardown.
        }
    }

    override fun onInit(statusCode: Int) {
        if (statusCode == TextToSpeech.SUCCESS) {
            val languageStatus = textToSpeech?.setLanguage(Locale("en", "IN"))
            if (languageStatus == TextToSpeech.LANG_MISSING_DATA ||
                languageStatus == TextToSpeech.LANG_NOT_SUPPORTED) {
                runOnUiThread { statusLabel = "English voice data unavailable · Text chat is ready" }
            }
        } else {
            runOnUiThread { statusLabel = "Text-to-speech unavailable · Text chat is ready" }
        }
    }

    override fun onDestroy() {
        speechRecognizer?.let { recognizer ->
            releaseSpeechRecognizer(recognizer, cancel = true)
        }
        isListening = false
        isVoiceSessionActive = false
        textToSpeech?.stop()
        textToSpeech?.shutdown()
        executor.shutdownNow()
        super.onDestroy()
    }
}
