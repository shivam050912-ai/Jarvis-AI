package com.jarvis.app.updates

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.job.JobParameters
import android.app.job.JobService
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import androidx.core.app.NotificationCompat
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import java.util.concurrent.ConcurrentHashMap
import java.util.concurrent.Future
import java.util.concurrent.Executors

/** Five-day, network-constrained Android refresh for JARVIS' private knowledge DB. */
class KnowledgeUpdateJobService : JobService() {
    private val executor = Executors.newSingleThreadExecutor()
    private val jobs = ConcurrentHashMap<Int, Future<*>>()
    private val mainHandler = Handler(Looper.getMainLooper())

    override fun onStartJob(params: JobParameters): Boolean {
        val task = executor.submit {
            var succeeded = false
            try {
                if (!Python.isStarted()) Python.start(AndroidPlatform(applicationContext))
                val module = Python.getInstance().getModule("android_bridge")
                module.callAttr("initialize", filesDir.absolutePath, com.jarvis.app.BuildConfig.JARVIS_JAMENDO_CLIENT_ID)
                val result = module.callAttr("refresh_knowledge").toString()
                succeeded = result == "DB updated"
                if (succeeded) {
                    getSharedPreferences("jarvis_updates", Context.MODE_PRIVATE)
                        .edit().putBoolean("initial_refresh_complete", true).apply()
                    try {
                        showUpdatedNotification()
                    } catch (_: SecurityException) {
                        // A denied notification permission must not roll back a successful database update.
                    }
                }
            } catch (_: Exception) {
                // A failed update does not display a success notification.
            } finally {
                jobs.remove(params.jobId)
                val shouldReschedule = !succeeded
                mainHandler.post { jobFinished(params, shouldReschedule) }
            }
        }
        jobs[params.jobId] = task
        return true
    }

    override fun onStopJob(params: JobParameters): Boolean {
        jobs.remove(params.jobId)?.cancel(true)
        return true
    }

    private fun showUpdatedNotification() {
        val manager = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        val channelId = "jarvis_knowledge_updates"
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            manager.createNotificationChannel(
                NotificationChannel(channelId, "JARVIS database updates", NotificationManager.IMPORTANCE_LOW)
            )
        }
        val notification = NotificationCompat.Builder(this, channelId)
            .setSmallIcon(android.R.drawable.stat_notify_sync_noanim)
            .setContentTitle("JARVIS")
            .setContentText("DB updated")
            .setAutoCancel(true)
            .build()
        manager.notify(703, notification)
    }

    override fun onDestroy() {
        executor.shutdownNow()
        super.onDestroy()
    }
}
