package com.jarvis.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.TextButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.jarvis.app.ui.components.AuroraActionChip
import com.jarvis.app.ui.components.AuroraPanel
import com.jarvis.app.ui.theme.AuroraBackground
import com.jarvis.app.ui.theme.AuroraBlue
import com.jarvis.app.ui.theme.AuroraCyan
import com.jarvis.app.ui.theme.AuroraOutline
import com.jarvis.app.ui.theme.AuroraSurface
import com.jarvis.app.ui.theme.AuroraSurfaceRaised
import com.jarvis.app.ui.theme.AuroraTextPrimary
import com.jarvis.app.ui.theme.AuroraTextSecondary

private data class HistoryEntry(
    val timestamp: Long,
    val prompt: String,
    val reply: String
)

private enum class AppDestination(val label: String, val symbol: String) {
    CHAT("Chat", "◉"),
    HISTORY("History", "↺"),
    LIBRARY("Library", "▤"),
    RESEARCH("Research", "⌕"),
    SETTINGS("Settings", "⚙")
}

@Composable
fun JarvisHomeScreen(
    messages: List<JarvisMessage>,
    status: String,
    isProcessing: Boolean,
    isListening: Boolean,
    composer: String,
    onComposerChange: (String) -> Unit,
    onSend: () -> Unit,
    onVoice: () -> Unit,
    onMusicAction: (String) -> Unit,
    onExportReport: () -> Unit,
    destination: String,
    onDestinationChange: (String) -> Unit,
    onOpenHistory: (String) -> Unit,
    onClearHistory: () -> Unit,
    libraryItems: List<LibraryItem>,
    libraryStatus: String,
    onRefreshLibrary: () -> Unit,
    researchQuery: String,
    onResearchQueryChange: (String) -> Unit,
    researchStatus: String,
    researchResult: String,
    onRunResearch: () -> Unit,
    autoSpeak: Boolean,
    onAutoSpeakChange: (Boolean) -> Unit,
    autoResearch: Boolean,
    onAutoResearchChange: (Boolean) -> Unit
) {
    val selected = AppDestination.values().firstOrNull { it.name == destination } ?: AppDestination.CHAT
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(AuroraBackground)
            .windowInsetsPadding(WindowInsets.safeDrawing)
    ) {
        Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
            when (selected) {
                AppDestination.CHAT -> JarvisChatScreen(
                    messages = messages,
                    status = status,
                    isProcessing = isProcessing,
                    isListening = isListening,
                    composer = composer,
                    onComposerChange = onComposerChange,
                    onSend = onSend,
                    onVoice = onVoice,
                    onMusicAction = onMusicAction,
                    onExportReport = onExportReport
                )
                AppDestination.HISTORY -> HistoryScreen(
                    messages = messages,
                    onOpen = onOpenHistory,
                    onClear = onClearHistory
                )
                AppDestination.LIBRARY -> LibraryScreen(
                    items = libraryItems,
                    status = libraryStatus,
                    onRefresh = onRefreshLibrary
                )
                AppDestination.RESEARCH -> ResearchScreen(
                    query = researchQuery,
                    onQueryChange = onResearchQueryChange,
                    status = researchStatus,
                    isProcessing = isProcessing,
                    result = researchResult,
                    onRun = onRunResearch,
                    onExport = onExportReport
                )
                AppDestination.SETTINGS -> SettingsScreen(
                    autoSpeak = autoSpeak,
                    onAutoSpeakChange = onAutoSpeakChange,
                    autoResearch = autoResearch,
                    onAutoResearchChange = onAutoResearchChange
                )
            }
        }
        BottomNavigation(selected = selected, onSelect = onDestinationChange)
    }
}

@Composable
private fun BottomNavigation(selected: AppDestination, onSelect: (String) -> Unit) {
    Surface(color = AuroraSurface, tonalElevation = 5.dp) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 5.dp, vertical = 7.dp),
            horizontalArrangement = Arrangement.SpaceAround,
            verticalAlignment = Alignment.CenterVertically
        ) {
            AppDestination.values().forEach { destination ->
                val active = destination == selected
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(13.dp))
                        .clickable { onSelect(destination.name) }
                        .semantics { contentDescription = "Open ${destination.label}" }
                        .background(if (active) AuroraSurfaceRaised else AuroraSurface)
                        .padding(vertical = 7.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(3.dp)
                ) {
                    Text(
                        text = destination.symbol,
                        color = if (active) AuroraCyan else AuroraTextSecondary,
                        fontSize = 19.sp,
                        fontWeight = FontWeight.SemiBold
                    )
                    Text(
                        text = destination.label,
                        color = if (active) AuroraTextPrimary else AuroraTextSecondary,
                        fontSize = 10.sp,
                        fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal
                    )
                }
            }
        }
    }
}

