"""Regression tests for the Android-only Media3 music controller copy."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest

from music.online import MusicTrack


ANDROID_PYTHON = Path(__file__).resolve().parents[1] / "android" / "app" / "src" / "main" / "python"
PLAYER_PATH = ANDROID_PYTHON / "music" / "player.py"
_spec = importlib.util.spec_from_file_location("jarvis_android_music_player", PLAYER_PATH)
_android_player = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(_android_player)
AndroidMusicPlayer = _android_player.MusicPlayer


class FakeCatalog:
    def __init__(self, tracks):
        self.tracks = list(tracks)
        self.last_errors = []

    def search(self, query):
        return self.tracks

    def trending(self):
        return self.tracks


class FakeBackend:
    def __init__(self):
        self.queues = []
        self.loop_values = []
        self.calls = []
        self.index = -1

    def play_queue(self, tracks, index):
        self.queues.append(([track.track_id for track in tracks], index))
        self.index = index

    def current_index(self):
        return self.index

    def pause(self): self.calls.append("pause")
    def resume(self): self.calls.append("resume")
    def next(self): self.index += 1
    def previous(self): self.index = max(0, self.index - 1)
    def stop(self): self.calls.append("stop")
    def set_loop_enabled(self, enabled): self.loop_values.append(enabled)


def tracks(count=2):
    return [
        MusicTrack(str(i), f"Jhol Version {i}", f"Artist {i}", f"https://audio.example/{i}.mp3", "Test")
        for i in range(1, count + 1)
    ]


class AndroidMusicFeatureTests(unittest.TestCase):
    def test_ambiguous_play_shows_numbered_choices_without_autoplay(self):
        backend = FakeBackend()
        player = AndroidMusicPlayer(catalog=FakeCatalog(tracks()), playback_backend=backend)
        handled, answer = player.handle("play Jhol")
        self.assertTrue(handled)
        self.assertIn("1. Jhol Version 1", answer)
        self.assertIn("2. Jhol Version 2", answer)
        self.assertEqual(backend.queues, [])
        self.assertTrue(player.pending_selection)

    def test_number_selects_exact_track_and_starts_queue_at_that_index(self):
        backend = FakeBackend()
        player = AndroidMusicPlayer(catalog=FakeCatalog(tracks()), playback_backend=backend)
        player.handle("play Jhol")
        handled, answer = player.handle("2")
        self.assertTrue(handled)
        self.assertIn("Jhol Version 2", answer)
        self.assertEqual(backend.queues[-1], (["1", "2"], 1))
        self.assertFalse(player.pending_selection)

    def test_invalid_number_keeps_pending_selection(self):
        player = AndroidMusicPlayer(catalog=FakeCatalog(tracks()), playback_backend=FakeBackend())
        player.handle("play Jhol")
        handled, answer = player.handle("9")
        self.assertTrue(handled)
        self.assertIn("Choose a number from 1 to 2", answer)
        self.assertTrue(player.pending_selection)

    def test_options_reprints_pending_choices(self):
        player = AndroidMusicPlayer(catalog=FakeCatalog(tracks()), playback_backend=FakeBackend())
        player.handle("search song Jhol")
        handled, answer = player.handle(":options")
        self.assertTrue(handled)
        self.assertIn("2. Jhol Version 2", answer)

    def test_single_result_starts_without_selection_prompt(self):
        backend = FakeBackend()
        player = AndroidMusicPlayer(catalog=FakeCatalog(tracks(1)), playback_backend=backend)
        handled, answer = player.handle("play Jhol")
        self.assertTrue(handled)
        self.assertIn("Now playing: Jhol Version 1", answer)
        self.assertEqual(backend.queues[-1], (["1"], 0))

    def test_loop_toggles_current_track_and_restores_queue_repeat(self):
        backend = FakeBackend()
        player = AndroidMusicPlayer(catalog=FakeCatalog(tracks(1)), playback_backend=backend)
        player.handle("play Jhol")
        self.assertEqual(player.handle(":loop"), (True, "Current-track loop enabled."))
        self.assertEqual(player.handle(":loop"), (True, "Current-track loop disabled."))
        self.assertEqual(backend.loop_values, [True, False])

    def test_loop_requires_an_active_selection(self):
        backend = FakeBackend()
        player = AndroidMusicPlayer(catalog=FakeCatalog(tracks(1)), playback_backend=backend)
        self.assertEqual(
            player.handle(":loop"),
            (True, "Play a song before enabling current-track loop."),
        )
        self.assertEqual(backend.loop_values, [])


if __name__ == "__main__":
    unittest.main()
