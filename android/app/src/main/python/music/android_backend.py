"""Chaquopy bridge to JARVIS' embedded AndroidX Media3 player."""
from __future__ import annotations

import json
from urllib.parse import urlsplit


class AndroidMedia3Backend:
    def __init__(self):
        try:
            from java import jclass
            self.native = jclass("com.jarvis.app.music.NativeMusicPlayer")
        except Exception as error:
            raise RuntimeError(
                "The built-in Android audio engine is available only inside the JARVIS APK"
            ) from error

    def play(self, url: str, title: str, artist: str = "") -> None:
        self.native.play(url, title, artist)

    def play_queue(self, tracks, index: int = 0) -> None:
        payload = [
            {
                "id": track.track_id,
                "title": track.title,
                "artist": track.artist,
                "url": track.stream_url,
                "source": track.source,
                "artwork": track.artwork_url,
            }
            for track in tracks
        ]
        self.native.playQueue(json.dumps(payload, ensure_ascii=False), int(index))

    def pause(self) -> None:
        self.native.pause()

    def resume(self) -> None:
        self.native.resume()

    def next(self) -> None:
        self.native.next()

    def previous(self) -> None:
        self.native.previous()

    def toggle_loop(self) -> bool:
        """Toggle Android Media3 single-track repeat mode."""
        return bool(self.native.toggleLoop())

    def download(self, track) -> str:
        """Queue a download only when Jamendo explicitly authorizes the track."""
        if str(getattr(track, "source", "")).casefold() != "jamendo":
            raise ValueError("Only provider-authorized Jamendo tracks can be downloaded.")
        if not bool(getattr(track, "download_allowed", False)):
            raise ValueError("The provider has not authorized this track for download.")
        raw_url = str(getattr(track, "download_url", "") or "").strip()
        try:
            parsed = urlsplit(raw_url)
            host = (parsed.hostname or "").casefold()
            valid = (
                parsed.scheme.casefold() == "https"
                and (host == "jamendo.com" or host.endswith(".jamendo.com"))
                and parsed.username is None
                and parsed.password is None
                and parsed.port in (None, 443)
            )
        except ValueError:
            valid = False
        if not valid:
            raise ValueError("The provider returned an unsafe download URL.")
        self.native.download(raw_url, str(track.title), str(track.artist))
        return f"Download queued: {track.title}"

    def current_index(self) -> int:
        return int(self.native.currentIndex())

    def stop(self) -> None:
        self.native.stop()
