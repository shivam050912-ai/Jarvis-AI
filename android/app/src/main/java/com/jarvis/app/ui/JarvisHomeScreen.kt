package com.jarvis.app.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.border
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.jarvis.app.ui.theme.AuroraBackground
import com.jarvis.app.ui.theme.AuroraBlue
import com.jarvis.app.ui.theme.AuroraCyan
import com.jarvis.app.ui.theme.AuroraOutline
import com.jarvis.app.ui.theme.AuroraSurface
import com.jarvis.app.ui.theme.AuroraTextPrimary
import com.jarvis.app.ui.theme.AuroraTextSecondary
import com.jarvis.app.ui.theme.AuroraUserBubble
import com.jarvis.app.ui.components.AuroraActionChip
import com.jarvis.app.ui.components.AuroraCoreOrb
import com.jarvis.app.ui.components.AuroraStatusPill
import com.jarvis.app.ui.components.AuroraPanel
import com.jarvis.app.ui.components.AuroraRoundAction

@Composable
fun JarvisChatScreen(
    messages: List<JarvisMessage>,
    status: String,
    isProcessing: Boolean,
    isListening: Boolean,
    composer: String,
    onComposerChange: (String) -> Unit,
    onSend: () -> Unit,
    onVoice: () -> Unit,
    onMusicAction: (String) -> Unit,
    onExportReport: () -> Unit
) {
    val messageListState = rememberLazyListState()
    LaunchedEffect(messages.size) {
        if (messages.isNotEmpty()) messageListState.animateScrollToItem(messages.lastIndex)
    }

    Surface(modifier = Modifier.fillMaxSize(), color = AuroraBackground) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .imePadding()
                .padding(horizontal = 18.dp)
        ) {
            JarvisHeader(status = status)

            if (messages.size <= 1) {
                WelcomePanel(onPrompt = { onComposerChange(it) })
            }

            LazyColumn(
                state = messageListState,
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth(),
                reverseLayout = false,
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                items(messages) { message ->
                    AnimatedVisibility(
                        visible = true,
                        enter = fadeIn(tween(260)) + slideInVertically(
                            animationSpec = tween(300, easing = FastOutSlowInEasing),
                            initialOffsetY = { it / 7 }
                        )
                    ) {
                        MessageBubble(message = message)
                    }
                }
            }

            AnimatedVisibility(visible = isProcessing) {
                ThinkingIndicator()
            }
            MusicActionStrip(onMusicAction = onMusicAction, enabled = !isProcessing)
            ComposerBar(
                value = composer,
                onValueChange = onComposerChange,
                onSend = onSend,
                onVoice = onVoice,
                enabled = !isProcessing,
                voiceActive = isListening
            )
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(top = 8.dp, bottom = 10.dp),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "PRIVATE BY DESIGN  ·  RESEARCH TXT",
                    color = AuroraTextSecondary,
                    style = MaterialTheme.typography.labelSmall,
                    letterSpacing = 1.sp
                )
                Text(
                    text = "  ·  ",
                    color = AuroraOutline,
                    style = MaterialTheme.typography.labelSmall
                )
                Text(
                    text = "EXPORT LAST REPORT",
                    modifier = Modifier
                        .clip(RoundedCornerShape(6.dp))
                        .clickable(onClick = onExportReport)
                        .background(AuroraSurface)
                        .padding(horizontal = 8.dp, vertical = 5.dp),
                    color = AuroraCyan,
                    style = MaterialTheme.typography.labelSmall,
                    maxLines = 1,
                    overflow = TextOverflow.Clip
                )
            }
        }
    }
}

@Composable
private fun JarvisHeader(status: String) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 18.dp, bottom = 12.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(
            modifier = Modifier
                .size(46.dp)
                .clip(RoundedCornerShape(15.dp))
                .background(Brush.linearGradient(listOf(AuroraCyan, AuroraBlue))),
            contentAlignment = Alignment.Center
        ) {
            Text("J", color = AuroraBackground, fontSize = 26.sp, fontWeight = FontWeight.Black)
        }
        Spacer(Modifier.width(12.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                text = "JARVIS",
                color = AuroraTextPrimary,
                fontSize = 20.sp,
                fontWeight = FontWeight.Bold,
                letterSpacing = 2.sp
            )
            Text(
                text = "PERSONAL INTELLIGENCE",
                color = AuroraTextSecondary,
                fontSize = 9.sp,
                letterSpacing = 1.45.sp
            )
        }
        StatusBadge(status)
    }
}

@Composable
private fun StatusBadge(status: String) {
    val isReady = status.contains("ready", ignoreCase = true) || status.equals("Ready", true)
    val label = when {
        isReady -> "ONLINE"
        status.contains("listen", true) -> "LISTENING"
        status.contains("process", true) -> "THINKING"
        status.contains("fail", true) -> "ATTENTION"
        else -> "STARTING"
    }
    AuroraStatusPill(label = label, active = isReady || status.contains("listen", true))
}

