package org.votustel.companion.ui

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

val NavyDeep = Color(0xFF040C19)
val Navy = Color(0xFF0B1F38)
val NavyMid = Color(0xFF143A61)
val VotustelGreen = Color(0xFF2EB872)
val VotustelGreenSoft = Color(0xFF8FE2B8)
val InkLight = Color(0xFFF2F6FB)
val InkMuted = Color(0xFFA9BDD3)
val VotustelWarn = Color(0xFFFFB454)
val VotustelError = Color(0xFFFF6B6B)

private val Scheme = darkColorScheme(
    primary = VotustelGreen,
    onPrimary = NavyDeep,
    primaryContainer = Color(0xFF124A34),
    onPrimaryContainer = Color(0xFFB9F4D4),
    secondary = Color(0xFF7FD6FF),
    onSecondary = NavyDeep,
    secondaryContainer = NavyMid,
    onSecondaryContainer = InkLight,
    background = NavyDeep,
    onBackground = InkLight,
    surface = Navy,
    onSurface = InkLight,
    surfaceVariant = NavyMid,
    onSurfaceVariant = InkMuted,
    outline = Color(0xFF3C5D7E),
    error = VotustelError,
    onError = NavyDeep,
    surfaceContainer = Color(0xFF0E2642),
    surfaceContainerHigh = Color(0xFF143A61)
)

@Composable
fun VotustelTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = Scheme, content = content)
}
