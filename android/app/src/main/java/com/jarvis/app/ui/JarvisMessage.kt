package com.jarvis.app.ui

data class JarvisMessage(
    val speaker: String,
    val content: String,
    val timestamp: Long = System.currentTimeMillis()
) {
    val isUser: Boolean get() = speaker.equals("You", ignoreCase = true)
}

data class LibraryItem(
    val title: String,
    val detail: String,
    val category: String,
    val source: String = ""
)

