import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from music.online import MusicTrack
from music.player import LocalMusicPlayer, MusicPlayer, TermuxMPVBackend


class FakeCatalog:
    def __init__(self, tracks=None):
        self.tracks = list(tracks or [])
        self.last_errors = []
        self.searches = []
    def search(self, query):
        self.searches.append(query)
        return self.tracks
    def trending(self):
        return self.tracks


class FakeBackend:
    def __init__(self):
        self.queues = []
        self.calls = []
    def play_queue(self, tracks, index):
        self.queues.append(([track.track_id for track in tracks], index))
    def pause(self): self.calls.append("pause")
    def resume(self): self.calls.append("resume")
    def stop(self): self.calls.append("stop")


class MusicPlayerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "A Song.mp3").write_bytes(b"a")
        (self.root / "B Track.flac").write_bytes(b"b")
        (self.root / "notes.txt").write_text("not audio")
        self.calls = []

        def runner(args, **kwargs):
            self.calls.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")

        self.local = LocalMusicPlayer([self.root], runner=runner)
        self.player = MusicPlayer([self.root], runner=runner)

    def tearDown(self):
        self.temp.cleanup()

    @patch("music.player.shutil.which", return_value="/usr/bin/termux-media-player")
    def test_legacy_local_constructor_and_playlist_controls(self, _which):
        self.assertEqual(self.player.play("A Song"), "Now playing locally: A Song")
        self.assertEqual(self.player.next(), "Now playing locally: B Track")
        self.assertEqual(self.player.previous(), "Now playing locally: A Song")
        self.assertEqual(self.calls[0][1], "play")
        self.assertTrue(self.calls[0][2].endswith("A Song.mp3"))

    @patch("music.player.shutil.which", return_value="/usr/bin/termux-media-player")
    def test_pause_resume_stop(self, _which):
        self.assertEqual(self.player.pause(), "Music paused.")
        self.assertEqual(self.player.resume(), "Music resumed.")
        self.assertEqual(self.player.stop(), "Music stopped.")
        self.assertEqual([call[1] for call in self.calls], ["pause", "play", "stop"])

    def test_legacy_music_command_routing(self):
        with patch.object(self.player, "play", return_value="Now playing locally: A Song") as play:
            handled, answer = self.player.handle("play A Song")
        self.assertTrue(handled)
        self.assertEqual(answer, "Now playing locally: A Song")
        play.assert_called_once_with("A Song")
        self.assertEqual(self.player.handle("what is CSS"), (False, ""))

    @patch("music.player.shutil.which", return_value=None)
    def test_missing_termux_player_is_reported(self, _which):
        self.assertIn("media player is unavailable", self.player.play("A Song"))

    def test_no_local_songs_is_reported(self):
        empty = MusicPlayer([self.root / "missing"])
        self.assertIn("couldn't find local songs", empty.play(""))


    def test_termux_mpv_backend_launches_remote_audio_stream(self):
        track = MusicTrack("a", "Jhol", "Artist", "https://audio.example/jhol.mp3", "Audius")
        process = __import__("unittest.mock", fromlist=["Mock"]).Mock()
        process.poll.return_value = None
        with patch("music.player.subprocess.Popen", return_value=process) as popen:
            backend = TermuxMPVBackend("/usr/bin/mpv")
            backend.play_queue([track], 0)
        args = popen.call_args.args[0]
        self.assertEqual(args[0], "/usr/bin/mpv")
        self.assertIn("--no-video", args)
        self.assertEqual(args[-1], track.stream_url)
        self.assertEqual(backend.current_index(), 0)

    def test_termux_mpv_backend_pause_resume_and_stop(self):
        process = __import__("unittest.mock", fromlist=["Mock"]).Mock()
        process.poll.return_value = None
        backend = TermuxMPVBackend("/usr/bin/mpv")
        backend.process = process
        backend.pause()
        backend.resume()
        backend.stop()
        self.assertEqual(process.send_signal.call_count, 2)
        process.terminate.assert_called_once()

    def test_online_query_uses_catalog_and_embedded_backend_queue(self):
        tracks = [
            MusicTrack("a", "Jhol Cover", "Indie Artist", "https://api.audius.co/v1/tracks/a/stream", "Audius"),
            MusicTrack("b", "Jhol Acoustic", "Another Artist", "https://api.audius.co/v1/tracks/b/stream", "Audius"),
        ]
        catalog, backend = FakeCatalog(tracks), FakeBackend()
        player = MusicPlayer(catalog=catalog, playback_backend=backend)
        handled, message = player.handle("play jhol")
        self.assertTrue(handled)
        self.assertIn("Now playing: Jhol Cover", message)
        self.assertEqual(catalog.searches, ["jhol"])
        self.assertEqual(backend.queues[-1], (["a", "b"], 0))

    def test_online_next_previous_pause_resume_stop(self):
        tracks = [
            MusicTrack("a", "A", "Artist", "https://api.audius.co/v1/tracks/a/stream", "Audius"),
            MusicTrack("b", "B", "Artist", "https://api.audius.co/v1/tracks/b/stream", "Audius"),
        ]
        backend = FakeBackend()
        player = MusicPlayer(catalog=FakeCatalog(tracks), playback_backend=backend)
        player.play("A")
        self.assertIn("Now playing: B", player.next())
        self.assertIn("Now playing: A", player.previous())
        self.assertEqual(player.pause(), "Music paused.")
        self.assertEqual(player.resume(), "Music resumed.")
        self.assertEqual(player.stop(), "Music stopped.")
        self.assertEqual(backend.calls, ["pause", "resume", "stop"])

    def test_online_provider_failure_is_not_misreported_as_song_not_found(self):
        class BrokenCatalog(FakeCatalog):
            def search(self, query):
                self.last_errors = ["Audius: connection timed out"]
                return []

        player = MusicPlayer(catalog=BrokenCatalog([]), playback_backend=FakeBackend())
        response = player.play("Jhol")
        self.assertIn("temporarily unavailable", response)
        self.assertNotIn("couldn't find", response)

    def test_online_command_without_embedded_backend_does_not_claim_playback(self):
        track = MusicTrack("a", "Jhol Cover", "Artist", "https://api.audius.co/v1/tracks/a/stream", "Audius")
        player = MusicPlayer(catalog=FakeCatalog([track]))
        message = player.play("Jhol")
        self.assertIn("Termux CLI cannot play remote streams", message)
        self.assertIn("no audio was downloaded", message)

    def test_local_playback_remains_available_as_explicit_command(self):
        with patch("music.player.shutil.which", return_value="/usr/bin/termux-media-player"):
            online = MusicPlayer(catalog=FakeCatalog([]), local_player=self.local)
            handled, message = online.handle("play local A Song")
        self.assertTrue(handled)
        self.assertEqual(message, "Now playing locally: A Song")

    def test_search_song_displays_online_matches_without_starting_playback(self):
        track = MusicTrack("a", "Jhol Cover", "Artist", "https://api.audius.co/v1/tracks/a/stream", "Audius")
        catalog = FakeCatalog([track])
        player = MusicPlayer(catalog=catalog, playback_backend=FakeBackend())
        handled, message = player.handle("search song Jhol")
        self.assertTrue(handled)
        self.assertIn("Jhol Cover", message)
        self.assertEqual(catalog.searches, ["Jhol"])

    def test_android_backend_native_skip_controls_keep_queue_index_in_sync(self):
        class NativeBackend(FakeBackend):
            def __init__(self):
                super().__init__()
                self.index = 0
            def play_queue(self, tracks, index):
                super().play_queue(tracks, index)
                self.index = index
            def current_index(self):
                return self.index
            def next(self):
                self.index = (self.index + 1) % 2
            def previous(self):
                self.index = (self.index - 1) % 2

        tracks = [
            MusicTrack("a", "A", "Artist", "https://api.audius.co/v1/tracks/a/stream", "Audius"),
            MusicTrack("b", "B", "Artist", "https://api.audius.co/v1/tracks/b/stream", "Audius"),
        ]
        backend = NativeBackend()
        player = MusicPlayer(catalog=FakeCatalog(tracks), playback_backend=backend)
        player.play("A")
        backend.index = 1  # Simulate skipping from the Android notification.
        self.assertIn("Now playing: A", player.next())
        self.assertEqual(player.index, 0)
        self.assertIn("Now playing: B", player.previous())
        self.assertEqual(player.index, 1)


if __name__ == "__main__":
    unittest.main()
