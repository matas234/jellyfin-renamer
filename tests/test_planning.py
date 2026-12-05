from pathlib import Path

from helpers import CLEAN, finder, make, tree

from media_renamer.apply import apply
from media_renamer.movies import plan_movies
from media_renamer.plan import Naming
from media_renamer.shows import plan_shows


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


def test_outdated_movie_label_is_rebuilt(tmp_path: Path) -> None:
    folder = "Quarry (1979)"
    make(tmp_path, f"{folder}/Quarry (1979) - [1080p][ENG].mkv")
    naming = Naming("info", ("resolution",))
    plan = plan_movies(tmp_path, finder("Quarry", 1979), naming)
    assert apply(plan.moves, tmp_path) == []
    assert tree(tmp_path) == [f"{folder}/Quarry (1979) - [1080p].mkv"]


def test_movie_bonus_folders_are_renamed(tmp_path: Path) -> None:
    folder = "Quarry 1979 1080p"
    make(tmp_path, f"{folder}/a.mkv", f"{folder}/Quarry.EXTRAS-Grp/Chat.mkv")
    make(tmp_path, f"{folder}/Quarry.Featurette-Grp/Set.mkv")
    plan = plan_movies(tmp_path, finder("Quarry", 1979), Naming())
    assert apply(plan.moves, tmp_path) == []
    assert tree(tmp_path) == [
        "Quarry (1979)/a.mkv",
        "Quarry (1979)/extras/Chat.mkv",
        "Quarry (1979)/featurettes/Set.mkv",
    ]


def test_clashing_bonus_folders_are_skipped(tmp_path: Path) -> None:
    folder = "Quarry (1979)"
    make(tmp_path, f"{folder}/Extras One/a.mkv", f"{folder}/Extras Two/b.mkv")
    plan = plan_movies(tmp_path, finder("Quarry", 1979), Naming())
    assert plan.moves == []
    assert len(plan.skipped) == 2
