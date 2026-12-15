"""Online music discovery using official, stream-capable catalog APIs.

The catalog returns playback URLs only. JARVIS never downloads or stores track audio.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Iterable
from urllib.parse import quote, urlsplit

import requests


@dataclass(frozen=True)
class MusicTrack:
    track_id: str
    title: str
    artist: str
    stream_url: str
    source: str
    permalink: str = ""
    artwork_url: str = ""
    duration_seconds: int = 0
    license_url: str = ""
    download_url: str = ""
    download_allowed: bool = False

    @property
    def display_name(self) -> str:
        return f"{self.title} — {self.artist}" if self.artist else self.title


def _safe_https_url(value: object) -> str:
    url = str(value or "").strip()
    try:
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return ""
        if parsed.port not in (None, 443):
            return ""
    except (TypeError, ValueError):
        return ""
    return url


def _duration(value: object) -> int:
    try:
        return max(0, int(float(value or 0)))
    except (TypeError, ValueError, OverflowError):
        return 0


class AudiusProvider:
    """Audius read-only search and stream provider (no key needed for basic reads)."""

    name = "Audius"
    API_BASE = "https://api.audius.co/v1"

    def __init__(self, session=None, timeout: float = 12, limit: int = 20):
        if timeout <= 0 or limit <= 0:
            raise ValueError("timeout and limit must be positive")
        self.session = session or requests.Session()
        self.timeout = timeout
        self.limit = min(int(limit), 50)

    def _request(self, endpoint: str, params: dict) -> list[dict]:
        query_params = {"app_name": "JARVIS", **params}
        response = self.session.get(
            f"{self.API_BASE}/{endpoint.lstrip('/')}",
            params=query_params,
            headers={"Accept": "application/json", "User-Agent": "JARVIS/7.0.3 music player"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
            raise RuntimeError("Audius returned an unexpected response")
        return [item for item in payload["data"] if isinstance(item, dict)]

    def _track(self, item: dict) -> MusicTrack | None:
        track_id = str(item.get("id") or "").strip()
        if not track_id or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", track_id):
            return None
        title = str(item.get("title") or "").strip()
        user = item.get("user") or {}
        artist = str(user.get("name") or item.get("artist_name") or "").strip() if isinstance(user, dict) else str(item.get("artist_name") or "").strip()
        if not title:
            return None
        artwork = item.get("artwork") or {}
        artwork_url = ""
        if isinstance(artwork, dict):
            artwork_url = _safe_https_url(artwork.get("480x480") or artwork.get("150x150") or artwork.get("1000x1000"))
        stream_url = f"{self.API_BASE}/tracks/{quote(track_id, safe='')}/stream?app_name=JARVIS"
        return MusicTrack(
            track_id=track_id,
            title=title,
            artist=artist,
            stream_url=stream_url,
            source=self.name,
            permalink=_safe_https_url(item.get("permalink")),
            artwork_url=artwork_url,
            duration_seconds=_duration(item.get("duration")),
        )

    def search(self, query: str) -> list[MusicTrack]:
        if not isinstance(query, str) or not query.strip():
            return []
        items = self._request("tracks/search", {"query": query.strip(), "limit": self.limit, "sort_method": "relevant"})
        return [track for item in items if (track := self._track(item)) is not None]

    def trending(self) -> list[MusicTrack]:
        items = self._request("tracks/trending", {"limit": self.limit})
        return [track for item in items if (track := self._track(item)) is not None]


class JamendoProvider:
    """Jamendo stream catalog; requires the app owner's own developer client ID."""

    name = "Jamendo"
    API_URL = "https://api.jamendo.com/v3.0/tracks/"

    def __init__(self, client_id: str | None = None, session=None, timeout: float = 12, limit: int = 20):
        self.client_id = (client_id or os.environ.get("JARVIS_JAMENDO_CLIENT_ID", "")).strip()
        if timeout <= 0 or limit <= 0:
            raise ValueError("timeout and limit must be positive")
        self.session = session or requests.Session()
        self.timeout = timeout
        self.limit = min(int(limit), 50)

    def search(self, query: str) -> list[MusicTrack]:
        if not self.client_id or not isinstance(query, str) or not query.strip():
            return []
        response = self.session.get(
            self.API_URL,
            params={
                "client_id": self.client_id,
                "format": "json",
                "search": query.strip(),
                "limit": self.limit,
                "audioformat": "mp32",
                "include": "licenses",
                "type": "single albumtrack",
            },
            headers={"Accept": "application/json", "User-Agent": "JARVIS/7.0.3 music player"},
            timeout=self.timeout,
        )
        response.raise_for_status()
        payload = response.json()
        results = payload.get("results", []) if isinstance(payload, dict) else []
        if not isinstance(results, list):
            raise RuntimeError("Jamendo returned an unexpected response")
        tracks = []
        for item in results:
            if not isinstance(item, dict):
                continue
            stream_url = _safe_https_url(item.get("audio"))
            track_id = str(item.get("id") or "").strip()
            title = str(item.get("name") or "").strip()
            if not stream_url or not track_id or not title:
                continue
            tracks.append(MusicTrack(
                track_id=track_id,
                title=title,
                artist=str(item.get("artist_name") or "").strip(),
                stream_url=stream_url,
                source=self.name,
                permalink=_safe_https_url(item.get("shorturl")),
                artwork_url=_safe_https_url(item.get("image")),
                duration_seconds=_duration(item.get("duration")),
                license_url=_safe_https_url(item.get("license_ccurl")),
                download_url=_safe_https_url(item.get("audiodownload")),
                download_allowed=str(item.get("audiodownload_allowed", "")).strip().casefold()
                    in {"1", "true", "yes"},
            ))
        return tracks


