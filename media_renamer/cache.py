"""Remember TMDB matches and ffprobe details between runs."""

import json
import os
from dataclasses import asdict
from pathlib import Path

from media_renamer.media_info import InfoReader, MediaInfo
from media_renamer.names import Guess
from media_renamer.plan import Finder
from media_renamer.tmdb import Kind, Match

# Raise this when what gets stored, or how it is read, changes.
CACHE_VERSION = 1

EMPTY_CACHE = {
    "version": CACHE_VERSION,
    "tmdb": {},
    "ffprobe": {},
}


def find_cache_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    base = Path(local_app_data) if local_app_data else Path.home() / ".cache"
    return base / "media-renamer" / "cache.json"


def _load(path: Path) -> dict:
    try:
        data = json.loads(
            path.read_text(encoding="utf-8"),
        )
    except (OSError, ValueError):
        return EMPTY_CACHE
    if not isinstance(data, dict) or data.get("version") != CACHE_VERSION:
        return EMPTY_CACHE
    return data


class Cache:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._data = _load(path)

    def save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps(self._data),
                encoding="utf-8",
            )
        except OSError as error:
            print(f"could not save the cache: {error}")

    def wrap_finder(self, find: Finder) -> Finder:
        # A failed lookup raises before it is stored, so it is retried next run.
        def find_or_remember(kind: Kind, wanted: Guess) -> Match:
            key = f"{kind}|{wanted.title}|{wanted.year}"
            matches = self._data["tmdb"]
            if key not in matches:
                matches[key] = asdict(find(kind, wanted))
            return Match(**matches[key])

        return find_or_remember

    def wrap_reader(self, read: InfoReader) -> InfoReader:
        def read_or_remember(video: Path) -> MediaInfo:
            key = str(video.resolve())
            stat = video.stat()
            stamp = [stat.st_size, stat.st_mtime_ns]
            videos = self._data["ffprobe"]
            if videos.get(key, {}).get("stamp") != stamp:
                videos[key] = {"stamp": stamp, "info": asdict(read(video))}
            return MediaInfo(**videos[key]["info"])

        return read_or_remember
