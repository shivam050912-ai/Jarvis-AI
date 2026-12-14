package com.jarvis.app.music

import android.content.Context
import android.content.Intent
import androidx.core.content.ContextCompat

/** App-internal bridge used by the Python music controller through Chaquopy. */
object NativeMusicPlayer {
    @Volatile private var appContext: Context? = null

    const val ACTION_PLAY = "com.jarvis.app.music.PLAY_QUEUE"
    const val ACTION_PAUSE = "com.jarvis.app.music.PAUSE"
    const val ACTION_RESUME = "com.jarvis.app.music.RESUME"
    const val ACTION_STOP = "com.jarvis.app.music.STOP"
    const val ACTION_NEXT = "com.jarvis.app.music.NEXT"
    const val ACTION_PREVIOUS = "com.jarvis.app.music.PREVIOUS"
    const val ACTION_SET_LOOP = "com.jarvis.app.music.SET_LOOP"
    const val EXTRA_LOOP_ENABLED = "loop_enabled"
    const val EXTRA_QUEUE_JSON = "queue_json"
    const val EXTRA_START_INDEX = "start_index"
    const val EXTRA_URL = "stream_url"
    const val EXTRA_TITLE = "track_title"
    const val EXTRA_ARTIST = "track_artist"

    @JvmStatic
    fun initialize(context: Context) {
        appContext = context.applicationContext
    }

    @JvmStatic
    fun play(url: String, title: String, artist: String) {
        val intent = Intent(requireContext(), JarvisPlaybackService::class.java)
            .setAction(ACTION_PLAY)
            .putExtra(EXTRA_URL, url)
            .putExtra(EXTRA_TITLE, title)
            .putExtra(EXTRA_ARTIST, artist)
        ContextCompat.startForegroundService(requireContext(), intent)
    }

    @JvmStatic
    fun playQueue(queueJson: String, startIndex: Int) {
        val context = requireContext()
        val intent = Intent(context, JarvisPlaybackService::class.java)
            .setAction(ACTION_PLAY)
            .putExtra(EXTRA_QUEUE_JSON, queueJson)
            .putExtra(EXTRA_START_INDEX, startIndex)
        ContextCompat.startForegroundService(context, intent)
    }

    @JvmStatic fun pause() = send(ACTION_PAUSE)
    @JvmStatic fun resume() = send(ACTION_RESUME)
    @JvmStatic fun next() = send(ACTION_NEXT)
    @JvmStatic fun previous() = send(ACTION_PREVIOUS)
    @JvmStatic fun stop() = send(ACTION_STOP)
    @JvmStatic fun setLoopEnabled(enabled: Boolean) {
        val context = requireContext()
        val intent = Intent(context, JarvisPlaybackService::class.java)
            .setAction(ACTION_SET_LOOP)
            .putExtra(EXTRA_LOOP_ENABLED, enabled)
        context.startService(intent)
    }
    @JvmStatic fun currentIndex(): Int = JarvisPlaybackService.currentIndex

    private fun send(action: String) {
        val context = requireContext()
        val intent = Intent(context, JarvisPlaybackService::class.java).setAction(action)
        // Control actions originate from the foreground JARVIS UI; a regular service
        // start avoids starting a foreground media service when no track is active.
        context.startService(intent)
    }

    private fun requireContext(): Context = appContext
        ?: throw IllegalStateException("NativeMusicPlayer is not initialized")
}