class OnlineMusicCatalog:
    """Aggregates stream-capable catalogs, tolerating one provider being offline."""

    def __init__(self, providers: Iterable[object] | None = None):
        if providers is None:
            providers = [AudiusProvider()]
            jamendo = JamendoProvider()
            if jamendo.client_id:
                providers = [*providers, jamendo]
        self.providers = list(providers)
        self.last_errors: list[str] = []

    @staticmethod
    def _rank(track: MusicTrack, query: str) -> tuple[int, int, str]:
        folded_query = re.sub(r"[^a-z0-9]+", " ", query.casefold()).strip()
        folded_title = re.sub(r"[^a-z0-9]+", " ", track.title.casefold()).strip()
        folded_artist = re.sub(r"[^a-z0-9]+", " ", track.artist.casefold()).strip()
        if not folded_query:
            return (0, -track.duration_seconds, track.title.casefold())
        if folded_title == folded_query:
            exact = 3
        elif folded_query in folded_title or folded_title in folded_query:
            exact = 2
        elif folded_query in f"{folded_title} {folded_artist}":
            exact = 1
        else:
            exact = 0
        return (exact, -track.duration_seconds, track.title.casefold())

    def search(self, query: str, limit: int = 20) -> list[MusicTrack]:
        self.last_errors = []
        collected: list[MusicTrack] = []
        seen: set[tuple[str, str]] = set()
        for provider in self.providers:
            try:
                results = provider.search(query)
            except Exception as error:
                self.last_errors.append(f"{getattr(provider, 'name', 'Music source')}: {error}")
                continue
            for track in results:
                key = (track.source.casefold(), track.track_id)
                if key not in seen:
                    seen.add(key)
                    collected.append(track)
        query_tokens = set(re.sub(r"[^a-z0-9]+", " ", query.casefold()).split())
        if query_tokens:
            collected = [
                item for item in collected
                if query_tokens.intersection(
                    set(re.sub(r"[^a-z0-9]+", " ", f"{item.title} {item.artist}".casefold()).split())
                )
            ]
        collected.sort(key=lambda item: self._rank(item, query), reverse=True)
        return collected[:max(1, int(limit))]

    def trending(self, limit: int = 20) -> list[MusicTrack]:
        self.last_errors = []
        collected: list[MusicTrack] = []
        for provider in self.providers:
            method = getattr(provider, "trending", None)
            if not callable(method):
                continue
            try:
                collected.extend(method())
            except Exception as error:
                self.last_errors.append(f"{getattr(provider, 'name', 'Music source')}: {error}")
        return collected[:max(1, int(limit))]
