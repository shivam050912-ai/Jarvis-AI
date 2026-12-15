import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from music.online import MusicTrack
from music.player import _HTTPSOnlyRedirectHandler, _download_permitted_track


class FakeDownloadResponse(io.BytesIO):
    def __init__(self, body=b"audio-data", url="https://mp3d.jamendo.com/song.mp3", length=None):
        super().__init__(body)
        self.headers = {"Content-Length": str(length if length is not None else len(body))}
        self._url = url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


class FakeOpener:
    def __init__(self, response):
        self.response = response

    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        return self.response


class MusicDownloadTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.directory = Path(self.temp.name)
        self.track = MusicTrack(
            "jamendo-1", "Open Song", "An Artist", "https://stream.example/song", "Jamendo",
            permalink="https://www.jamendo.com/track/1",
            license_url="https://creativecommons.org/licenses/by/4.0/",
            download_url="https://mp3d.jamendo.com/song.mp3",
            download_allowed=True,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_allowed_track_downloads_audio_and_attribution(self):
        opener = FakeOpener(FakeDownloadResponse())
        with patch("music.player.urllib.request.build_opener", return_value=opener):
            saved = _download_permitted_track(self.track, self.directory)
        self.assertEqual(saved.read_bytes(), b"audio-data")
        attribution = saved.with_suffix(saved.suffix + ".txt").read_text()
        self.assertIn("Source: Jamendo", attribution)
        self.assertIn("creativecommons.org", attribution)
        self.assertEqual(opener.timeout, 25)

    def test_existing_files_are_not_overwritten(self):
        existing = self.directory / "Open Song - An Artist.mp3"
        existing.write_bytes(b"existing")
        opener = FakeOpener(FakeDownloadResponse())
        with patch("music.player.urllib.request.build_opener", return_value=opener):
            saved = _download_permitted_track(self.track, self.directory)
        self.assertEqual(existing.read_bytes(), b"existing")
        self.assertEqual(saved.read_bytes(), b"audio-data")
        self.assertIn("(2)", saved.name)

    def test_oversize_content_length_is_rejected_before_writing(self):
        opener = FakeOpener(FakeDownloadResponse(length=151 * 1024 * 1024))
        with patch("music.player.urllib.request.build_opener", return_value=opener):
            with self.assertRaisesRegex(ValueError, "150 MB"):
                _download_permitted_track(self.track, self.directory)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_unapproved_track_and_insecure_url_are_rejected(self):
        unapproved = MusicTrack(
            "x", "Restricted", "Artist", "https://stream.example/x", "Audius",
            download_url="https://mp3d.jamendo.com/x.mp3", download_allowed=True,
        )
        with self.assertRaisesRegex(ValueError, "not marked as downloadable"):
            _download_permitted_track(unapproved, self.directory)
        insecure = MusicTrack(
            "y", "Unsafe", "Artist", "https://stream.example/y", "Jamendo",
            download_url="http://mp3d.jamendo.com/y.mp3", download_allowed=True,
        )
        with self.assertRaisesRegex(ValueError, "not marked as downloadable"):
            _download_permitted_track(insecure, self.directory)

    def test_redirect_handler_rejects_http_downgrade(self):
        handler = _HTTPSOnlyRedirectHandler()
        with self.assertRaises(Exception):
            handler.redirect_request(None, None, 302, "Found", {}, "http://download.example/song.mp3")


if __name__ == "__main__":
    unittest.main()
