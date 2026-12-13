package com.shivam.jarvis;

import android.content.Context;
import android.util.Log;
import androidx.test.core.app.ActivityScenario;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import com.chaquo.python.*;
import com.chaquo.python.android.AndroidPlatform;
import org.junit.Test;
import org.junit.runner.RunWith;
import java.io.File;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class BrainTest {
    @Test public void brainOnAndroid() throws Exception {
        Context c = InstrumentationRegistry.getInstrumentation().getTargetContext();
        if (!Python.isStarted()) Python.start(new AndroidPlatform(c));
        PyObject py = Python.getInstance().getModule("bridge");
        try (ActivityScenario<MainActivity> s = ActivityScenario.launch(MainActivity.class)) {
            s.recreate();
        }
        py.callAttr("init", c.getFilesDir().getPath(), "test");
        say(py, "teach sky = blue");
        assertTrue(say(py, "what is sky").contains("blue"));
        say(py, "learn gravity");
        say(py, "a force between masses");
        assertTrue(say(py, "help").contains("paused"));
        File copy = new File(c.getCacheDir(), "t.db");
        py.callAttr("export_db", copy.getPath());
        py.callAttr("import_db", copy.getPath());   // reloads the Brain
        assertTrue(say(py, "back").contains("Returning"));
        say(py, "cancel");
        Log.i("JARVIS_TEST", "online=" + py.callAttr("online"));
        Log.i("JARVIS_TEST", say(py, "research python programming language"));
    }

    private String say(PyObject py, String text) {
        String answer = py.callAttr("send", text).toString();
        assertFalse(answer, answer.startsWith("Sorry, that failed"));
        return answer;
    }
}
