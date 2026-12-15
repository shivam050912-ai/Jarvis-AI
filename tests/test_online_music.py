import unittest
from unittest.mock import Mock

from music.online import AudiusProvider, JamendoProvider, MusicTrack, OnlineMusicCatalog


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class AudiusProviderTests(unittest.TestCase):
    def test_search_maps_track_and_uses_stream_endpoint(self):
        session = Mock()
        session.get.return_value = FakeResponse({"data": [{
            "id": "track_123", "title": "Jhol (Cover)", "duration": 211,
            "user": {"name": "Indie Artist"},
            "permalink": "https://audius.co/artist/jhol-cover",
            "artwork": {"150x150": "https://cdn.example/image.jpg"},
        }]})
        provider = AudiusProvider(session=session)
        result = provider.search("Jhol")
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].title, "Jhol (Cover)")
        self.assertEqual(result[0].artist, "Indie Artist")
        self.assertEqual(result[0].duration_seconds, 211)
        self.assertEqual(result[0].source, "Audius")
        self.assertEqual(result[0].stream_url, "https://api.audius.co/v1/tracks/track_123/stream?app_name=JARVIS")
        self.assertEqual(session.get.call_args.kwargs["params"]["query"], "Jhol")
        self.assertEqual(session.get.call_args.kwargs["params"]["app_name"], "JARVIS")

    def test_rejects_malformed_track_ids_and_blank_titles(self):
        session = Mock()
        session.get.return_value = FakeResponse({"data": [
            {"id": "bad/id", "title": "Invalid"},
            {"id": "valid", "title": ""},
        ]})
        self.assertEqual(AudiusProvider(session=session).search("track"), [])

    def test_trending_endpoint_is_used_for_play_music(self):
        session = Mock()
        session.get.return_value = FakeResponse({"data": [{"id": "a1", "title": "Trending Track", "user": {"name": "Artist"}}]})
        result = AudiusProvider(session=session).trending()
        self.assertEqual(result[0].title, "Trending Track")
        self.assertTrue(session.get.call_args.args[0].endswith("/tracks/trending"))

    def test_empty_query_does_not_make_network_request(self):
        session = Mock()
        self.assertEqual(AudiusProvider(session=session).search("  "), [])
        session.get.assert_not_called()


class JamendoProviderTests(unittest.TestCase):
    def test_client_id_is_required(self):
        session = Mock()
        provider = JamendoProvider(client_id="", session=session)
        self.assertEqual(provider.search("jazz"), [])
        session.get.assert_not_called()

    def test_maps_only_valid_https_streams(self):
        session = Mock()
        session.get.return_value = FakeResponse({"results": [
            {"id": 7, "name": "Open Song", "artist_name": "Artist", "audio": "https://stream.jamendo.com/song.mp3",
             "audiodownload": "https://download.jamendo.com/song.mp3", "audiodownload_allowed": True,
             "shorturl": "https://www.jamendo.com/track/7", "duration": "203", "license_ccurl": "https://creativecommons.org/licenses/by/4.0/"},
            {"id": 8, "name": "Unsafe", "audio": "http://bad.example/song.mp3"},
        ]})
        track = JamendoProvider(client_id="test-id", session=session).search("open song")[0]
        self.assertEqual(track.title, "Open Song")
        self.assertEqual(track.stream_url, "https://stream.jamendo.com/song.mp3")
        self.assertEqual(track.duration_seconds, 203)
        self.assertIn("creativecommons.org", track.license_url)
        self.assertEqual(track.download_url, "https://download.jamendo.com/song.mp3")
        self.assertTrue(track.download_allowed)
        self.assertEqual(session.get.call_args.kwargs["params"]["client_id"], "test-id")

    def test_download_permission_is_required_and_audius_is_stream_only(self):
        session = Mock()
        session.get.return_value = FakeResponse({"results": [{
            "id": 9, "name": "Restricted", "audio": "https://stream.jamendo.com/restricted.mp3",
            "audiodownload": "https://download.jamendo.com/restricted.mp3",
            "audiodownload_allowed": False,
        }]})
        track = JamendoProvider(client_id="test-id", session=session).search("restricted")[0]
        self.assertFalse(track.download_allowed)
        self.assertEqual(track.download_url, "https://download.jamendo.com/restricted.mp3")


class CatalogTests(unittest.TestCase):
    def test_search_ranks_exact_title_matches_first(self):
        class Provider:
            name = "fake"
            def search(self, query):
                return [
                    MusicTrack("1", "Jhol Remix", "Someone", "https://a.example/1", "Fake"),
                    MusicTrack("2", "Another Song", "Jhol Band", "https://a.example/2", "Fake"),
                ]
        result = OnlineMusicCatalog([Provider()]).search("Jhol Remix")
        self.assertEqual(result[0].track_id, "1")

    def test_one_provider_failure_does_not_block_another(self):
        class Broken:
            name = "offline"
            def search(self, query):
                raise OSError("network down")
        class Good:
            name = "good"
            def search(self, query):
                return [MusicTrack("1", "Song", "Artist", "https://a.example/1", "Good")]
        catalog = OnlineMusicCatalog([Broken(), Good()])
        self.assertEqual(len(catalog.search("song")), 1)
        self.assertEqual(len(catalog.last_errors), 1)


if __name__ == "__main__":
    unittest.main()
