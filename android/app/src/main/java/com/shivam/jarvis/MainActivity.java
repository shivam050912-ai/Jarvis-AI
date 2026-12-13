package com.shivam.jarvis;

import android.app.*;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.*;
import android.view.*;
import android.widget.*;
import com.chaquo.python.*;
import com.chaquo.python.android.AndroidPlatform;
import org.json.JSONArray;
import java.io.*;
import java.util.concurrent.*;

public class MainActivity extends Activity {
    private static final ExecutorService WORK = Executors.newSingleThreadExecutor();
    private String VERSION = "?";
    private LinearLayout root;
    private boolean inSettings;
    private int pending;
    private LinearLayout chat;
    private ScrollView scroll;
    private ProgressBar busy;
    private Button send;
    private PyObject py;

    interface Job { String run() throws Exception; }
    interface Done { void ok(String result) throws Exception; }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        try { VERSION = getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (Exception e) {}
        root = column();
        LinearLayout top = new LinearLayout(this);
        TextView title = new TextView(this);
        title.setText("JARVIS " + VERSION);
        title.setTextSize(22);
        title.setPadding(24, 24, 24, 24);
        top.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        Button menu = button("Settings", v -> settings());
        top.addView(menu);
        root.addView(top);
        scroll = new ScrollView(this);
        chat = column();
        scroll.addView(chat);
        root.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        busy = new ProgressBar(this);
        root.addView(busy);
        LinearLayout bottom = new LinearLayout(this);
        EditText input = new EditText(this);
        input.setHint("Message JARVIS (try: help)");
        input.setMaxLines(4);
        input.setId(1);
        input.setInputType(android.text.InputType.TYPE_CLASS_TEXT | android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE | android.text.InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        bottom.addView(input, new LinearLayout.LayoutParams(0, -2, 1));
        send = button("Send", v -> {
            String text = input.getText().toString().trim();
            if (text.isEmpty()) return;
            input.setText("");
            bubble("You", text, System.currentTimeMillis());
            bubble("JARVIS", text.toLowerCase().startsWith("research ") ? "Researching, this can take a few minutes…" : "Thinking…", 0);
            run(() -> py.callAttr("send", text).toString(), a -> reload());
        });
        bottom.addView(send);
        root.addView(bottom);
        setContentView(root);
        if (!Python.isStarted()) Python.start(new AndroidPlatform(getApplicationContext()));
        py = Python.getInstance().getModule("bridge");
        String folder = getFilesDir().getAbsolutePath();
        run(() -> { py.callAttr("init", folder, VERSION); return ""; }, a -> reload());
    }

    private LinearLayout column() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        return l;
    }

    private Button button(String label, View.OnClickListener click) {
        Button b = new Button(this);
        b.setText(label);
        b.setOnClickListener(click);
        return b;
    }

    private void run(Job job, Done done) {
        pending++;
        busy.setVisibility(View.VISIBLE);
        send.setEnabled(false);
        WORK.execute(() -> {
            String result = null, error = null;
            try { result = job.run(); } catch (Exception e) { error = e.getMessage() != null ? e.getMessage() : e.toString(); }
            String r = result, err = error;
            runOnUiThread(() -> {
                if (--pending == 0) {
                    busy.setVisibility(View.GONE);
                    send.setEnabled(true);
                }
                try {
                    if (err == null) done.ok(r);
                    else {
                        if (inSettings) back();
                        Toast.makeText(this, "Operation failed", Toast.LENGTH_LONG).show();
                        bubble("JARVIS", "Error: " + err, 0);
                    }
                } catch (Exception e) { bubble("JARVIS", "Error: " + e.getMessage(), 0); }
            });
        });
    }

