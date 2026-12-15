"""Online-first music discovery and playback for Termux and Android."""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from music.online import MusicTrack, OnlineMusicCatalog

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wav", ".wma"}
MAX_DOWNLOAD_BYTES = 150 * 1024 * 1024
DOWNLOAD_CHUNK_BYTES = 64 * 1024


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


def _safe_https_url(value: object) -> str:
    url = str(value or "").strip()
    try:
        parsed = urlsplit(url)
        if parsed.scheme.casefold() != "https" or not parsed.hostname:
            return ""
        if parsed.username or parsed.password or parsed.port not in (None, 443):
            return ""
    except (TypeError, ValueError):
        return ""
    return url


def _download_directory() -> Path:
    home = Path.home()
    public_music = home / "storage" / "music"
    if public_music.is_dir():
        return public_music / "JARVIS Downloads"
    return home / "JARVIS_Music_Downloads"


def _safe_filename(value: str) -> str:
    name = re.sub(r"[^A-Za-z0-9._ -]+", "", str(value or "")).strip(" .-")
    name = re.sub(r"\s+", " ", name)[:100]
    return name or "JARVIS track"


class _HTTPSOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _safe_https_url(newurl):
            raise urllib.error.URLError("Download redirect was not a valid HTTPS URL")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _download_permitted_track(track: MusicTrack, directory: Path | None = None) -> Path:
    """Download only Jamendo-authorized HTTPS files and keep attribution beside them."""
    download_url = _safe_https_url(track.download_url)
    host = urlsplit(download_url).hostname.casefold() if download_url else ""
    if track.source.casefold() != "jamendo" or not track.download_allowed or not (host == "jamendo.com" or host.endswith(".jamendo.com")):
        raise ValueError("This track is not marked as downloadable by its provider.")
    target_dir = (directory or _download_directory()).expanduser()
    target_dir.mkdir(parents=True, exist_ok=True)
    base = _safe_filename(f"{track.title} - {track.artist}")
    if not base.casefold().endswith((".mp3", ".m4a", ".ogg", ".flac", ".wav")):
        base += ".mp3"
    candidate = target_dir / base
    suffix = 2
    while candidate.exists() or candidate.with_suffix(candidate.suffix + ".txt").exists():
        candidate = target_dir / f"{Path(base).stem} ({suffix}){Path(base).suffix}"
        suffix += 1

    partial = candidate.with_name(candidate.name + ".part")
    metadata = candidate.with_suffix(candidate.suffix + ".txt")
    opener = urllib.request.build_opener(_HTTPSOnlyRedirectHandler())
    request = urllib.request.Request(
        track.download_url,
        headers={"User-Agent": "JARVIS/7.0.3 music downloader", "Accept": "audio/*,application/octet-stream;q=0.9,*/*;q=0.1"},
    )
    try:
        with opener.open(request, timeout=25) as response:
            if not _safe_https_url(response.geturl()):
                raise ValueError("The download server redirected to an unsafe URL.")
            length = response.headers.get("Content-Length")
            if length:
                try:
                    if int(length) > MAX_DOWNLOAD_BYTES:
                        raise ValueError("The track is larger than the 150 MB download limit.")
                except (TypeError, ValueError) as error:
                    if isinstance(error, ValueError) and "150 MB" in str(error):
                        raise
            total = 0
            with partial.open("xb") as output:
                while True:
                    chunk = response.read(DOWNLOAD_CHUNK_BYTES)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_DOWNLOAD_BYTES:
                        raise ValueError("The track exceeded the 150 MB download limit.")
                    output.write(chunk)
        if total == 0:
            raise ValueError("The download server returned an empty audio file.")
        # Hard-link creation is atomic and does not overwrite an existing file.
        os.link(partial, candidate)
        partial.unlink(missing_ok=True)
        attribution = [
            f"Title: {track.title}",
            f"Artist: {track.artist}",
            f"Source: {track.source}",
        ]
        if track.permalink:
            attribution.append(f"Track page: {track.permalink}")
        if track.license_url:
            attribution.append(f"License: {track.license_url}")
        try:
            with metadata.open("x", encoding="utf-8") as output:
                output.write("\n".join(attribution) + "\n")
        except Exception:
            candidate.unlink(missing_ok=True)
            raise
        return candidate
    except Exception:
        partial.unlink(missing_ok=True)
        metadata.unlink(missing_ok=True)
        raise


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


