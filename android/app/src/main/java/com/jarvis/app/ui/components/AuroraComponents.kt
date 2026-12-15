package com.jarvis.app.ui.components

import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.scale
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.jarvis.app.ui.theme.AuroraBackground
import com.jarvis.app.ui.theme.AuroraBlue
import com.jarvis.app.ui.theme.AuroraCyan
import com.jarvis.app.ui.theme.AuroraOutline
import com.jarvis.app.ui.theme.AuroraSurface
import com.jarvis.app.ui.theme.AuroraSurfaceRaised
import com.jarvis.app.ui.theme.AuroraTextPrimary
import com.jarvis.app.ui.theme.AuroraTextSecondary

@Composable
fun AuroraPanel(modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    Surface(
        modifier = modifier,
        shape = RoundedCornerShape(20.dp),
        color = AuroraSurface,
        border = BorderStroke(1.dp, AuroraOutline),
        content = content
    )
}

@Composable
fun AuroraStatusPill(label: String, active: Boolean, modifier: Modifier = Modifier) {
    Row(
        modifier = modifier
            .clip(CircleShape)
            .background(AuroraSurface)
            .border(1.dp, AuroraOutline, CircleShape)
            .padding(horizontal = 11.dp, vertical = 7.dp),
        horizontalArrangement = Arrangement.spacedBy(7.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Box(Modifier.size(6.dp).background(if (active) AuroraCyan else AuroraBlue, CircleShape))
        Text(label.uppercase(), color = AuroraTextSecondary, fontSize = 9.sp,
            fontWeight = FontWeight.SemiBold, letterSpacing = 0.8.sp)
    }
}

@Composable
fun AuroraActionChip(
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    selected: Boolean = false,
    enabled: Boolean = true
) {
    Surface(
        modifier = modifier,
        onClick = onClick,
        enabled = enabled,
        shape = CircleShape,
        color = if (selected) AuroraSurfaceRaised else AuroraSurface,
        border = BorderStroke(1.dp, if (selected) AuroraCyan.copy(alpha = 0.55f) else AuroraOutline)
    ) {
        Text(label, Modifier.padding(horizontal = 13.dp, vertical = 9.dp),
            color = if (selected) AuroraCyan else AuroraTextSecondary.copy(alpha = if (enabled) 1f else 0.45f),
            fontSize = 12.sp, fontWeight = FontWeight.Medium)
    }
}

@Composable
fun AuroraRoundAction(
    symbol: String,
    description: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true
) {
    Box(
        modifier = modifier.size(42.dp).clip(CircleShape).background(AuroraSurfaceRaised)
            .border(1.dp, AuroraOutline, CircleShape)
            .clickable(enabled = enabled, onClick = onClick)
            .semantics { contentDescription = description },
        contentAlignment = Alignment.Center
    ) {
        Text(symbol, color = if (enabled) AuroraCyan else AuroraTextSecondary,
            fontSize = 17.sp, fontWeight = FontWeight.SemiBold)
    }
}

@Composable
fun AuroraCoreOrb(modifier: Modifier = Modifier, size: Dp = 104.dp, active: Boolean = false) {
    val transition = rememberInfiniteTransition(label = "aurora-core")
    val pulse by transition.animateFloat(
        initialValue = 0.96f,
        targetValue = if (active) 1.10f else 1.035f,
        animationSpec = infiniteRepeatable(
            animation = tween(if (active) 850 else 1900, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse
        ), label = "aurora-core-pulse"
    )
    val glowAlpha by transition.animateFloat(
        initialValue = 0.18f,
        targetValue = if (active) 0.42f else 0.27f,
        animationSpec = infiniteRepeatable(
            animation = tween(if (active) 900 else 2100, easing = FastOutSlowInEasing),
            repeatMode = RepeatMode.Reverse
        ), label = "aurora-core-glow"
    )
    Box(
        modifier = modifier.size(size).scale(pulse).clip(CircleShape)
            .background(Brush.radialGradient(listOf(
                AuroraCyan.copy(alpha = glowAlpha),
                AuroraBlue.copy(alpha = glowAlpha * 0.55f), Color.Transparent
            )))
            .semantics { contentDescription = "JARVIS animated intelligence core" },
        contentAlignment = Alignment.Center
    ) {
        Canvas(Modifier.size(size * 0.79f)) {
            val radius = this.size.minDimension * 0.46f
            drawCircle(
                brush = Brush.sweepGradient(listOf(AuroraCyan, AuroraBlue,
                    AuroraCyan.copy(alpha = 0.30f), AuroraCyan)),
                radius = radius, style = Stroke(width = 1.6.dp.toPx())
            )
            drawCircle(color = AuroraCyan.copy(alpha = 0.24f), radius = radius * 0.72f,
                style = Stroke(width = 1.dp.toPx()))
            drawCircle(brush = Brush.radialGradient(listOf(AuroraCyan, AuroraBlue)),
                radius = radius * 0.40f)
        }
        Text("J", color = AuroraTextPrimary, fontSize = (size.value * 0.22f).sp,
            fontWeight = FontWeight.Bold)
    }
}
