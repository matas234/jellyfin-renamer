import re
import threading
from pathlib import Path

import pytest

from media_renamer import media_info, names
from media_renamer.apply import apply
from media_renamer.cache import Cache
from media_renamer.cli import _repair_trailing_backslash, main
from media_renamer.history import (
    load_latest_record,
    new_record,
    save_record,
    undo,
)
from media_renamer.media_info import (
    MediaInfo,
    read_info_from_name,
    read_info_with_ffprobe,
)
from media_renamer.movies import plan_movies
from media_renamer.plan import Naming, Plan
from media_renamer.preview import build_summary, build_tree, draw_tree
from media_renamer.progress import build_progress_line, report_progress
from media_renamer.reading import plan_with_parallel_reads
from media_renamer.shows import plan_shows
from media_renamer.tmdb import Kind, LookupFailed, Match, choose_best_match

CLEAN = Naming("clean")


def make(root: Path, *files: str) -> None:
    for file in files:
        path = root / file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(file)


def tree(root: Path) -> list[str]:
    return sorted(
        f.relative_to(root).as_posix() for f in root.rglob("*") if f.is_file()
    )


def finder(title: str, year: int):
    def find(kind: Kind, wanted: names.Guess) -> Match:
        return Match(title, year, title, 1)

    return find


@pytest.mark.parametrize(
    (
        "name",
        "title",
        "year",
    ),
    [
        (
            "Copper.Harbor.1998.1080p.Remux",
            "Copper Harbor",
            1998,
        ),
        (
            "Station.Nine.2049.2017.PROPER.2160p",
            "Station Nine 2049",
            2017,
        ),
        (
            "Glass Orchard (2024) Extended Cut",
            "Glass Orchard",
            2024,
        ),
        (
            "Night Shift 2003",
            "Night Shift",
            2003,
        ),
        (
            "The Paper Fox (2024) S01",
            "The Paper Fox",
            2024,
        ),
        (
            "IRON LANTERN S03E04 VOSTFR 1080p",
            "IRON LANTERN",
            None,
        ),
        (
            "Marble Race the Animation S01 (BD 1080p)",
            "Marble Race the Animation",
            None,
        ),
        (
            "1917",
            "1917",
            None,
        ),
    ],
)
def test_guess(
    name: str,
    title: str,
    year: int | None,
) -> None:
    assert names.guess_title_and_year(name) == names.Guess(title, year)


def test_choose_prefers_the_dominant_exact_title() -> None:
    famous = Match("Solstice", 2016, "Solstice", 18000)
    obscure = Match("Solstice", 1996, "Solstice", 20)
    assert choose_best_match(names.Guess("Solstice", None), [obscure, famous]) == famous


def test_choose_refuses_a_close_call() -> None:
    matches = [Match("Ember", 2007, "", 300), Match("Ember", 2024, "", 100)]
    with pytest.raises(LookupFailed):
        choose_best_match(names.Guess("Ember", None), matches)


def test_movie_loose_file_and_subtitle(tmp_path: Path) -> None:
    make(tmp_path, "Harbor.2026.2160p.mkv", "Meridian (2012)/Meridian.GRP-en.srt")
    make(tmp_path, "Meridian (2012)/Meridian.1080p.mkv")
    plan = plan_movies(tmp_path, finder("Harbor", 2026), CLEAN)
    assert apply(plan.moves, tmp_path) == []
    assert tree(tmp_path) == [
        "Harbor (2026)/Harbor (2026).mkv",
        "Meridian (2012)/Meridian (2012).en.srt",
        "Meridian (2012)/Meridian (2012).mkv",
    ]


def test_movie_folder_keeps_extras_and_edition(tmp_path: Path) -> None:
    folder = "Quarry 1979 Extended Cut 1080p"
    make(tmp_path, f"{folder}/a.mkv", f"{folder}/Featurettes/Trailer.mkv")
    plan = plan_movies(tmp_path, finder("Quarry", 1979), CLEAN)
    assert apply(plan.moves, tmp_path) == []
    assert tree(tmp_path) == [
        "Quarry (1979)/Featurettes/Trailer.mkv",
        "Quarry (1979)/Quarry (1979) - Extended Cut.mkv",
    ]


def test_show_seasons_specials_and_extras(tmp_path: Path) -> None:
    make(
        tmp_path,
        "Night Shift 2003/S01/Night Shift 2003 S01E01 Pilot 1080p.mkv",
        "Night Shift 2003/Specials/Night Shift - S00E01 - Bonus.mkv",
        "Night Shift 2003/Featurettes/Chat.mkv",
        "night.shift.s02e3.mkv",
    )
    plan = plan_shows(tmp_path, finder("Night Shift", 2003), CLEAN)
    assert apply(plan.moves, tmp_path) == []
    assert tree(tmp_path) == [
        "Night Shift (2003)/Featurettes/Chat.mkv",
        "Night Shift (2003)/Season 00/Night Shift - S00E01 - Bonus.mkv",
        "Night Shift (2003)/Season 01/Night Shift S01E01.mkv",
        "Night Shift (2003)/Season 02/Night Shift S02E03.mkv",
    ]


