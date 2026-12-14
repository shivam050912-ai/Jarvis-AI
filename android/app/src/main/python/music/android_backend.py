"""Chaquopy bridge to JARVIS' embedded AndroidX Media3 player."""
from __future__ import annotations

import json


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

    def current_index(self) -> int:
        return int(self.native.currentIndex())

    def stop(self) -> None:
        self.native.stop()

    def set_loop_enabled(self, enabled: bool) -> None:
        self.native.setLoopEnabled(bool(enabled))
