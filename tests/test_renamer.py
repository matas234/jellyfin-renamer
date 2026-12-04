from pathlib import Path

import pytest

from media_renamer import names
from media_renamer.apply import apply
from media_renamer.media_info import MediaInfo, read_info_from_name
from media_renamer.movies import plan_movies
from media_renamer.plan import Naming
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
        "Show (2020)/Season 01/Show S01E01 - [720p x264].mkv",
        "Show (2020)/Season 01/Show S01E01 - [720p x264].srt",
    ]
