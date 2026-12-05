import re
from pathlib import Path

import pytest
from helpers import CLEAN, finder, make

from media_renamer.movies import plan_movies
from media_renamer.plan import Naming, Plan
from media_renamer.preview import build_summary, build_tree, draw_tree
from media_renamer.progress import build_progress_line, report_progress
from media_renamer.shows import plan_shows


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


@pytest.mark.parametrize(
    ("naming", "file_lines"),
    [
        (CLEAN, ["`-- quarry.1979.mkv", "           ---> Quarry (1979).mkv"]),
        (Naming(), ["`-- quarry.1979.mkv"]),
    ],
)
def test_preview_joins_a_loose_file_to_its_folder(
    tmp_path: Path,
    naming: Naming,
    file_lines: list[str],
) -> None:
    make(tmp_path, "quarry.1979.mkv")
    plan = plan_movies(tmp_path, finder("Quarry", 1979), naming)
    assert draw(plan, tmp_path).splitlines() == [
        "",
        "Quarry (1979)",
        "|",
        *file_lines,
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