    private void bubble(String who, String text, long at) {
        boolean me = who.equals("You");
        TextView t = new TextView(this);
        String time = at > 0 ? "  " + android.text.format.DateUtils.formatDateTime(this, at, android.text.format.DateUtils.FORMAT_SHOW_TIME | android.text.format.DateUtils.FORMAT_SHOW_DATE) : "";
        t.setText(who + time + "\n" + text);
        t.setTextSize(16);
        t.setTextIsSelectable(true);
        t.setTextColor(Color.BLACK);
        android.graphics.drawable.GradientDrawable shape = new android.graphics.drawable.GradientDrawable();
        shape.setColor(Color.parseColor(me ? "#D0E8FF" : "#EEEEEE"));
        shape.setCornerRadius(32);
        t.setBackground(shape);
        t.setPadding(32, 20, 32, 20);
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-2, -2);
        p.gravity = me ? Gravity.END : Gravity.START;
        p.setMargins(me ? 96 : 16, 8, me ? 16 : 64, 8);
        chat.addView(t, p);
        scroll.post(() -> scroll.fullScroll(View.FOCUS_DOWN));
    }

    private void reload() {
        run(() -> py.callAttr("history").toString(), json -> {
            chat.removeAllViews();
            JSONArray rows = new JSONArray(json);
            for (int i = 0; i < rows.length(); i++) {
                JSONArray row = rows.getJSONArray(i);
                bubble(row.getString(0), row.getString(1), row.optLong(2));
            }
        });
    }

    private void settings() {
        if (!send.isEnabled()) return;
        inSettings = true;
        LinearLayout page = column();
        page.setPadding(32, 32, 32, 32);
        TextView about = new TextView(this);
        about.setTextSize(17);
        about.setText("JARVIS " + VERSION + "\nBy Shivam Kumar\n\nMemory is stored on this phone. Internet is used for research. Export files are not encrypted.\n");
        page.addView(about);
        page.addView(button("Export database (backup)", v -> pick(Intent.ACTION_CREATE_DOCUMENT, 1)));
        page.addView(button("Import database (restore)", v -> new AlertDialog.Builder(this)
            .setMessage("Replace this phone's data with a backup? A safety copy is made first.")
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Choose file", (d, w) -> pick(Intent.ACTION_OPEN_DOCUMENT, 2)).show()));
        page.addView(button("Clear conversation", v -> new AlertDialog.Builder(this)
            .setMessage("Clear the conversation? Memory is kept.")
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Clear", (d, w) -> { back(); run(() -> { py.callAttr("clear"); return ""; }, a -> reload()); })
            .show()));
        page.addView(button("Back to chat", v -> back()));
        ScrollView holder = new ScrollView(this);
        holder.addView(page);
        setContentView(holder);
    }

    private void back() {
        inSettings = false;
        setContentView(root);
    }

    @Override public void onBackPressed() {
        if (inSettings) back(); else super.onBackPressed();
    }

    private void pick(String action, int code) {
        Intent intent = new Intent(action).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
        intent.putExtra(Intent.EXTRA_TITLE, "jarvis-backup.db");
        startActivityForResult(intent, code);
    }

    @Override protected void onActivityResult(int code, int result, Intent data) {
        if (result != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        File temp = new File(getCacheDir(), "transfer.db");
        run(() -> {
            if (code == 1) {
                py.callAttr("export_db", temp.getPath());
                try (InputStream in = new FileInputStream(temp);
                     OutputStream out = getContentResolver().openOutputStream(uri, "wt")) { copy(in, out); }
                finally { temp.delete(); }
            } else {
                try (InputStream in = getContentResolver().openInputStream(uri);
                     OutputStream out = new FileOutputStream(temp)) { copy(in, out); }
                try { py.callAttr("import_db", temp.getPath()); }
                finally { temp.delete(); }
            }
            return code == 1 ? "Database exported." : "Database imported.";
        }, message -> {
            Toast.makeText(this, message, Toast.LENGTH_LONG).show();
            back();
            reload();
        });
    }

    private static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] buffer = new byte[8192];
        for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
    }
}
