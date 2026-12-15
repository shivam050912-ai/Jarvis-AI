from pathlib import Path
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
ANDROID_PY = ROOT / "android" / "app" / "src" / "main" / "python"
ANDROID_NS = "{http://schemas.android.com/apk/res/android}"


class AndroidReleaseContractTests(unittest.TestCase):
    def test_embedded_python_core_matches_termux_core(self):
        mirrored = ["config", "core", "database", "intelligence", "memory", "music", "remote", "tools", "voice"]
        for module in mirrored:
            source_root = ROOT / module
            embedded_root = ANDROID_PY / module
            source_files = {path.relative_to(source_root) for path in source_root.rglob("*")
                            if path.is_file() and "__pycache__" not in path.parts and path.suffix in {".py", ".txt"}
                            and not (module == "music" and path.name == "android_backend.py")}
            embedded_files = {path.relative_to(embedded_root) for path in embedded_root.rglob("*")
                              if path.is_file() and "__pycache__" not in path.parts and path.suffix in {".py", ".txt"}
                              and not (module == "music" and path.name == "android_backend.py")}
            self.assertEqual(source_files, embedded_files, f"Embedded file set differs for {module}")
            for relative in source_files:
                self.assertEqual((source_root / relative).read_bytes(), (embedded_root / relative).read_bytes(),
                                 f"Embedded copy differs: {module}/{relative}")
        self.assertEqual((ROOT / "android_bridge.py").read_bytes(), (ANDROID_PY / "android_bridge.py").read_bytes())
        self.assertTrue((ANDROID_PY / "music/android_backend.py").is_file())
        android_backend = (ANDROID_PY / "music/android_backend.py").read_text()
        self.assertIn("def toggle_loop(self)", android_backend)
        self.assertIn("def download(self, track)", android_backend)
        self.assertIn("download_allowed", android_backend)

    def test_manifest_has_required_network_voice_media_and_privacy_settings(self):
        manifest = ET.parse(ROOT / "android/app/src/main/AndroidManifest.xml").getroot()
        permissions = {item.attrib.get(ANDROID_NS + "name") for item in manifest.findall("uses-permission")}
        for permission in (
            "android.permission.INTERNET",
            "android.permission.RECORD_AUDIO",
            "android.permission.FOREGROUND_SERVICE",
            "android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK",
            "android.permission.POST_NOTIFICATIONS",
        ):
            self.assertIn(permission, permissions)
        app = manifest.find("application")
        self.assertEqual(app.attrib.get(ANDROID_NS + "allowBackup"), "false")
        self.assertEqual(app.attrib.get(ANDROID_NS + "icon"), "@drawable/ic_jarvis")
        activity = app.find("activity")
        self.assertEqual(activity.attrib.get(ANDROID_NS + "windowSoftInputMode"), "adjustResize")

    def test_media_ui_and_native_service_expose_loop_and_download(self):
        screen = (ROOT / "android/app/src/main/java/com/jarvis/app/ui/JarvisHomeScreen.kt").read_text()
        native = (ROOT / "android/app/src/main/java/com/jarvis/app/music/NativeMusicPlayer.kt").read_text()
        service = (ROOT / "android/app/src/main/java/com/jarvis/app/music/JarvisPlaybackService.kt").read_text()
        self.assertIn('"Loop" to ":loop"', screen)
        self.assertIn('"Download" to ":download"', screen)
        self.assertIn("fun toggleLoop()", native)
        self.assertIn("fun download(", native)
        self.assertIn("Player.REPEAT_MODE_ONE", service)

    def test_compose_home_screen_preserves_chat_voice_music_and_report_actions(self):
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        screen = (ROOT / "android/app/src/main/java/com/jarvis/app/ui/JarvisHomeScreen.kt").read_text()
        for required in (
            "onSend = { submitCommand(composerText) }",
            "onVoice = { startVoiceInput() }",
            "onMusicAction = { command -> submitCommand(command, speak = false) }",
            "onExportReport = { exportLastReport() }",
            "SpeechRecognizer.createSpeechRecognizer",
            "TextToSpeech(this, this)",
            'getModule("android_bridge")',
            'callAttr("process", cleaned)',
            'callAttr("get_last_report_text")',
        ):
            self.assertIn(required, activity)
        for required in (
            '"Previous" to "previous song"',
            '"Next" to "next song"',
            '"Loop" to ":loop"',
            '"Download" to ":download"',
            'text = "EXPORT LAST REPORT"',
            'symbol = "↑"',
            'symbol = if (voiceActive) "×" else "◉"',
            'description = "Send message"',
            'description = if (voiceActive) "Stop voice input" else "Start voice input"',
        ):
            self.assertIn(required, screen)

    def test_step_02_aurora_design_system_is_reusable_and_animated(self):
        root = ROOT / "android/app/src/main/java/com/jarvis/app/ui"
        components = (root / "components/AuroraComponents.kt").read_text()
        home = (root / "JarvisHomeScreen.kt").read_text()
        theme = (root / "theme/Theme.kt").read_text()
        for required in (
            "fun AuroraPanel(",
            "fun AuroraStatusPill(",
            "fun AuroraActionChip(",
            "fun AuroraRoundAction(",
            "fun AuroraCoreOrb(",
            "rememberInfiniteTransition",
            "contentDescription = \"JARVIS animated intelligence core\"",
        ):
            self.assertIn(required, components)
        for required in (
            "AnimatedVisibility(",
            "AuroraPanel(",
            "AuroraRoundAction(",
            "AuroraActionChip(",
        ):
            self.assertIn(required, home)
        self.assertIn("shapes = Shapes(", theme)

    def test_dark_aurora_compose_foundation_is_configured(self):
        root_build = (ROOT / "android/build.gradle.kts").read_text()
        app_build = (ROOT / "android/app/build.gradle.kts").read_text()
        colors = (ROOT / "android/app/src/main/java/com/jarvis/app/ui/theme/Color.kt").read_text()
        theme = (ROOT / "android/app/src/main/java/com/jarvis/app/ui/theme/Theme.kt").read_text()
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        for required in (
            'id("org.jetbrains.kotlin.plugin.compose") version "2.3.10" apply false',
        ):
            self.assertIn(required, root_build)
        for required in (
            'id("org.jetbrains.kotlin.plugin.compose")',
            'compose = true',
            'androidx.compose:compose-bom:2026.12.00',
            'androidx.activity:activity-compose:1.13.0',
        ):
            self.assertIn(required, app_build)
        for color in ("0xFF0B1020", "0xFF151D30", "0xFF20D9E8", "0xFF5685FF", "0xFFEAF1FF", "0xFF8492A8"):
            self.assertIn(color, colors)
        self.assertIn("fun JarvisTheme", theme)
        self.assertIn("JarvisHomeScreen(", activity)

    def test_step_03_navigation_connects_history_library_research_and_settings(self):
        ui_root = ROOT / "android/app/src/main/java/com/jarvis/app/ui"
        shell = (ui_root / "JarvisAppShell.kt").read_text()
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        bridge = (ROOT / "android_bridge.py").read_text()
        embedded_bridge = (ROOT / "android/app/src/main/python/android_bridge.py").read_text()
        for destination in ("CHAT", "HISTORY", "LIBRARY", "RESEARCH", "SETTINGS"):
            self.assertIn(f'{destination}("', shell)
        for feature in (
            "HistoryScreen(", "LibraryScreen(", "ResearchScreen(", "SettingsScreen(",
            "Automatic voice replies", "Automatic online research", "USE IN CHAT",
        ):
            self.assertIn(feature, shell)
        for feature in (
            "restoreMessages()", "persistMessages()", "conversation_history",
            'callAttr("get_library_items")', 'callAttr("set_auto_research", enabled)',
            'callAttr("process", cleaned)', 'research = true',
        ):
            self.assertIn(feature, activity)
        self.assertIn("def get_library_items()", bridge)
        self.assertIn("def set_auto_research(enabled", bridge)
        self.assertEqual(bridge, embedded_bridge)

    def test_step_04_interaction_state_and_voice_lifecycle_are_connected(self):
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        home = (ROOT / "android/app/src/main/java/com/jarvis/app/ui/JarvisHomeScreen.kt").read_text()
        shell = (ROOT / "android/app/src/main/java/com/jarvis/app/ui/JarvisAppShell.kt").read_text()
        components = (ROOT / "android/app/src/main/java/com/jarvis/app/ui/components/AuroraComponents.kt").read_text()

        for feature in (
            "private var isProcessing by mutableStateOf(false)",
            "private var isListening by mutableStateOf(false)",
            "if (cleaned.isEmpty() || isProcessing) return",
            "isProcessing = true",
            "isProcessing = false",
            "if (isProcessing) return",
            "recognizer.cancel()",
            "releaseSpeechRecognizer(it, cancel = true)",
            "ERROR_INSUFFICIENT_PERMISSIONS",
            "ERROR_RECOGNIZER_BUSY",
            "textToSpeech?.shutdown()",
            "executor.shutdownNow()",
        ):
            self.assertIn(feature, activity)

        for feature in (
            "isProcessing: Boolean",
            "isListening: Boolean",
            "ThinkingIndicator()",
            'contentDescription = "JARVIS is thinking"',
            'description = if (voiceActive) "Stop voice input" else "Start voice input"',
            "enabled = enabled && value.isNotBlank()",
            "enabled = !isProcessing",
        ):
            self.assertIn(feature, home)
        self.assertIn("isProcessing: Boolean", shell)
        self.assertIn("enabled: Boolean = true", components)
        self.assertIn("enabled = enabled", components)

    def test_step_05_history_and_library_are_searchable_and_history_clear_is_scoped(self):
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        shell = (ROOT / "android/app/src/main/java/com/jarvis/app/ui/JarvisAppShell.kt").read_text()

        for feature in (
            "private fun clearConversationHistory()",
            '.edit().remove("conversation_history").apply()',
            "onClearHistory = { clearConversationHistory() }",
        ):
            self.assertIn(feature, activity)
        for feature in (
            "var searchQuery by rememberSaveable",
            "entry.prompt.contains(searchQuery, ignoreCase = true)",
            "entry.reply.contains(searchQuery, ignoreCase = true)",
            "showClearConfirmation",
            "AlertDialog(",
            "Saved Library memories, knowledge and research documents will not be deleted.",
            'placeholder = "Search saved knowledge"',
            'placeholder = "Search questions and answers"',
            "Library unavailable",
            "No matching items",
        ):
            self.assertIn(feature, shell)

    def test_step_05_research_result_is_scrollable_and_selectable(self):
        shell = (ROOT / "android/app/src/main/java/com/jarvis/app/ui/JarvisAppShell.kt").read_text()
        for feature in (
            "isProcessing: Boolean,",
            ".verticalScroll(rememberScrollState())",
            ".imePadding()",
            "enabled = query.isNotBlank() && !isProcessing",
            "SelectionContainer {",
            "Text(result, color = AuroraTextPrimary",
        ):
            self.assertIn(feature, shell)


    def test_step_06_restores_ui_state_and_persists_research_reports_atomically(self):
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        for feature in (
            "override fun onSaveInstanceState(outState: Bundle)",
            'outState.putString("active_destination", activeDestination)',
            'outState.putString("composer_text", composerText)',
            'outState.putString("research_query", researchQuery)',
            'outState.putBoolean("was_processing", isProcessing)',
            'AtomicFile(File(filesDir, "latest_research_result.txt"))',
            "private fun persistResearchResult(content: String): Boolean",
            "private fun restoreResearchResult(): String",
            'val content = brainReport.ifBlank { savedResult }',
            'val savedResult = researchResult',
            'preferences.getString("research_status", null)',
            'preferences.edit().putString("draft_message", value).apply()',
            'preferences.edit().putString("research_query", value).apply()',
        ):
            self.assertIn(feature, activity)

    def test_step_06_python_bridge_initialization_is_idempotent(self):
        bridge = (ROOT / "android_bridge.py").read_text()
        embedded = (ANDROID_PY / "android_bridge.py").read_text()
        self.assertIn("_app_data_dir = None", bridge)
        self.assertIn("_initialized_client_id = None", bridge)
        self.assertIn("Existing session context has been preserved", bridge)
        self.assertIn("_app_data_dir == resolved_root", bridge)
        self.assertEqual(bridge, embedded)


    def test_step_07_permissions_are_requested_only_when_the_feature_is_used(self):
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        manifest = ET.parse(ROOT / "android/app/src/main/AndroidManifest.xml").getroot()
        permissions = {item.attrib.get(ANDROID_NS + "name") for item in manifest.findall("uses-permission")}

        self.assertIn("registerForActivityResult(", activity)
        self.assertIn("ActivityResultContracts.RequestPermission()", activity)
        self.assertIn("microphonePermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)", activity)
        self.assertIn("private fun beginVoiceRecognition()", activity)
        self.assertIn("shouldShowRequestPermissionRationale", activity)
        self.assertNotIn("requestRuntimePermissions()", activity)
        self.assertNotIn("requestPermissions(", activity)
        self.assertNotIn("android.permission.WRITE_EXTERNAL_STORAGE", permissions)
        self.assertIn("android.permission.POST_NOTIFICATIONS", permissions)
        native_player = (ROOT / "android/app/src/main/java/com/jarvis/app/music/NativeMusicPlayer.kt").read_text()
        self.assertIn("Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q", native_player)
        self.assertIn("setDestinationInExternalPublicDir", native_player)
        self.assertIn("setDestinationInExternalFilesDir", native_player)
        self.assertNotIn("requestRuntimePermissions()", activity[activity.index("override fun onCreate"):activity.index("private fun initializeJarvis")])


    def test_step_08_android_16_target_sdk_and_edge_to_edge_insets_are_configured(self):
        build = (ROOT / "android/app/build.gradle.kts").read_text()
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        shell = (ROOT / "android/app/src/main/java/com/jarvis/app/ui/JarvisAppShell.kt").read_text()
        embedded_python = ROOT / "android/app/src/main/python"

        self.assertIn("compileSdk = 36", build)
        self.assertIn("targetSdk = 36", build)
        self.assertIn("WindowCompat.setDecorFitsSystemWindows(window, false)", activity)
        self.assertIn("WindowInsetsControllerCompat(window, window.decorView)", activity)
        self.assertIn("WindowInsets.safeDrawing", shell)
        self.assertIn(".windowInsetsPadding(WindowInsets.safeDrawing)", shell)
        self.assertFalse(list(embedded_python.rglob("__pycache__")))
        self.assertFalse(list(embedded_python.rglob("*.pyc")))

    def test_step_08_android_source_preflight_script_is_available(self):
        script = ROOT / "scripts/verify_android_source.py"
        self.assertTrue(script.is_file())
        self.assertIn("verify_python_mirror", script.read_text())
        self.assertIn("verify_packaging_clean", script.read_text())

    def test_step_09_speech_recognizer_is_released_after_terminal_callbacks(self):
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        self.assertIn("private fun releaseSpeechRecognizer(recognizer: SpeechRecognizer, cancel: Boolean = false)", activity)
        error_callback = activity[activity.index("override fun onError(error: Int)"):activity.index("override fun onResults(results: Bundle?)")]
        results_callback = activity[activity.index("override fun onResults(results: Bundle?)"):activity.index("override fun onPartialResults")]
        self.assertIn("releaseSpeechRecognizer(recognizer)", error_callback)
        self.assertIn("releaseSpeechRecognizer(recognizer)", results_callback)
        self.assertIn("if (speechRecognizer !== recognizer) return", activity)
        self.assertIn("speechRecognizer = null", activity)

    def test_step_09_release_preflight_runs_without_claiming_a_local_apk_build(self):
        import subprocess
        import sys
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts/verify_android_release.py")],
            cwd=ROOT, text=True, capture_output=True, check=False, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Android release source validation passed", result.stdout)
        self.assertIn("ANDROID RELEASE PREFLIGHT:", result.stdout)

    def test_step_09_release_preflight_is_wired_into_ci(self):
        script = ROOT / "scripts/verify_android_release.py"
        workflow = (ROOT / ".github/workflows/android-apk.yml").read_text()
        self.assertTrue(script.is_file())
        self.assertIn("--require-toolchain", workflow)
        self.assertIn("Java 17+", script.read_text())
        self.assertIn("Gradle 8.13.x", script.read_text())
        self.assertIn("Gradle 8.13 CI pin", script.read_text())
        self.assertIn("Android SDK Platform 36", script.read_text())
        self.assertIn("Android Build Tools 36.0.0", script.read_text())
        self.assertIn("permissions:\n  contents: read\n", workflow)
        self.assertNotIn("actions: write", workflow)

    def test_apk_workflow_builds_verifies_and_uploads_debug_artifact(self):
        workflow = (ROOT / ".github/workflows/android-apk.yml").read_text()
        self.assertIn("workflow_dispatch:", workflow)
        self.assertIn("permissions:\n  contents: read\n", workflow)
        self.assertNotIn("actions: write", workflow)
        self.assertIn("gradle --no-daemon --stacktrace assembleDebug", workflow)
        self.assertIn('"$BUILD_TOOLS/zipalign" -c -v 4', workflow)
        self.assertIn('apksigner" verify', workflow)
        self.assertIn("actions/upload-artifact@v4", workflow)
        self.assertIn("python scripts/verify_android_source.py", workflow)
        self.assertIn("python -m pytest -q", workflow)
        self.assertIn("python-version: '3.12'", workflow)


    def test_step_10_voice_session_stays_locked_until_terminal_callback(self):
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        start_voice = activity[activity.index("private fun startVoiceInput()"):activity.index("private fun beginVoiceRecognition()")]
        begin_voice = activity[activity.index("private fun beginVoiceRecognition()"):activity.index("private fun releaseSpeechRecognizer(")]
        end_speech = begin_voice[begin_voice.index("override fun onEndOfSpeech()"):begin_voice.index("override fun onError(error: Int)")]
        error_callback = begin_voice[begin_voice.index("override fun onError(error: Int)"):begin_voice.index("override fun onResults(results: Bundle?)")]
        results_callback = begin_voice[begin_voice.index("override fun onResults(results: Bundle?)"):begin_voice.index("override fun onPartialResults")]

        self.assertIn("if (isVoiceSessionActive)", start_voice)
        self.assertIn("releaseSpeechRecognizer(it, cancel = true)", start_voice)
        self.assertIn("isListening = isListening || isVoiceSessionActive", activity)
        self.assertIn('outState.putBoolean("was_listening", isVoiceSessionActive)', activity)
        self.assertIn("if (isProcessing || isVoiceSessionActive) return", begin_voice)
        self.assertIn("isVoiceSessionActive = true", begin_voice)
        self.assertIn('statusLabel = "Processing voice..."', end_speech)
        self.assertNotIn("isVoiceSessionActive = false", end_speech)
        self.assertIn("if (speechRecognizer !== recognizer) return@runOnUiThread", error_callback)
        self.assertIn("releaseSpeechRecognizer(recognizer)", error_callback)
        self.assertIn("if (speechRecognizer !== recognizer) return@runOnUiThread", results_callback)
        self.assertIn("releaseSpeechRecognizer(recognizer)", results_callback)

    def test_step_10_recognizer_release_is_idempotent_and_cancels_on_teardown(self):
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        release = activity[activity.index("private fun releaseSpeechRecognizer("):activity.index("override fun onInit(statusCode: Int)")]
        destroy = activity[activity.index("override fun onDestroy()"):]
        self.assertIn("if (speechRecognizer !== recognizer) return", release)
        self.assertIn("isVoiceSessionActive = false", release)
        self.assertIn("if (cancel)", release)
        self.assertIn("recognizer.cancel()", release)
        self.assertIn("recognizer.destroy()", release)
        self.assertIn("releaseSpeechRecognizer(recognizer, cancel = true)", destroy)

    def test_step_10_microphone_permission_launcher_has_one_call_site(self):
        activity = (ROOT / "android/app/src/main/java/com/jarvis/app/MainActivity.kt").read_text()
        self.assertEqual(
            activity.count("microphonePermissionLauncher.launch(Manifest.permission.RECORD_AUDIO)"),
            1,
            "Microphone permission must be launched from a single guarded call site.",
        )
        self.assertIn("if (microphonePermissionRequestPending) return", activity)

    def test_step_10_android_app_version_is_incremented_consistently(self):
        build = (ROOT / "android/app/build.gradle.kts").read_text()
        workflow = (ROOT / ".github/workflows/android-apk.yml").read_text()
        self.assertIn("versionCode = 705", build)
        self.assertIn('versionName = "7.0.5-dev"', build)
        self.assertIn("JARVIS-7.0.5-dev-Android-debug-APK", workflow)



if __name__ == "__main__":
    unittest.main()
