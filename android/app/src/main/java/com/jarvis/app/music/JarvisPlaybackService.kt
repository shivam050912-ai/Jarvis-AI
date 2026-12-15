package com.jarvis.app.music

import android.content.Intent
import android.net.Uri
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService
import org.json.JSONArray

/** Embedded streaming engine. No external music player app is required. */
@UnstableApi
class JarvisPlaybackService : MediaSessionService() {
    private lateinit var player: ExoPlayer
    private var mediaSession: MediaSession? = null

    override fun onCreate() {
        super.onCreate()
        player = ExoPlayer.Builder(this).build()
        player.repeatMode = if (loopEnabled) Player.REPEAT_MODE_ONE else Player.REPEAT_MODE_OFF
        player.addListener(object : Player.Listener {
            override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
                currentIndex = player.currentMediaItemIndex
            }
        })
        mediaSession = MediaSession.Builder(this, player).build()
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaSession? = mediaSession

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            NativeMusicPlayer.ACTION_PLAY -> {
                val queueJson = intent.getStringExtra(NativeMusicPlayer.EXTRA_QUEUE_JSON)
                if (!queueJson.isNullOrBlank()) {
                    playQueue(queueJson, intent.getIntExtra(NativeMusicPlayer.EXTRA_START_INDEX, 0))
                } else {
                    val url = intent.getStringExtra(NativeMusicPlayer.EXTRA_URL)
                    if (!url.isNullOrBlank()) {
                        val item = buildMediaItem(
                            url,
                            intent.getStringExtra(NativeMusicPlayer.EXTRA_TITLE).orEmpty(),
                            intent.getStringExtra(NativeMusicPlayer.EXTRA_ARTIST).orEmpty(),
                            "single"
                        )
                        player.setMediaItem(item)
                        currentIndex = 0
                        player.prepare()
                        player.play()
                    }
                }
            }
            NativeMusicPlayer.ACTION_PAUSE -> player.pause()
            NativeMusicPlayer.ACTION_RESUME -> player.play()
            NativeMusicPlayer.ACTION_NEXT -> player.seekToNextMediaItem()
            NativeMusicPlayer.ACTION_PREVIOUS -> player.seekToPreviousMediaItem()
            NativeMusicPlayer.ACTION_STOP -> {
                player.stop()
                player.clearMediaItems()
                currentIndex = -1
                stopSelf()
            }
            NativeMusicPlayer.ACTION_SET_LOOP -> {
                loopEnabled = intent.getBooleanExtra(NativeMusicPlayer.EXTRA_ENABLED, false)
                player.repeatMode = if (loopEnabled) Player.REPEAT_MODE_ONE else Player.REPEAT_MODE_OFF
            }
        }
        return super.onStartCommand(intent, flags, startId)
    }

    private fun playQueue(json: String, requestedIndex: Int) {
        val array = JSONArray(json)
        if (array.length() == 0) return
        val items = ArrayList<MediaItem>(array.length())
        for (index in 0 until array.length()) {
            val item = array.getJSONObject(index)
            val url = item.optString("url")
            if (!url.startsWith("https://")) continue
            items += buildMediaItem(
                url,
                item.optString("title", "JARVIS track"),
                item.optString("artist", ""),
                item.optString("id", index.toString())
            )
        }
        if (items.isEmpty()) return
        val safeIndex = requestedIndex.coerceIn(0, items.lastIndex)
        player.setMediaItems(items, safeIndex, 0L)
        currentIndex = safeIndex
        player.prepare()
        player.play()
    }

    private fun buildMediaItem(url: String, title: String, artist: String, mediaId: String): MediaItem {
        val metadata = MediaMetadata.Builder()
            .setTitle(title)
            .setArtist(artist)
            .build()
        return MediaItem.Builder()
            .setMediaId(mediaId)
            .setUri(Uri.parse(url))
            .setMediaMetadata(metadata)
            .build()
    }

    override fun onDestroy() {
        mediaSession?.release()
        mediaSession = null
        player.release()
        currentIndex = -1
        super.onDestroy()
    }

    companion object {
        @Volatile var currentIndex: Int = -1
            private set

        @Volatile var loopEnabled: Boolean = false
    }
}