def test_formatted_library_is_untouched(tmp_path: Path) -> None:
    make(tmp_path, "Show (2020)/Season 01/Show S01E01 Pilot.mkv")
    assert plan_shows(tmp_path, finder("Other", 1), CLEAN).moves == []


def test_downloading_items_are_skipped(tmp_path: Path) -> None:
    make(tmp_path, "New.Film.2026/film.mkv.!qB")
    plan = plan_movies(tmp_path, finder("New Film", 2026), CLEAN)
    assert plan.moves == []
    assert plan.skipped[0][1] == "still downloading"


def test_apply_never_overwrites(tmp_path: Path) -> None:
    make(tmp_path, "Film.2000.mkv", "Film (2000)/Film (2000).mkv")
    plan = plan_movies(tmp_path, finder("Film", 2000), CLEAN)
    assert len(apply(plan.moves, tmp_path)) == 1
    assert (tmp_path / "Film.2000.mkv").read_text() == "Film.2000.mkv"


def test_loose_episode_loses_release_tags(tmp_path: Path) -> None:
    make(tmp_path, "Show S03E04 1080p WEB-Group.mkv")
    plan = plan_shows(tmp_path, finder("Show", 2020), CLEAN)
    assert apply(plan.moves, tmp_path) == []
    assert tree(tmp_path) == ["Show (2020)/Season 03/Show S03E04.mkv"]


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


def test_keep_mode_renames_only_folders(tmp_path: Path) -> None:
    make(tmp_path, "Quarry 1979 1080p/a.1080p.mkv", "Quarry 1979 1080p/a.srt")
    make(tmp_path, "Quarry.1979.720p.mkv")
    plan = plan_movies(tmp_path, finder("Quarry", 1979), Naming())
    apply(plan.moves, tmp_path)
    assert tree(tmp_path) == [
        "Quarry (1979)/Quarry.1979.720p.mkv",
        "Quarry (1979)/a.1080p.mkv",
        "Quarry (1979)/a.srt",
    ]


def test_info_mode_labels_movie_and_subtitle(tmp_path: Path) -> None:
    folder = "Quarry 1979"
    make(tmp_path, f"{folder}/Quarry.1080p.x265.mkv", f"{folder}/eng.srt")
    naming = Naming("info", ("resolution",))
    plan = plan_movies(tmp_path, finder("Quarry", 1979), naming)
    assert apply(plan.moves, tmp_path) == []
    assert tree(tmp_path) == [
        "Quarry (1979)/Quarry (1979) - [1080p].en.srt",
        "Quarry (1979)/Quarry (1979) - [1080p].mkv",
    ]


def test_info_mode_matches_episode_subtitle(tmp_path: Path) -> None:
    make(tmp_path, "Show/S01/Show S01E01 720p x264.mkv", "Show/S01/Show S01E01.srt")
    plan = plan_shows(tmp_path, finder("Show", 2020), Naming("info"))
    assert apply(plan.moves, tmp_path) == []
    assert tree(tmp_path) == [
        "Show (2020)/Season 01/Show S01E01 - [720p][x264].mkv",
        "Show (2020)/Season 01/Show S01E01 - [720p][x264].srt",
    ]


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


def test_progress_line_fits_the_window() -> None:
    line = build_progress_line(1, 4, "A Very Long Invented Title " * 5, 60)
    visible = re.sub(r"\x1b\[\d*m", "", line)
    assert len(visible) == 60
    assert visible.endswith("...")
    assert "1/4" in visible


def test_progress_is_silent_when_output_is_redirected(
    capsys: pytest.CaptureFixture[str],
) -> None:
    entries = [Path("Quarry.mkv")]
    assert list(report_progress(entries)) == entries
    assert capsys.readouterr().out == ""


def draw(plan, root: Path) -> str:
    return "\n".join(draw_tree(build_tree(plan, root), use_colour=False))


def test_preview_nests_show_season_and_episode(tmp_path: Path) -> None:
    make(tmp_path, "Night Shift 2003/S01/Night Shift S01E01 720p.mkv")
    make(tmp_path, "Night Shift 2003/S01/extra.mkv")
    plan = plan_shows(tmp_path, finder("Night Shift", 2003), CLEAN)
    assert draw(plan, tmp_path).splitlines() == [
        "",
        "Night Shift 2003  ---> Night Shift (2003)",
        "|",
        "`-- S01  ---> Season 01",
        "    |",
        "    |-- extra.mkv",
        "    |          skipped: no SxxEyy in the filename",
        "    |",
        "    `-- Night Shift S01E01 720p.mkv",
        "               ---> Night Shift S01E01.mkv",
    ]
    assert build_summary(plan) == "1 file and 0 folders to rename, 1 skipped"


