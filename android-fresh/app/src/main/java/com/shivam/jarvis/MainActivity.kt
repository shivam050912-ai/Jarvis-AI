package com.shivam.jarvis

import android.Manifest
import android.content.ActivityNotFoundException
import android.content.Intent
import android.os.Bundle
import android.speech.RecognizerIntent
import android.speech.tts.TextToSpeech
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material.icons.filled.History
import androidx.compose.material.icons.filled.KeyboardVoice
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Send
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.util.Locale
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

private val Night = Color(0xFF080D18)
private val Panel = Color(0xFF111A2A)
private val PanelSoft = Color(0xFF172338)
private val Cyan = Color(0xFF72D5FF)
private val MainText = Color(0xFFF2F7FF)
private val MutedText = Color(0xFF91A2B8)
private val UserBubble = Color(0xFF17364A)

class MainActivity : ComponentActivity() {
    private lateinit var engine: JarvisEngine
    private var speaker: TextToSpeech? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (!Python.isStarted()) Python.start(AndroidPlatform(applicationContext))
        engine = JarvisEngine(applicationContext)
        speaker = TextToSpeech(this) { status ->
            if (status == TextToSpeech.SUCCESS) speaker?.language = Locale("en", "IN")
        }
        setContent {
            JarvisTheme {
                JarvisHome(engine) { text ->
                    speaker?.speak(text, TextToSpeech.QUEUE_FLUSH, null, "jarvis-answer")
                }
            }
        }
    }

    override fun onDestroy() {
        speaker?.stop()
        speaker?.shutdown()
        speaker = null
        super.onDestroy()
    }
}

@Composable
private fun JarvisTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = darkColorScheme(primary = Cyan, onPrimary = Night, background = Night, surface = Panel, onSurface = MainText),
        content = content,
    )
}

@Composable
private fun JarvisHome(engine: JarvisEngine, onSpeak: (String) -> Unit) {
    val context = LocalContext.current
    val store = remember { ChatStore(context) }
    val scope = rememberCoroutineScope()
    val listState = rememberLazyListState()
    var messages by remember { mutableStateOf(store.load()) }
    var draft by rememberSaveable { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var status by remember { mutableStateOf("Starting local brain…") }
    var menuOpen by remember { mutableStateOf(false) }
    var settingsOpen by remember { mutableStateOf(false) }
    var historyOpen by remember { mutableStateOf(false) }
    var confirmClear by remember { mutableStateOf(false) }
    var voiceOutput by rememberSaveable { mutableStateOf(true) }

    LaunchedEffect(Unit) {
        status = withContext(Dispatchers.IO) {
            runCatching { engine.initialize(); "JARVIS core ready" }
                .getOrElse { "Core startup error: ${it.message ?: "unknown error"}" }
        }
    }
    LaunchedEffect(messages.size) {
        if (messages.isNotEmpty()) listState.animateScrollToItem(messages.lastIndex)
    }

    fun send(textValue: String) {
        val question = textValue.trim()
        if (question.isEmpty() || busy) return
        draft = ""
        messages = messages + store.add("user", question)
        busy = true
        scope.launch {
            val answer = withContext(Dispatchers.IO) {
                runCatching { engine.ask(question) }
                    .getOrElse { "JARVIS could not process this request: ${it.message ?: "Please try again."}" }
            }
            messages = messages + store.add("assistant", answer)
            busy = false
            if (voiceOutput) onSpeak(answer)
        }
    }

    val speechLauncher = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val words = result.data?.getStringArrayListExtra(RecognizerIntent.EXTRA_RESULTS)?.firstOrNull()
        if (!words.isNullOrBlank()) draft = words
    }
    fun startSpeech() {
        val intent = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
            putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
            putExtra(RecognizerIntent.EXTRA_LANGUAGE, "en-IN")
            putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
            putExtra(RecognizerIntent.EXTRA_PROMPT, "Speak to JARVIS")
            putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1)
        }
        try { speechLauncher.launch(intent) }
        catch (_: ActivityNotFoundException) { status = "No speech recognition service is installed." }
    }
    val micPermission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) startSpeech() else status = "Microphone permission was denied."
    }

    Scaffold(
        containerColor = Night,
        bottomBar = {
            InputDock(
                value = draft,
                onValueChange = { draft = it },
                busy = busy,
                onSend = { send(draft) },
                onMic = { micPermission.launch(Manifest.permission.RECORD_AUDIO) },
                modifier = Modifier.fillMaxWidth().navigationBarsPadding().imePadding().padding(horizontal = 14.dp, vertical = 10.dp),
            )
        },
    ) { contentPadding ->
        Column(
            modifier = Modifier.fillMaxSize()
                .background(Brush.verticalGradient(listOf(Color(0xFF0C1727), Night, Night)))
                .padding(contentPadding),
        ) {
            TopBar(
                status = status,
                menuOpen = menuOpen,
                onMenu = { menuOpen = it },
                onNewChat = { menuOpen = false; confirmClear = true },
                onHistory = { menuOpen = false; historyOpen = true },
                onSettings = { menuOpen = false; settingsOpen = true },
            )
            if (messages.isEmpty()) {
                WelcomePanel(Modifier.weight(1f)) { send(it) }
            } else {
                LazyColumn(
                    state = listState,
                    modifier = Modifier.weight(1f).fillMaxWidth(),
                    contentPadding = androidx.compose.foundation.layout.PaddingValues(16.dp),
                    verticalArrangement = Arrangement.spacedBy(14.dp),
                ) {
                    items(messages, key = { it.id }) { MessageBubble(it) }
                    if (busy) item { Text("JARVIS is thinking…", color = MutedText, fontSize = 12.sp) }
                }
            }
        }
    }

    if (confirmClear) AlertDialog(
        onDismissRequest = { confirmClear = false },
        containerColor = Panel,
        title = { Text("Clear this chat?", color = MainText) },
        text = { Text("This removes the messages stored in this app's chat history. JARVIS Stack Memory is kept separately.", color = MutedText) },
        confirmButton = {
            TextButton(onClick = { store.clear(); messages = emptyList(); confirmClear = false }) { Text("Clear chat") }
        },
        dismissButton = { TextButton(onClick = { confirmClear = false }) { Text("Cancel") } },
    )
    if (settingsOpen) AlertDialog(
        onDismissRequest = { settingsOpen = false },
        containerColor = Panel,
        title = { Text("JARVIS settings", color = MainText) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                Text("Private, on-device app with local SQLite chat history.", color = MutedText)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text("Speak answers aloud", color = MainText, modifier = Modifier.weight(1f))
                    Switch(checked = voiceOutput, onCheckedChange = { voiceOutput = it })
                }
                Text("Voice input uses the Android speech service. Offline recognition needs an installed en-IN offline speech pack.", color = MutedText, fontSize = 12.sp)
                Text(status, color = Cyan, fontSize = 12.sp)
            }
        },
        confirmButton = { TextButton(onClick = { settingsOpen = false }) { Text("Done") } },
    )
    if (historyOpen) AlertDialog(
        onDismissRequest = { historyOpen = false },
        containerColor = Panel,
        title = { Text("Chat history", color = MainText) },
        text = { Text("This device stores ${messages.size} messages in its private local database.", color = MutedText) },
        confirmButton = { TextButton(onClick = { historyOpen = false }) { Text("Close") } },
    )
}

