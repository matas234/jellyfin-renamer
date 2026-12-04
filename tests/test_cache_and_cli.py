from pathlib import Path

import pytest
from helpers import finder

from media_renamer import names
from media_renamer.cache import Cache
from media_renamer.cli import _repair_trailing_backslash
from media_renamer.media_info import MediaInfo
from media_renamer.tmdb import Kind, LookupFailed, Match


def test_cache_remembers_matches_between_runs(tmp_path: Path) -> None:
    path = tmp_path / "deeper" / "cache.json"
    wanted = names.Guess("Quarry", 1979)
    first = Cache(path)
    first.wrap_finder(finder("Quarry", 1979))("movie", wanted)
    first.save()

    def fail(kind: Kind, wanted: names.Guess) -> Match:
        raise LookupFailed("should not be asked")

    again = Cache(path).wrap_finder(fail)
    assert again("movie", wanted).year == 1979
    with pytest.raises(LookupFailed):
        again("tv", wanted)


def test_cache_rereads_a_changed_video(tmp_path: Path) -> None:
    video = tmp_path / "Quarry.mkv"
    video.write_text("one")
    reads = []

    def read(path: Path) -> MediaInfo:
        reads.append(path)
        return MediaInfo("1080p")

    cached = Cache(tmp_path / "cache.json").wrap_reader(read)
    assert cached(video) == cached(video) == MediaInfo("1080p")
    assert len(reads) == 1
    video.write_text("a longer file")
    cached(video)
    assert len(reads) == 2


def test_a_damaged_cache_starts_empty(tmp_path: Path) -> None:
    path = tmp_path / "cache.json"
    path.write_text("not json")
    find = Cache(path).wrap_finder(finder("Quarry", 1979))
    assert find("movie", names.Guess("Quarry", None)).title == "Quarry"


@pytest.mark.parametrize(
    (
        "received",
        "meant",
    ),
    [
        (
            ["--tv", 'D:\\TV Shows" --files info --dry-run'],
            ["--tv", "D:\\TV Shows\\", "--files", "info", "--dry-run"],
        ),
        (
            ["--movies", 'D:\\a" --tv D:\\TV', 'Shows"'],
            ["--movies", "D:\\a\\", "--tv", "D:\\TV Shows\\"],
        ),
        (
            ["--tv", 'D:"'],
            ["--tv", "D:\\"],
        ),
        (
            ["--tv", "D:\\TV Shows"],
            ["--tv", "D:\\TV Shows"],
        ),
    ],
)
def test_trailing_backslash_is_repaired(
    received: list[str],
    meant: list[str],
) -> None:
    assert _repair_trailing_backslash(received) == meant