class TermuxMPVBackend:
    """Play remote catalog streams in Termux with MPV (audio-only)."""

    def __init__(self, executable: str | None = None):
        self.executable = executable or shutil.which("mpv")
        if not self.executable:
            raise RuntimeError("mpv is not installed. Run: pkg install mpv")
        self.tracks: list[MusicTrack] = []
        self.index = -1
        self.process = None
        self.loop_enabled = False

    def _start(self, track: MusicTrack) -> None:
        if not _safe_https_url(track.stream_url):
            raise RuntimeError("The music source did not provide a secure HTTPS stream.")
        self.stop()
        args = [self.executable, "--no-video", "--no-terminal", "--really-quiet", f"--title=JARVIS - {track.display_name}"]
        if self.loop_enabled:
            args.append("--loop-file=inf")
        args.append(track.stream_url)
        self.process = subprocess.Popen(
            args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    def play(self, url: str, title: str, artist: str = "") -> None:
        self.tracks = [MusicTrack("direct", title, artist, url, "Online")]
        self.index = 0
        self._start(self.tracks[0])

    def play_queue(self, tracks, index: int = 0) -> None:
        self.tracks = list(tracks)
        if not self.tracks:
            raise RuntimeError("The online music queue is empty.")
        self.index = max(0, min(int(index), len(self.tracks) - 1))
        self._start(self.tracks[self.index])

    def current_index(self) -> int:
        return self.index

    def next(self) -> None:
        if not self.tracks:
            raise RuntimeError("There is no online music queue.")
        self.index = (self.index + 1) % len(self.tracks)
        self._start(self.tracks[self.index])

    def previous(self) -> None:
        if not self.tracks:
            raise RuntimeError("There is no online music queue.")
        self.index = (self.index - 1) % len(self.tracks)
        self._start(self.tracks[self.index])

    def toggle_loop(self) -> bool:
        self.loop_enabled = not self.loop_enabled
        if self.tracks and 0 <= self.index < len(self.tracks):
            self._start(self.tracks[self.index])
        return self.loop_enabled

    def download(self, track: MusicTrack) -> str:
        path = _download_permitted_track(track)
        return f"Download complete: {path}"

    def pause(self) -> None:
        if self.process is None or self.process.poll() is not None:
            raise RuntimeError("No online song is currently playing.")
        self.process.send_signal(signal.SIGSTOP)

    def resume(self) -> None:
        if self.process is None or self.process.poll() is not None:
            raise RuntimeError("No online song is currently playing.")
        self.process.send_signal(signal.SIGCONT)

    def stop(self) -> None:
        process = self.process
        self.process = None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()


class MusicPlayer:
    """Online-first music search, numbered selection, playback and controls."""

    def __init__(self, roots=None, runner: Callable = subprocess.run, command="termux-media-player",
                 catalog=None, playback_backend=None, local_player=None):
        self.catalog = catalog or OnlineMusicCatalog()
        self._legacy_local_mode = roots is not None and catalog is None and playback_backend is None
        if playback_backend is None and not self._legacy_local_mode:
            mpv = shutil.which("mpv")
            if mpv:
                playback_backend = TermuxMPVBackend(mpv)
        self.playback_backend = playback_backend
        self.local_player = local_player or LocalMusicPlayer(roots, runner=runner, command=command)
        self.playlist: list[MusicTrack] = []
        self.index = -1
        self.last_errors: list[str] = []
        self.awaiting_selection = False

    @staticmethod
    def _options_text(tracks: list[MusicTrack]) -> str:
        return "Choose a track by entering its number:\n" + "\n".join(
            f"{index + 1}. {track.display_name} [{track.source}]" for index, track in enumerate(tracks[:8])
        )

    def options(self) -> str:
        if not self.playlist:
            return "There is no music search list to show. Search for a song first."
        return self._options_text(self.playlist)

    def select_track(self, number: int) -> str:
        if not self.awaiting_selection:
            return "There is no pending song selection. Search for a song first."
        if number < 1 or number > len(self.playlist):
            return f"Please choose a number from 1 to {len(self.playlist)}."
        self.index = number - 1
        self.awaiting_selection = False
        return self._play_track(self.playlist[self.index])

    def _play_track(self, track: MusicTrack) -> str:
        if self.playback_backend is None:
            return (
                f"Found online: {track.display_name} ({track.source}), but this Termux CLI cannot play remote streams. "
                "Install mpv in Termux with `pkg install mpv` to enable online audio playback; no audio was downloaded."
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

    def _remote_play(self, query: str = "") -> str:
        try:
            tracks = self.catalog.trending() if not query.strip() else self.catalog.search(query)
        except Exception as error:
            return f"Online music search failed: {error}"
        self.last_errors = list(getattr(self.catalog, "last_errors", []))
        if not tracks:
            self.playlist, self.index, self.awaiting_selection = [], -1, False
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
            self.awaiting_selection = True
            return self._options_text(self.playlist)
        self.index = 0
        self.awaiting_selection = False
        return self._play_track(self.playlist[0])

    def play(self, query: str = "") -> str:
        if self._legacy_local_mode:
            return self.local_player.play(query)
        return self._remote_play(query)

    def search(self, query: str) -> str:
        tracks = self.catalog.search(query)
        self.last_errors = list(getattr(self.catalog, "last_errors", []))
        if not tracks:
            self.playlist, self.index, self.awaiting_selection = [], -1, False
            if self.last_errors:
                return "Online music search is temporarily unavailable. Check your internet connection and try again."
            return f"I couldn't find '{query}' in the connected online music catalogs."
        self.playlist = list(tracks[:8])
        self.index = -1
        self.awaiting_selection = True
        return "Online matches:\n" + "\n".join(
            f"{index + 1}. {track.display_name} [{track.source}]" for index, track in enumerate(self.playlist)
        )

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
        if self.awaiting_selection:
            return "Choose a song number before using the playback controls."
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
        if self.awaiting_selection:
            return "Choose a song number before using the playback controls."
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
            return "Install mpv with `pkg install mpv` to enable online music controls in Termux."
        try:
            self.playback_backend.pause()
            return "Music paused."
        except Exception as error:
            return f"Could not pause music: {error}"

    def resume(self) -> str:
        if self._legacy_local_mode:
            return self.local_player.resume()
        if self.playback_backend is None:
            return "Install mpv with `pkg install mpv` to enable online music controls in Termux."
        try:
            self.playback_backend.resume()
            return "Music resumed."
        except Exception as error:
            return f"Could not resume music: {error}"

    def stop(self) -> str:
        if self._legacy_local_mode:
            return self.local_player.stop()
        if self.playback_backend is None:
            return "Install mpv with `pkg install mpv` to enable online music controls in Termux."
        try:
            self.playback_backend.stop()
            return "Music stopped."
        except Exception as error:
            return f"Could not stop music: {error}"

    def toggle_loop(self) -> str:
        if self._legacy_local_mode:
            return "Single-track loop is not supported by the Termux:API local-file controller."
        if not self.playlist or self.awaiting_selection or self.index < 0:
            return "Play a song first, then toggle single-track loop."
        method = getattr(self.playback_backend, "toggle_loop", None) if self.playback_backend else None
        if not callable(method):
            return "Single-track loop is available during online playback in the JARVIS app or MPV."
        try:
            enabled = bool(method())
            return "Single-track loop enabled." if enabled else "Single-track loop disabled."
        except Exception as error:
            return f"Could not change loop mode: {error}"

    def download_current(self) -> str:
        if self.awaiting_selection or not self.playlist or not (0 <= self.index < len(self.playlist)):
            return "Choose and start a song before requesting a download."
        track = self.playlist[self.index]
        download_url = _safe_https_url(track.download_url)
        host = urlsplit(download_url).hostname.casefold() if download_url else ""
        if track.source.casefold() != "jamendo" or not track.download_allowed or not (host == "jamendo.com" or host.endswith(".jamendo.com")):
            return "This track is not marked as downloadable by its provider; no audio was saved."
        method = getattr(self.playback_backend, "download", None) if self.playback_backend else None
        if not callable(method):
            return "A permitted download is available, but this playback backend does not support saving files."
        try:
            return str(method(track))
        except Exception as error:
            return f"The track could not be downloaded: {error}"

    def handle(self, text: str) -> tuple[bool, str]:
        value = text.strip()
        lowered = value.casefold()
        if self.awaiting_selection:
            match = re.fullmatch(r"(?:option\s+|#)?(\d{1,2})", lowered)
            if match:
                return True, self.select_track(int(match.group(1)))
        if lowered in {":options", "options", "show options", "show song options"}:
            return True, self.options()
        if lowered in {":loop", "loop", "loop music", "toggle loop"}:
            return True, self.toggle_loop()
        if lowered in {":download", "download", "download song", "download current song"}:
            return True, self.download_current()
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