def test_preview_shows_files_under_the_renamed_movie_folder(tmp_path: Path) -> None:
    make(tmp_path, "Quarry 1979 1080p/a.mkv")
    plan = plan_movies(tmp_path, finder("Quarry", 1979), CLEAN)
    assert draw(plan, tmp_path).splitlines() == [
        "",
        "Quarry 1979 1080p  ---> Quarry (1979)",
        "|",
        "`-- a.mkv",
        "           ---> Quarry (1979).mkv",
    ]


def test_preview_draws_any_depth_and_merged_folders(tmp_path: Path) -> None:
    plan = Plan()
    for number in (1, 2):
        old = tmp_path / f"old{number}" / "two" / "three" / f"{number}.mkv"
        plan.move(old, tmp_path / "new" / "two" / "three" / f"{number}.mkv")
    assert draw(plan, tmp_path).splitlines() == [
        "",
        "old1, old2  ---> new",
        "|",
        "`-- two",
        "    |",
        "    `-- three",
        "        |",
        "        |-- 1.mkv",
        "        |",
        "        `-- 2.mkv",
    ]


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


def test_undo_restores_a_nested_show(tmp_path: Path) -> None:
    library = tmp_path / "library"
    make(
        library,
        "Night Shift 2003/S01/Night Shift S01E01 720p.mkv",
        "Night Shift 2003/Featurettes/Chat.mkv",
        "night.shift.s02e03.mkv",
    )
    before = tree(library)
    plan = plan_shows(library, finder("Night Shift", 2003), CLEAN)
    save_record(new_record(tmp_path / "history", library, plan.moves))
    assert apply(plan.moves, library) == []
    assert undo(load_latest_record(tmp_path / "history")) == []
    assert tree(library) == before
    assert load_latest_record(tmp_path / "history") is None


def test_undo_restores_a_renamed_movie_folder(tmp_path: Path) -> None:
    library = tmp_path / "library"
    make(library, "Quarry 1979 1080p/a.mkv", "Quarry 1979 1080p/a.srt")
    before = tree(library)
    plan = plan_movies(library, finder("Quarry", 1979), CLEAN)
    save_record(new_record(tmp_path / "history", library, plan.moves))
    assert apply(plan.moves, library) == []
    assert undo(load_latest_record(tmp_path / "history")) == []
    assert tree(library) == before


def test_undo_never_overwrites_and_can_be_retried(tmp_path: Path) -> None:
    library = tmp_path / "library"
    make(library, "Quarry.1979.mkv")
    plan = plan_movies(library, finder("Quarry", 1979), CLEAN)
    save_record(new_record(tmp_path / "history", library, plan.moves))
    apply(plan.moves, library)
    make(library, "Quarry.1979.mkv")
    assert len(undo(load_latest_record(tmp_path / "history"))) == 1
    (library / "Quarry.1979.mkv").unlink()
    assert undo(load_latest_record(tmp_path / "history")) == []
    assert tree(library) == ["Quarry.1979.mkv"]


def test_undo_command_needs_no_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert main(["--undo"]) == 0
    assert "nothing to undo" in capsys.readouterr().out


def rename_with_record(library: Path, plan: Plan) -> Path:
    history = library.parent / "history"
    save_record(new_record(history, library, plan.moves))
    assert apply(plan.moves, library) == []
    return history


def test_undo_drops_a_deleted_file_and_makes_no_folder(tmp_path: Path) -> None:
    library = tmp_path / "library"
    make(library, "Show S01E01.720p.mkv", "Other/Show S01E02 720p.mkv")
    plan = plan_shows(library, finder("Show", 2020), CLEAN)
    history = rename_with_record(library, plan)
    (library / "Show (2020)" / "Season 01" / "Show S01E02.mkv").unlink()
    failed = undo(load_latest_record(history))
    assert [move.target.name for move, _ in failed] == ["Show S01E02 720p.mkv"]
    assert not (library / "Other").exists()
    assert load_latest_record(history) is None
    assert len(list(history.glob("*.incomplete"))) == 1


def test_undo_keeps_files_inside_a_blocked_folder(tmp_path: Path) -> None:
    library = tmp_path / "library"
    make(library, "Quarry 1979 1080p/a.mkv")
    plan = plan_movies(library, finder("Quarry", 1979), CLEAN)
    history = rename_with_record(library, plan)
    make(library, "Quarry 1979 1080p/new.txt")
    assert len(undo(load_latest_record(history))) == 2
    assert len(load_latest_record(history).moves) == 2
    (library / "Quarry 1979 1080p" / "new.txt").unlink()
    (library / "Quarry 1979 1080p").rmdir()
    assert undo(load_latest_record(history)) == []
    assert tree(library) == ["Quarry 1979 1080p/a.mkv"]


def test_undo_keeps_the_record_if_the_library_is_missing(tmp_path: Path) -> None:
    library = tmp_path / "library"
    make(library, "Quarry.1979.mkv")
    plan = plan_movies(library, finder("Quarry", 1979), CLEAN)
    history = rename_with_record(library, plan)
    library.rename(tmp_path / "unplugged")
    assert len(undo(load_latest_record(history))) == 1
    assert load_latest_record(history) is not None
