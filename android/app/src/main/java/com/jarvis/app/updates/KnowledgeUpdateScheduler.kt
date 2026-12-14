package com.jarvis.app.updates

import android.app.job.JobInfo
import android.app.job.JobScheduler
import android.content.ComponentName
import android.content.Context

object KnowledgeUpdateScheduler {
    const val PERIODIC_JOB_ID = 70514
    const val INITIAL_JOB_ID = 70515
    const val PERIOD_MILLIS = 5L * 24L * 60L * 60L * 1000L

    fun schedule(context: Context): Boolean {
        val component = ComponentName(context, KnowledgeUpdateJobService::class.java)
        val scheduler = context.getSystemService(Context.JOB_SCHEDULER_SERVICE) as JobScheduler
        val periodic = JobInfo.Builder(PERIODIC_JOB_ID, component)
            .setPersisted(true)
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
            .setRequiresBatteryNotLow(true)
            .setPeriodic(PERIOD_MILLIS)
            .build()
        // Do not replace an existing periodic job on every app launch: doing so
        // would continually reset its five-day scheduling window.
        val periodicResult = if (scheduler.getPendingJob(PERIODIC_JOB_ID) != null) {
            true
        } else {
            scheduler.schedule(periodic) == JobScheduler.RESULT_SUCCESS
        }

        val preferences = context.getSharedPreferences("jarvis_updates", Context.MODE_PRIVATE)
        if (!preferences.getBoolean("initial_refresh_complete", false) &&
            scheduler.getPendingJob(INITIAL_JOB_ID) == null) {
            val initial = JobInfo.Builder(INITIAL_JOB_ID, component)
                .setPersisted(true)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setRequiresBatteryNotLow(true)
                .setMinimumLatency(30_000L)
                .setOverrideDeadline(6L * 60L * 60L * 1000L)
                .build()
            scheduler.schedule(initial)
        }
        return periodicResult
    }
}
