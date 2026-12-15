import sys
import types
import unittest
from unittest.mock import Mock, patch

from music.online import MusicTrack


class AndroidMusicBackendTests(unittest.TestCase):
    def _backend(self):
        native = Mock()
        native.toggleLoop.return_value = True
        fake_java = types.ModuleType("java")
        fake_java.jclass = Mock(return_value=native)
        with patch.dict(sys.modules, {"java": fake_java}):
            from music.android_backend import AndroidMedia3Backend
            backend = AndroidMedia3Backend()
        return backend, native

    def test_toggle_loop_calls_native_media3_service(self):
        backend, native = self._backend()
        self.assertTrue(backend.toggle_loop())
        native.toggleLoop.assert_called_once_with()

    def test_authorized_jamendo_download_is_queued(self):
        backend, native = self._backend()
        track = MusicTrack(
            "track-1", "Example", "Artist", "https://stream.jamendo.com/a", "Jamendo",
            download_url="https://mp3d.jamendo.com/a.mp3", download_allowed=True,
        )
        self.assertEqual(backend.download(track), "Download queued: Example")
        native.download.assert_called_once_with(
            "https://mp3d.jamendo.com/a.mp3", "Example", "Artist"
        )

    def test_download_refuses_unapproved_or_non_jamendo_track(self):
        backend, native = self._backend()
        unapproved = MusicTrack(
            "track-1", "Example", "Artist", "https://stream.example/a", "Audius"
        )
        with self.assertRaisesRegex(ValueError, "Only provider-authorized Jamendo"):
            backend.download(unapproved)
        native.download.assert_not_called()

    def test_download_refuses_unsafe_provider_url(self):
        backend, native = self._backend()
        track = MusicTrack(
            "track-1", "Example", "Artist", "https://stream.jamendo.com/a", "Jamendo",
            download_url="http://mp3d.jamendo.com/a.mp3", download_allowed=True,
        )
        with self.assertRaisesRegex(ValueError, "unsafe download URL"):
            backend.download(track)
        native.download.assert_not_called()


if __name__ == "__main__":
    unittest.main()
