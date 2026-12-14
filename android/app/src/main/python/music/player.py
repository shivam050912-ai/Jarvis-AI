"""Online-first music player with optional local playback in Termux CLI.

The Android APK uses its embedded Media3 engine. The Termux CLI keeps the
existing local-file player, because Termux:API's command accepts local files,
not remote stream URLs.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Iterable

from music.online import MusicTrack, OnlineMusicCatalog

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wav", ".wma"}


def _default_music_roots() -> list[Path]:
    roots: list[Path] = []
    configured = os.environ.get("JARVIS_MUSIC_DIR")
    if configured:
        roots.append(Path(configured).expanduser())
    home = Path.home()
    roots.extend([home / "storage" / "music", Path("/sdcard/Music"), Path("/storage/emulated/0/Music")])
    result, seen = [], set()
    for root in roots:
        if str(root) not in seen:
            seen.add(str(root))
            result.append(root)
    return result


class LocalMusicPlayer:
    """Backward-compatible local library controller for Termux CLI users."""

    def __init__(self, roots=None, runner: Callable = subprocess.run, command="termux-media-player"):
        self.roots = [Path(p).expanduser() for p in (roots or _default_music_roots())]
        self.runner, self.command = runner, command
        self.playlist: list[Path] = []
        self.index = -1

    def scan(self) -> list[Path]:
        tracks, seen = [], set()
        for root in self.roots:
            if not root.is_dir():
                continue
            try:
                for path in root.rglob("*"):
                    if path.is_file() and path.suffix.casefold() in AUDIO_EXTENSIONS:
                        key = str(path.resolve())
                        if key not in seen:
                            seen.add(key)
                            tracks.append(path)
            except (OSError, PermissionError):
                continue
        tracks.sort(key=lambda path: path.name.casefold())
        return tracks

    def _run(self, *args: str) -> tuple[bool, str]:
        if not shutil.which(self.command):
            return False, "The Termux:API media player is unavailable. Install the Termux:API companion app and run `pkg install termux-api`."
        try:
            result = self.runner([self.command, *args], capture_output=True, text=True, timeout=20, check=False)
        except (OSError, subprocess.TimeoutExpired) as error:
            return False, f"Music player error: {error}"
        if result.returncode != 0:
            return False, (result.stderr or result.stdout or "Playback command failed.").strip()
        return True, (result.stdout or "").strip()

    def play(self, query: str = "") -> str:
        tracks = self.scan()
        if not tracks:
            return "I couldn't find local songs. Check that your Music folder is accessible."
        needle = self._normalise(query)
        if needle:
            matches = [path for path in tracks if needle in self._normalise(path.stem)]
            if not matches:
                return f"I couldn't find a local song matching '{query}'."
            chosen = matches[0]
            self.playlist, self.index = tracks, tracks.index(chosen)
        else:
            self.playlist, self.index, chosen = tracks, 0, tracks[0]
        ok, detail = self._run("play", str(chosen))
        return f"Now playing locally: {chosen.stem}" if ok else detail

    @staticmethod
    def _normalise(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()

    def next(self) -> str:
        if not self.playlist:
            return "There is no local playlist. Say 'play local music' first."
        self.index = (self.index + 1) % len(self.playlist)
        path = self.playlist[self.index]
        ok, detail = self._run("play", str(path))
        return f"Now playing locally: {path.stem}" if ok else detail

    def previous(self) -> str:
        if not self.playlist:
            return "There is no local playlist. Say 'play local music' first."
        self.index = (self.index - 1) % len(self.playlist)
        path = self.playlist[self.index]
        ok, detail = self._run("play", str(path))
        return f"Now playing locally: {path.stem}" if ok else detail

    def pause(self) -> str:
        ok, detail = self._run("pause")
        return "Music paused." if ok else detail

    def resume(self) -> str:
        ok, detail = self._run("play")
        return "Music resumed." if ok else detail

    def stop(self) -> str:
        ok, detail = self._run("stop")
        return "Music stopped." if ok else detail


class MusicPlayer:
    """Online-first music search and playback controller.

    Pass `playback_backend` when running in the Android APK. Explicit `roots`
    with no catalog/backend retains the old local-only constructor behavior for
    backwards compatibility with existing Python integrations and tests.
    """

    def __init__(self, roots=None, runner: Callable = subprocess.run, command="termux-media-player",
                 catalog=None, playback_backend=None, local_player=None):
        self.catalog = catalog or OnlineMusicCatalog()
        self.playback_backend = playback_backend
        self._legacy_local_mode = roots is not None and catalog is None and playback_backend is None
        self.local_player = local_player or LocalMusicPlayer(roots, runner=runner, command=command)
        self.playlist: list[MusicTrack] = []
        self.index = -1
        self.last_errors: list[str] = []
        self.pending_selection = False
        self.loop_enabled = False

    def _play_track(self, track: MusicTrack) -> str:
        if self.playback_backend is None:
            return (
                f"Found online: {track.display_name} ({track.source}), but this Termux CLI cannot play remote streams. "
                "Use the JARVIS Android app for built-in streaming playback; no audio was downloaded."
            )
        try:
            queue_method = getattr(self.playback_backend, "play_queue", None)
            if callable(queue_method):
                queue_method(self.playlist, self.index)
            else:
                self.playback_backend.play(track.stream_url, track.title, track.artist)
        except Exception as error:
            return f"I found {track.display_name}, but playback could not start: {error}"
        return f"Now playing: {track.display_name} · {track.source}"

    @staticmethod
    def _choice_message(tracks: list[MusicTrack]) -> str:
        lines = ["I found multiple matches. Reply with a number to play one:"]
        lines.extend(
            f"{number}. {track.display_name} [{track.source}]"
            for number, track in enumerate(tracks, start=1)
        )
        return "\n".join(lines)

    def _choose_track(self, number: int) -> str:
        if not self.pending_selection or not self.playlist:
            return "There is no pending song selection. Search for a song first."
        if number < 1 or number > len(self.playlist):
            return f"Choose a number from 1 to {len(self.playlist)}."
        self.index = number - 1
        self.pending_selection = False
        return self._play_track(self.playlist[self.index])

    def _remote_play(self, query: str = "") -> str:
        try:
            tracks = self.catalog.trending() if not query.strip() else self.catalog.search(query)
        except Exception as error:
            return f"Online music search failed: {error}"
        self.last_errors = list(getattr(self.catalog, "last_errors", []))
        if not tracks:
            self.pending_selection = False
            if self.last_errors:
                return (
                    "Online music search is temporarily unavailable. Check your internet connection "
                    "and try again. Some music sources may also be rate-limited."
                )
            if query.strip():
                return f"I couldn't find '{query}' in the connected online music catalogs. These catalogs do not include every commercial release."
            return "I couldn't load online music recommendations right now. Please try again when the connection is available."
        self.playlist = list(tracks[:8])
        if len(self.playlist) > 1:
            self.index = -1
            self.pending_selection = True
            return self._choice_message(self.playlist)
        self.index = 0
        self.pending_selection = False
        return self._play_track(self.playlist[0])

    def play(self, query: str = "") -> str:
        if self._legacy_local_mode:
            return self.local_player.play(query)
        return self._remote_play(query)

    def search(self, query: str) -> str:
        tracks = self.catalog.search(query)
        self.last_errors = list(getattr(self.catalog, "last_errors", []))
        if not tracks:
            self.pending_selection = False
            if self.last_errors:
                return "Online music search is temporarily unavailable. Check your internet connection and try again."
            return f"I couldn't find '{query}' in the connected online music catalogs."
        self.playlist = list(tracks[:8])
        self.index = -1
        self.pending_selection = True
        return self._choice_message(self.playlist)

    def toggle_loop(self) -> str:
        if not self.playlist or self.index < 0:
            return "Play a song before enabling current-track loop."
        if self.playback_backend is None:
            return "Track looping is available in the JARVIS Android player."
        setter = getattr(self.playback_backend, "set_loop_enabled", None)
        if not callable(setter):
            return "The current playback engine does not support track looping."
        next_state = not self.loop_enabled
        try:
            setter(next_state)
        except Exception as error:
            return f"Could not change track loop: {error}"
        self.loop_enabled = next_state
        return "Current-track loop enabled." if next_state else "Current-track loop disabled."

    def _sync_backend_index(self) -> None:
        if self.playback_backend is None:
            return
        getter = getattr(self.playback_backend, "current_index", None)
        if callable(getter):
            try:
                current = int(getter())
                if 0 <= current < len(self.playlist):
                    self.index = current
            except (TypeError, ValueError, RuntimeError):
                pass

    def next(self) -> str:
        if self._legacy_local_mode:
            return self.local_player.next()
        if not self.playlist:
            return "There is no online music queue. Play a song first."
        self._sync_backend_index()
        self.index = (self.index + 1) % len(self.playlist)
        native_skip = getattr(self.playback_backend, "next", None) if self.playback_backend else None
        if callable(native_skip):
            try:
                native_skip()
                return f"Now playing: {self.playlist[self.index].display_name} · {self.playlist[self.index].source}"
            except Exception as error:
                return f"Could not skip to the next song: {error}"
        return self._play_track(self.playlist[self.index])

    def previous(self) -> str:
        if self._legacy_local_mode:
            return self.local_player.previous()
        if not self.playlist:
            return "There is no online music queue. Play a song first."
        self._sync_backend_index()
        self.index = (self.index - 1) % len(self.playlist)
        native_skip = getattr(self.playback_backend, "previous", None) if self.playback_backend else None
        if callable(native_skip):
            try:
                native_skip()
                return f"Now playing: {self.playlist[self.index].display_name} · {self.playlist[self.index].source}"
            except Exception as error:
                return f"Could not return to the previous song: {error}"
        return self._play_track(self.playlist[self.index])

    def pause(self) -> str:
        if self._legacy_local_mode:
            return self.local_player.pause()
        if self.playback_backend is None:
            return "Pause is available while streaming in the JARVIS Android app."
        try:
            self.playback_backend.pause()
            return "Music paused."
        except Exception as error:
            return f"Could not pause music: {error}"

    def resume(self) -> str:
        if self._legacy_local_mode:
            return self.local_player.resume()
        if self.playback_backend is None:
            return "Resume is available while streaming in the JARVIS Android app."
        try:
            self.playback_backend.resume()
            return "Music resumed."
        except Exception as error:
            return f"Could not resume music: {error}"

    def stop(self) -> str:
        if self._legacy_local_mode:
            return self.local_player.stop()
        if self.playback_backend is None:
            return "Stop is available while streaming in the JARVIS Android app."
        try:
            self.playback_backend.stop()
            return "Music stopped."
        except Exception as error:
            return f"Could not stop music: {error}"

    def handle(self, text: str) -> tuple[bool, str]:
        value = text.strip()
        lowered = value.casefold()
        if self.pending_selection and value.isdigit():
            return True, self._choose_track(int(value))
        if lowered in {":options", "options", "show options"} and self.pending_selection:
            return True, self._choice_message(self.playlist)
        if lowered in {":loop", "loop", "loop music", "repeat current song"}:
            return True, self.toggle_loop()
        if lowered in {"pause", "pause music", "music pause"}:
            return True, self.pause()
        if lowered in {"resume", "resume music", "continue music", "continue playing"}:
            return True, self.resume()
        if lowered in {"next", "next song", "next track", "skip", "skip song"}:
            return True, self.next()
        if lowered in {"previous", "previous song", "previous track", "last song"}:
            return True, self.previous()
        if lowered in {"stop music", "stop the music", "stop song", "music stop"}:
            return True, self.stop()
        if lowered in {"play local music", "play my music", "play local songs"}:
            return True, self.local_player.play()
        if lowered.startswith("play local "):
            return True, self.local_player.play(value[len("play local "):].strip())
        if lowered.startswith("search song "):
            return True, self.search(value[len("search song "):].strip())
        if lowered in {"play music", "play songs", "start music", "music"}:
            return True, self.play()
        match = re.match(r"^(?:play|start playing)\s+(.+)$", value, flags=re.I)
        if match:
            query = match.group(1).strip()
            if query.casefold() in {"music", "songs", "my music"}:
                query = ""
            return True, self.play(query)
        return False, ""
