import threading
from pathlib import Path

import pytest
from helpers import finder, make

from media_renamer import media_info, names
from media_renamer.media_info import (
    MediaInfo,
    read_info_from_name,
    read_info_with_ffprobe,
)
from media_renamer.plan import Naming
from media_renamer.reading import plan_with_parallel_reads
from media_renamer.shows import plan_shows
from media_renamer.tmdb import Kind, Match


@pytest.mark.parametrize(
    (
        "stem",
        "info",
    ),
    [
        (
            "Quarry 1979 REPACK 1080p BluRay x265-GRP",
            MediaInfo("1080p", "x265", None),
        ),
        (
            "Quarry.2160p.HEVC.DTS-HD.MA.TrueHD.7.1.Atmos-GRP",
            MediaInfo("2160p", "HEVC", "DTS-HD MA"),
        ),
        (
            "Quarry 2160p TrueHD Atmos 7.1 x265",
            MediaInfo("2160p", "x265", "TrueHD Atmos 7.1"),
        ),
        (
            "Quarry 1080p DDP 5 1 H 265",
            MediaInfo("1080p", "H.265", "DDP 5.1"),
        ),
        (
            "Quarry",
            MediaInfo(),
        ),
    ],
)
def test_info_from_name(
    stem: str,
    info: MediaInfo,
) -> None:
    assert read_info_from_name(Path(f"{stem}.mkv")) == info


def audio_track(codec: str, language: str, title: str = "") -> dict[str, object]:
    return {
        "codec_type": "audio",
        "codec_name": codec,
        "channels": 6,
        "tags": {"language": language, "title": title},
    }


def test_ffprobe_lists_tracks_and_languages(monkeypatch: pytest.MonkeyPatch) -> None:
    streams = [
        audio_track("eac3", "eng"),
        audio_track("eac3", "fre"),
        audio_track("ac3", "und"),
        audio_track("aac", "ger", "Director Commentary"),
    ]
    monkeypatch.setattr(media_info, "_run_ffprobe", lambda path: streams)
    found = read_info_with_ffprobe(Path("Quarry.mkv"))
    assert found.audio == "EAC3 5.1 + AC3 5.1"
    assert found.language == "ENG FRE"


def test_label_brackets_each_tag_in_the_given_order() -> None:
    info = MediaInfo("1080p", None, "AC3 5.1", "ENG")
    tags = ("language", "video", "resolution")
    assert media_info.build_label(info, tags) == "[ENG][1080p]"


def test_videos_are_read_at_the_same_time(tmp_path: Path) -> None:
    make(tmp_path, "Show/S01/Show S01E01.mkv", "Show/S01/Show S01E02.mkv")
    make(tmp_path, "Show/S01/Show S01E01.srt")
    # Each read waits for the other, so reading one at a time would time out.
    both_started = threading.Barrier(2, timeout=5)
    reads = []

    def read(video: Path) -> MediaInfo:
        reads.append(video)
        both_started.wait()
        return MediaInfo("720p")

    naming = Naming("info", ("resolution",), read)
    plan = plan_with_parallel_reads(plan_shows, tmp_path, finder("Show", 2020), naming)
    assert len(reads) == 2
    assert sorted(move.target.name for move in plan.moves) == [
        "Show S01E01 - [720p].mkv",
        "Show S01E01 - [720p].srt",
        "Show S01E02 - [720p].mkv",
    ]


def test_a_failed_read_skips_only_that_video(tmp_path: Path) -> None:
    make(tmp_path, "Show S01E01.mkv", "Show S01E02.mkv")
    lookups = []

    def find(kind: Kind, wanted: names.Guess) -> Match:
        lookups.append(wanted)
        return Match("Show", 2020, "Show", 1)

    def read(video: Path) -> MediaInfo:
        if video.stem.endswith("E02"):
            raise OSError("unreadable")
        return MediaInfo("720p")

    naming = Naming("info", ("resolution",), read)
    plan = plan_with_parallel_reads(plan_shows, tmp_path, find, naming)
    assert [move.source.name for move in plan.moves] == ["Show S01E01.mkv"]
    assert [reason for _, reason in plan.skipped] == ["unreadable"]
    assert len(lookups) == 1