@Composable
private fun ScreenHeader(title: String, subtitle: String) {
    Column(modifier = Modifier.fillMaxWidth().padding(start = 20.dp, end = 20.dp, top = 22.dp, bottom = 16.dp)) {
        Text(title, color = AuroraTextPrimary, fontSize = 25.sp, fontWeight = FontWeight.Bold)
        Spacer(Modifier.height(4.dp))
        Text(subtitle, color = AuroraTextSecondary, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun HistoryScreen(
    messages: List<JarvisMessage>,
    onOpen: (String) -> Unit,
    onClear: () -> Unit
) {
    var searchQuery by rememberSaveable { mutableStateOf("") }
    var showClearConfirmation by rememberSaveable { mutableStateOf(false) }
    val conversations = messages.withIndex()
        .filter { it.value.isUser }
        .map { indexed ->
            val nextPrompt = (indexed.index + 1 until messages.size)
                .firstOrNull { messages[it].isUser } ?: messages.size
            val reply = messages.subList(indexed.index + 1, nextPrompt)
                .firstOrNull { !it.isUser }?.content.orEmpty()
            HistoryEntry(indexed.value.timestamp, indexed.value.content, reply)
        }
    val filtered = if (searchQuery.isBlank()) conversations else conversations.filter { entry ->
        entry.prompt.contains(searchQuery, ignoreCase = true) ||
            entry.reply.contains(searchQuery, ignoreCase = true)
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(AuroraBackground)
            .windowInsetsPadding(WindowInsets.safeDrawing)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(end = 18.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(modifier = Modifier.weight(1f)) {
                ScreenHeader("History", "Your recent conversations, stored on this device")
            }
            if (conversations.isNotEmpty()) {
                TextButton(onClick = { showClearConfirmation = true }) {
                    Text("CLEAR", color = AuroraCyan, fontWeight = FontWeight.Bold)
                }
            }
        }
        SearchInput(
            value = searchQuery,
            onValueChange = { searchQuery = it },
            placeholder = "Search questions and answers"
        )
        Text(
            text = "${filtered.size} of ${conversations.size} conversations",
            color = AuroraTextSecondary,
            style = MaterialTheme.typography.labelSmall,
            modifier = Modifier.padding(horizontal = 20.dp, vertical = 8.dp)
        )
        if (filtered.isEmpty()) {
            if (conversations.isEmpty()) {
                EmptyState("No conversations yet", "Your questions and JARVIS replies will appear here after your first chat.")
            } else {
                EmptyState("No matching conversations", "Try another word or clear the search field.")
            }
        } else {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 18.dp, vertical = 4.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                itemsIndexed(filtered, key = { index, entry -> "${entry.timestamp}-$index" }) { _, entry ->
                    AuroraPanel(modifier = Modifier.fillMaxWidth()) {
                        Column(modifier = Modifier.fillMaxWidth().padding(15.dp)) {
                            Text("YOU", color = AuroraCyan, fontSize = 9.sp, letterSpacing = 1.2.sp, fontWeight = FontWeight.Bold)
                            Text(entry.prompt, color = AuroraTextPrimary, style = MaterialTheme.typography.bodyMedium, maxLines = 3, overflow = TextOverflow.Ellipsis)
                            if (entry.reply.isNotBlank()) {
                                Spacer(Modifier.height(8.dp))
                                Text("JARVIS", color = AuroraTextSecondary, fontSize = 9.sp, letterSpacing = 1.1.sp, fontWeight = FontWeight.Bold)
                                Text(entry.reply, color = AuroraTextSecondary, style = MaterialTheme.typography.bodySmall, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            }
                            Spacer(Modifier.height(10.dp))
                            Text(
                                "USE IN CHAT  ↗",
                                color = AuroraCyan,
                                fontSize = 10.sp,
                                fontWeight = FontWeight.Bold,
                                modifier = Modifier.clickable { onOpen(entry.prompt) }
                            )
                        }
                    }
                }
            }
        }
    }

    if (showClearConfirmation) {
        AlertDialog(
            onDismissRequest = { showClearConfirmation = false },
            title = { Text("Clear conversation history?") },
            text = {
                Text("This removes chat messages stored on this device. Saved Library memories, knowledge and research documents will not be deleted.")
            },
            confirmButton = {
                TextButton(onClick = {
                    showClearConfirmation = false
                    searchQuery = ""
                    onClear()
                }) {
                    Text("Clear history", color = AuroraCyan)
                }
            },
            dismissButton = {
                TextButton(onClick = { showClearConfirmation = false }) {
                    Text("Cancel", color = AuroraTextSecondary)
                }
            }
        )
    }
}

@Composable
private fun LibraryScreen(items: List<LibraryItem>, status: String, onRefresh: () -> Unit) {
    var searchQuery by rememberSaveable { mutableStateOf("") }
    val filtered = if (searchQuery.isBlank()) items else items.filter { item ->
        item.title.contains(searchQuery, ignoreCase = true) ||
            item.detail.contains(searchQuery, ignoreCase = true) ||
            item.category.contains(searchQuery, ignoreCase = true) ||
            item.source.contains(searchQuery, ignoreCase = true)
    }
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(AuroraBackground)
            .windowInsetsPadding(WindowInsets.safeDrawing)
    ) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(end = 18.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Box(modifier = Modifier.weight(1f)) {
                ScreenHeader("Library", "Saved memory, curated knowledge and researched pages")
            }
            AuroraActionChip(label = "Refresh", onClick = onRefresh)
        }
        Text(status, color = AuroraTextSecondary, style = MaterialTheme.typography.labelSmall, modifier = Modifier.padding(horizontal = 20.dp, vertical = 4.dp))
        SearchInput(
            value = searchQuery,
            onValueChange = { searchQuery = it },
            placeholder = "Search saved knowledge"
        )
        if (filtered.isEmpty()) {
            when {
                status.contains("refreshing", ignoreCase = true) -> EmptyState("Loading Library", "JARVIS is reading your local memory and knowledge databases.")
                status.contains("could not load", ignoreCase = true) -> EmptyState("Library unavailable", "Check that the local Brain is running, then refresh the Library.")
                items.isNotEmpty() -> EmptyState("No matching items", "Try another search term.")
                else -> EmptyState("Your Library is empty", "Saved facts, knowledge entries and pages collected by Research will appear here.")
            }
        } else {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 18.dp, vertical = 8.dp),
                verticalArrangement = Arrangement.spacedBy(9.dp)
            ) {
                items(filtered) { item ->
                    AuroraPanel(modifier = Modifier.fillMaxWidth()) {
                        Column(modifier = Modifier.fillMaxWidth().padding(14.dp)) {
                            Text(item.category.uppercase(), color = AuroraCyan, fontSize = 9.sp, letterSpacing = 1.1.sp, fontWeight = FontWeight.Bold)
                            Spacer(Modifier.height(5.dp))
                            Text(item.title, color = AuroraTextPrimary, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.titleSmall)
                            if (item.detail.isNotBlank()) {
                                Spacer(Modifier.height(4.dp))
                                Text(item.detail, color = AuroraTextSecondary, style = MaterialTheme.typography.bodySmall, maxLines = 3, overflow = TextOverflow.Ellipsis)
                            }
                            if (item.source.isNotBlank()) {
                                Spacer(Modifier.height(6.dp))
                                Text(item.source, color = AuroraBlue, fontSize = 10.sp, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SearchInput(value: String, onValueChange: (String) -> Unit, placeholder: String) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 18.dp, vertical = 4.dp)
            .clip(RoundedCornerShape(13.dp))
            .background(AuroraSurface)
            .padding(horizontal = 13.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text("⌕", color = AuroraCyan, fontSize = 18.sp)
        Spacer(Modifier.width(8.dp))
        Box(modifier = Modifier.weight(1f)) {
            if (value.isEmpty()) Text(placeholder, color = AuroraTextSecondary, style = MaterialTheme.typography.bodySmall)
            BasicTextField(
                value = value,
                onValueChange = onValueChange,
                modifier = Modifier.fillMaxWidth(),
                textStyle = MaterialTheme.typography.bodySmall.copy(color = AuroraTextPrimary),
                cursorBrush = SolidColor(AuroraCyan),
                singleLine = true
            )
        }
        if (value.isNotEmpty()) {
            Text(
                "×",
                color = AuroraTextSecondary,
                modifier = Modifier.clickable { onValueChange("") }.semantics { contentDescription = "Clear search" }
            )
        }
    }
}

@Composable
private fun ResearchScreen(
    query: String,
    onQueryChange: (String) -> Unit,
    status: String,
    isProcessing: Boolean,
    result: String,
    onRun: () -> Unit,
    onExport: () -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(AuroraBackground)
            .verticalScroll(rememberScrollState())
            .imePadding()
    ) {
        ScreenHeader("Research", "Multi-source research powered by the JARVIS Brain")
        Column(modifier = Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            AuroraPanel(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(15.dp)) {
                    Text("RESEARCH QUESTION", color = AuroraCyan, fontSize = 10.sp, letterSpacing = 1.1.sp, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(10.dp))
                    BasicTextField(
                        value = query,
                        onValueChange = onQueryChange,
                        modifier = Modifier.fillMaxWidth().padding(vertical = 6.dp),
                        textStyle = MaterialTheme.typography.bodyLarge.copy(color = AuroraTextPrimary),
                        cursorBrush = SolidColor(AuroraCyan),
                        minLines = 2,
                        maxLines = 4,
                        keyboardOptions = KeyboardOptions.Default.copy(imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { if (!isProcessing) onRun() }),
                        decorationBox = { inner ->
                            Box {
                                if (query.isEmpty()) Text("What should JARVIS investigate?", color = AuroraTextSecondary)
                                inner()
                            }
                        }
                    )
                    Spacer(Modifier.height(12.dp))
                    Button(
                        onClick = onRun,
                        enabled = query.isNotBlank() && !isProcessing,
                        colors = ButtonDefaults.buttonColors(containerColor = AuroraCyan, contentColor = AuroraBackground)
                    ) {
                        Text(if (isProcessing) "Researching…" else "Start research", fontWeight = FontWeight.Bold)
                    }
                }
            }
            Text(status, color = AuroraTextSecondary, style = MaterialTheme.typography.bodySmall)
            if (isProcessing) {
                Text("JARVIS is searching, extracting and checking available sources.", color = AuroraCyan, style = MaterialTheme.typography.labelSmall)
            }
            if (result.isNotBlank()) {
                AuroraPanel(modifier = Modifier.fillMaxWidth()) {
                    Column(modifier = Modifier.padding(15.dp)) {
                        Text("LATEST RESULT", color = AuroraCyan, fontSize = 10.sp, letterSpacing = 1.1.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(7.dp))
                        SelectionContainer {
                            Text(result, color = AuroraTextPrimary, style = MaterialTheme.typography.bodySmall)
                        }
                        Spacer(Modifier.height(10.dp))
                        AuroraActionChip(label = "Export report", onClick = onExport)
                    }
                }
            }
        }
        Spacer(Modifier.height(22.dp))
    }
}

@Composable
private fun SettingsScreen(
    autoSpeak: Boolean,
    onAutoSpeakChange: (Boolean) -> Unit,
    autoResearch: Boolean,
    onAutoResearchChange: (Boolean) -> Unit
) {
    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(AuroraBackground)
            .windowInsetsPadding(WindowInsets.safeDrawing)
    ) {
        ScreenHeader("Settings", "Control how JARVIS responds and researches")
        Column(modifier = Modifier.padding(horizontal = 18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            SettingRow(
                title = "Automatic voice replies",
                detail = "Speak JARVIS answers aloud using Android text-to-speech.",
                checked = autoSpeak,
                onCheckedChange = onAutoSpeakChange
            )
            SettingRow(
                title = "Automatic online research",
                detail = "When local knowledge is insufficient, allow the Brain to research online.",
                checked = autoResearch,
                onCheckedChange = onAutoResearchChange
            )
            AuroraPanel(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(15.dp)) {
                    Text("PRIVACY & STORAGE", color = AuroraCyan, fontSize = 10.sp, letterSpacing = 1.1.sp, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(7.dp))
                    Text("Conversation history and preferences are stored locally in this app. JARVIS uses its embedded local Brain; online access is used for fresh research and connected services.", color = AuroraTextSecondary, style = MaterialTheme.typography.bodySmall)
                }
            }
            AuroraPanel(modifier = Modifier.fillMaxWidth()) {
                Column(modifier = Modifier.padding(15.dp)) {
                    Text("DARK AURORA", color = AuroraTextPrimary, fontWeight = FontWeight.SemiBold)
                    Text("JARVIS Android · Private assistant experience", color = AuroraTextSecondary, style = MaterialTheme.typography.bodySmall)
                }
            }
        }
    }
}

@Composable
private fun SettingRow(title: String, detail: String, checked: Boolean, onCheckedChange: (Boolean) -> Unit) {
    AuroraPanel(modifier = Modifier.fillMaxWidth()) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(14.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(modifier = Modifier.weight(1f).padding(end = 10.dp)) {
                Text(title, color = AuroraTextPrimary, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyMedium)
                Spacer(Modifier.height(4.dp))
                Text(detail, color = AuroraTextSecondary, style = MaterialTheme.typography.bodySmall)
            }
            Switch(checked = checked, onCheckedChange = onCheckedChange)
        }
    }
}

@Composable
private fun EmptyState(title: String, detail: String) {
    Column(
        modifier = Modifier.fillMaxSize().padding(horizontal = 36.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Text(title, color = AuroraTextPrimary, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.titleMedium)
        Spacer(Modifier.height(6.dp))
        Text(detail, color = AuroraTextSecondary, style = MaterialTheme.typography.bodySmall)
    }
}