@Composable
private fun TopBar(
    status: String,
    menuOpen: Boolean,
    onMenu: (Boolean) -> Unit,
    onNewChat: () -> Unit,
    onHistory: () -> Unit,
    onSettings: () -> Unit,
) {
    Surface(color = Color(0xE60B1422), shadowElevation = 5.dp) {
        Row(
            Modifier.fillMaxWidth().padding(start = 18.dp, end = 10.dp, top = 12.dp, bottom = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                Modifier.size(42.dp).clip(CircleShape).background(Brush.linearGradient(listOf(Color(0xFF1D5A75), Color(0xFF12263D)))),
                contentAlignment = Alignment.Center,
            ) { Text("J", color = Cyan, fontSize = 25.sp, fontWeight = FontWeight.Bold) }
            Spacer(Modifier.width(11.dp))
            Column(Modifier.weight(1f)) {
                Text("JARVIS", color = MainText, fontSize = 17.sp, fontWeight = FontWeight.Bold, letterSpacing = 2.sp)
                Text(status, color = MutedText, fontSize = 10.sp, maxLines = 1)
            }
            IconButton(onClick = onNewChat) { Icon(Icons.Default.Add, "New chat", tint = MutedText) }
            Box {
                IconButton(onClick = { onMenu(true) }) { Icon(Icons.Default.MoreVert, "Menu", tint = MutedText) }
                DropdownMenu(expanded = menuOpen, onDismissRequest = { onMenu(false) }) {
                    DropdownMenuItem(text = { Text("Chat history") }, leadingIcon = { Icon(Icons.Default.History, null) }, onClick = onHistory)
                    DropdownMenuItem(text = { Text("Settings") }, leadingIcon = { Icon(Icons.Default.Settings, null) }, onClick = onSettings)
                    DropdownMenuItem(text = { Text("Clear chat") }, leadingIcon = { Icon(Icons.Default.DeleteOutline, null) }, onClick = onNewChat)
                }
            }
        }
    }
}