@Composable
private fun WelcomePanel(onPrompt: (String) -> Unit) {
    AuroraPanel(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 10.dp, bottom = 14.dp)
    ) {
      Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 16.dp, vertical = 18.dp),
        horizontalAlignment = Alignment.CenterHorizontally
      ) {
        AuroraCoreMark()
        Spacer(Modifier.height(12.dp))
        Text(
            text = "Your intelligence,\nconnected.",
            color = AuroraTextPrimary,
            fontSize = 25.sp,
            lineHeight = 31.sp,
            fontWeight = FontWeight.SemiBold
        )
        Spacer(Modifier.height(6.dp))
        Text(
            text = "Ask, explore, research or get things done.",
            color = AuroraTextSecondary,
            style = MaterialTheme.typography.bodySmall
        )
        Spacer(Modifier.height(18.dp))
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            PromptChip("Explain a concept") { onPrompt("Explain quantum computing in simple terms") }
            PromptChip("Research a topic") { onPrompt("Research the latest developments in artificial intelligence") }
            PromptChip("Help me learn") { onPrompt("Create a learning plan for Python programming") }
        }
      }
    }
}

@Composable
private fun AuroraCoreMark() {
    AuroraCoreOrb(size = 104.dp)
}

@Composable
private fun PromptChip(label: String, onClick: () -> Unit) {
    AuroraActionChip(label = label, onClick = onClick)
}

@Composable
private fun MessageBubble(message: JarvisMessage) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = if (message.isUser) Arrangement.End else Arrangement.Start
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth(if (message.isUser) 0.88f else 0.96f)
                .clip(RoundedCornerShape(18.dp))
                .background(if (message.isUser) AuroraUserBubble else AuroraAssistantBubble)
                .border(1.dp, if (message.isUser) AuroraBlue.copy(alpha = 0.28f) else AuroraOutline, RoundedCornerShape(18.dp))
                .padding(horizontal = 14.dp, vertical = 12.dp)
                .animateContentSize()
        ) {
            Text(
                text = if (message.isUser) "YOU" else "JARVIS",
                color = if (message.isUser) AuroraBlue else AuroraCyan,
                style = MaterialTheme.typography.labelSmall,
                letterSpacing = 1.1.sp
            )
            Spacer(Modifier.height(5.dp))
            Text(
                text = message.content,
                color = AuroraTextPrimary,
                style = MaterialTheme.typography.bodyMedium
            )
        }
    }
}

@Composable
private fun ThinkingIndicator() {
    val transition = rememberInfiniteTransition(label = "jarvis-thinking")
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 2.dp, bottom = 5.dp)
            .semantics { contentDescription = "JARVIS is thinking" },
        horizontalArrangement = Arrangement.Center,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text("JARVIS is thinking", color = AuroraTextSecondary, style = MaterialTheme.typography.labelSmall)
        Spacer(Modifier.width(9.dp))
        repeat(3) { index ->
            val alpha by transition.animateFloat(
                initialValue = 0.25f,
                targetValue = 1f,
                animationSpec = infiniteRepeatable(
                    animation = tween(650, delayMillis = index * 150, easing = FastOutSlowInEasing),
                    repeatMode = RepeatMode.Reverse
                ),
                label = "thinking-dot-$index"
            )
            Box(
                modifier = Modifier
                    .padding(horizontal = 2.dp)
                    .size(5.dp)
                    .clip(CircleShape)
                    .background(AuroraCyan.copy(alpha = alpha))
            )
        }
    }
}

@Composable
private fun MusicActionStrip(onMusicAction: (String) -> Unit, enabled: Boolean) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 8.dp)
            .horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(7.dp)
    ) {
        listOf(
            "Previous" to "previous song",
            "Pause" to "pause music",
            "Resume" to "resume music",
            "Next" to "next song",
            "Loop" to ":loop",
            "Download" to ":download"
        ).forEach { (label, command) ->
            AuroraActionChip(label = label, onClick = { onMusicAction(command) }, enabled = enabled)
        }
    }
}

@Composable
private fun ComposerBar(
    value: String,
    onValueChange: (String) -> Unit,
    onSend: () -> Unit,
    onVoice: () -> Unit,
    enabled: Boolean,
    voiceActive: Boolean
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(22.dp))
            .background(AuroraSurface)
            .border(1.dp, AuroraOutline, RoundedCornerShape(22.dp))
            .padding(start = 15.dp, end = 8.dp, top = 8.dp, bottom = 8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(modifier = Modifier.weight(1f), contentAlignment = Alignment.CenterStart) {
            if (value.isEmpty()) {
                Text("Message JARVIS...", color = AuroraTextSecondary, style = MaterialTheme.typography.bodyMedium)
            }
            BasicTextField(
                value = value,
                onValueChange = onValueChange,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 9.dp),
                textStyle = MaterialTheme.typography.bodyMedium.copy(color = AuroraTextPrimary),
                cursorBrush = SolidColor(AuroraCyan),
                singleLine = true,
                enabled = enabled,
                keyboardOptions = KeyboardOptions.Default.copy(imeAction = ImeAction.Send),
                keyboardActions = KeyboardActions(onSend = { if (enabled) onSend() })
            )
        }
        Spacer(Modifier.width(7.dp))
        AuroraRoundAction(
            symbol = if (voiceActive) "×" else "◉",
            description = if (voiceActive) "Stop voice input" else "Start voice input",
            onClick = onVoice,
            enabled = enabled || voiceActive
        )
        Spacer(Modifier.width(7.dp))
        AuroraRoundAction(
            symbol = "↑",
            description = "Send message",
            onClick = onSend,
            enabled = enabled && value.isNotBlank()
        )
    }
}

