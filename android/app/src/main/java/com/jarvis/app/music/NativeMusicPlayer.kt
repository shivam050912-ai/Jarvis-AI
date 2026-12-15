package com.jarvis.app.music

import android.app.DownloadManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Build
import android.os.Environment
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
    const val EXTRA_QUEUE_JSON = "queue_json"
    const val EXTRA_START_INDEX = "start_index"
    const val EXTRA_URL = "stream_url"
    const val EXTRA_TITLE = "track_title"
    const val EXTRA_ARTIST = "track_artist"
    const val EXTRA_ENABLED = "loop_enabled"

    @JvmStatic
    fun initialize(context: Context) {
        appContext = context.applicationContext
    }

    @JvmStatic
    fun play(url: String, title: String, artist: String) {
        val context = requireContext()
        val intent = Intent(context, JarvisPlaybackService::class.java)
            .setAction(ACTION_PLAY)
            .putExtra(EXTRA_URL, url)
            .putExtra(EXTRA_TITLE, title)
            .putExtra(EXTRA_ARTIST, artist)
        ContextCompat.startForegroundService(context, intent)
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
    @JvmStatic fun currentIndex(): Int = JarvisPlaybackService.currentIndex

    @JvmStatic
    fun toggleLoop(): Boolean {
        val enabled = !JarvisPlaybackService.loopEnabled
        val context = requireContext()
        context.startService(
            Intent(context, JarvisPlaybackService::class.java)
                .setAction(ACTION_SET_LOOP)
                .putExtra(EXTRA_ENABLED, enabled)
        )
        return enabled
    }

    /** Queue an authorized provider download through Android's managed downloader. */
    @JvmStatic
    fun download(url: String, title: String, artist: String): Long {
        val parsed = java.net.URI(url)
        val host = parsed.host?.lowercase().orEmpty()
        require(parsed.scheme.equals("https", true) &&
            (host == "jamendo.com" || host.endsWith(".jamendo.com")) &&
            parsed.rawUserInfo == null && (parsed.port == -1 || parsed.port == 443)) {
            "Only provider-authorized Jamendo HTTPS download URLs are accepted."
        }
        val uri = Uri.parse(parsed.toString())
        val safeBase = "$title - $artist"
            .replace(Regex("[^A-Za-z0-9._ -]+"), "")
            .trim(' ', '.', '-')
            .take(100)
            .ifBlank { "JARVIS track" }
        val filename = if (safeBase.substringAfterLast('.', "").equals("mp3", true)) {
            safeBase
        } else {
            "$safeBase.mp3"
        }
        val context = requireContext()
        val request = DownloadManager.Request(uri)
            .setTitle(filename)
            .setDescription("JARVIS authorized music download")
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setAllowedOverMetered(true)
            .setAllowedOverRoaming(false)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            // Scoped storage lets DownloadManager save to the shared Music folder without
            // asking for broad external-storage permission.
            request.setDestinationInExternalPublicDir(
                Environment.DIRECTORY_MUSIC,
                "JARVIS Downloads/$filename"
            )
        } else {
            // Older Android versions use app-specific external storage so no legacy
            // WRITE_EXTERNAL_STORAGE prompt is needed.
            request.setDestinationInExternalFilesDir(
                context,
                Environment.DIRECTORY_MUSIC,
                "JARVIS Downloads/$filename"
            )
        }
        val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        return manager.enqueue(request)
    }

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