@Composable
private fun WelcomePanel(modifier: Modifier = Modifier, onSuggestion: (String) -> Unit) {
    Column(
        modifier = modifier.fillMaxWidth().padding(horizontal = 22.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.Start,
    ) {
        Box(
            Modifier.size(76.dp).clip(RoundedCornerShape(25.dp)).background(Brush.linearGradient(listOf(Color(0xFF174A65), Color(0xFF122239)))),
            contentAlignment = Alignment.Center,
        ) { Text("J", color = Cyan, fontSize = 43.sp, fontWeight = FontWeight.Light) }
        Spacer(Modifier.height(25.dp))
        Text("Your personal", color = MutedText, fontSize = 17.sp)
        Text("intelligence system.", color = MainText, fontSize = 29.sp, fontWeight = FontWeight.SemiBold, lineHeight = 35.sp)
        Spacer(Modifier.height(10.dp))
        Text("Ask a question, explore an idea, or continue your research.", color = MutedText, fontSize = 14.sp, lineHeight = 21.sp)
        Spacer(Modifier.height(26.dp))
        SuggestionCard("Explain a concept", "Make a difficult topic easier to understand", "Explain how neural networks learn", onSuggestion)
        Spacer(Modifier.height(10.dp))
        SuggestionCard("Research a topic", "Search, compare sources, and build a report", "research recent advances in battery technology", onSuggestion)
        Spacer(Modifier.height(10.dp))
        SuggestionCard("Ask JARVIS", "Use your local knowledge and saved memory", "What can you help me with?", onSuggestion)
    }
}

@Composable
private fun SuggestionCard(title: String, subtitle: String, prompt: String, onClick: (String) -> Unit) {
    Card(
        onClick = { onClick(prompt) },
        colors = CardDefaults.cardColors(containerColor = Panel.copy(alpha = 0.85f)),
        shape = RoundedCornerShape(17.dp),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(Modifier.padding(horizontal = 16.dp, vertical = 13.dp)) {
            Text(title, color = MainText, fontWeight = FontWeight.SemiBold, fontSize = 14.sp)
            Spacer(Modifier.height(3.dp))
            Text(subtitle, color = MutedText, fontSize = 11.sp, lineHeight = 16.sp)
        }
    }
}

@Composable
private fun MessageBubble(message: ChatMessage) {
    val user = message.role == "user"
    Row(
        Modifier.fillMaxWidth(),
        horizontalArrangement = if (user) Arrangement.End else Arrangement.Start,
        verticalAlignment = Alignment.Top,
    ) {
        if (!user) {
            Box(Modifier.padding(top = 2.dp).size(28.dp).clip(CircleShape).background(PanelSoft), contentAlignment = Alignment.Center) {
                Text("J", color = Cyan, fontWeight = FontWeight.Bold)
            }
            Spacer(Modifier.width(8.dp))
        }
        Surface(
            color = if (user) UserBubble else Panel,
            shape = RoundedCornerShape(18.dp, 18.dp, if (user) 5.dp else 18.dp, if (user) 18.dp else 5.dp),
            modifier = Modifier.fillMaxWidth(0.86f),
        ) {
            Text(message.text, color = MainText, fontSize = 14.sp, lineHeight = 21.sp, modifier = Modifier.padding(horizontal = 15.dp, vertical = 12.dp))
        }
    }
}

@Composable
private fun InputDock(
    value: String,
    onValueChange: (String) -> Unit,
    busy: Boolean,
    onSend: () -> Unit,
    onMic: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Surface(
        modifier = modifier,
        color = Panel,
        shape = RoundedCornerShape(26.dp),
        border = BorderStroke(1.dp, Color(0xFF26364D)),
        shadowElevation = 10.dp,
    ) {
        Row(Modifier.padding(horizontal = 6.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onMic, enabled = !busy) { Icon(Icons.Default.KeyboardVoice, "Voice input", tint = Cyan) }
            OutlinedTextField(
                value = value,
                onValueChange = onValueChange,
                modifier = Modifier.weight(1f),
                placeholder = { Text("Message JARVIS…", color = MutedText, fontSize = 14.sp) },
                maxLines = 4,
                shape = RoundedCornerShape(20.dp),
                colors = OutlinedTextFieldDefaults.colors(
                    focusedBorderColor = Color.Transparent,
                    unfocusedBorderColor = Color.Transparent,
                    focusedTextColor = MainText,
                    unfocusedTextColor = MainText,
                    cursorColor = Cyan,
                    focusedContainerColor = Color.Transparent,
                    unfocusedContainerColor = Color.Transparent,
                ),
            )
            IconButton(
                onClick = onSend,
                enabled = value.isNotBlank() && !busy,
                modifier = Modifier.size(43.dp).clip(CircleShape).background(if (value.isNotBlank() && !busy) Cyan else PanelSoft),
            ) { Icon(Icons.Default.Send, "Send", tint = if (value.isNotBlank() && !busy) Night else MutedText) }
        }
    }
}
