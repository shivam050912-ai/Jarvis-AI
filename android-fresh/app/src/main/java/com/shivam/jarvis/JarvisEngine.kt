package com.shivam.jarvis

import android.content.Context
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform

class JarvisEngine(context: Context) {
    private val appContext = context.applicationContext
    @Volatile private var initialized = false
    private lateinit var bridge: PyObject

    @Synchronized
    fun initialize(): String {
        if (!Python.isStarted()) Python.start(AndroidPlatform(appContext))
        bridge = Python.getInstance().getModule("mobile_bridge")
        val result = bridge.callAttr("initialize", appContext.filesDir.absolutePath).toString()
        initialized = true
        return result
    }

    @Synchronized
    fun ask(question: String): String {
        check(initialized) { "JARVIS core is still starting" }
        return bridge.callAttr("process", question).toString()
    }
}
