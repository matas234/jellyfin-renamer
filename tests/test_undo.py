from pathlib import Path

import pytest
from helpers import CLEAN, finder, make, tree

from media_renamer.apply import apply
from media_renamer.cli import main
from media_renamer.history import (
    Record,
    load_latest_record,
    new_record,
    save_record,
    undo,
)
from media_renamer.movies import plan_movies
from media_renamer.plan import Plan
from media_renamer.shows import plan_shows


def load_record(history: Path) -> Record:
    record = load_latest_record(history)
    assert record is not None
    return record


def rename_with_record(library: Path, plan: Plan) -> Path:
    history = library.parent / "history"
    save_record(new_record(history, library, plan.moves))
    assert apply(plan.moves, library) == []
    return history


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
    assert undo(load_record(tmp_path / "history")) == []
    assert tree(library) == before
    assert load_latest_record(tmp_path / "history") is None


def test_undo_restores_a_renamed_movie_folder(tmp_path: Path) -> None:
    library = tmp_path / "library"
    make(library, "Quarry 1979 1080p/a.mkv", "Quarry 1979 1080p/a.srt")
    before = tree(library)
    plan = plan_movies(library, finder("Quarry", 1979), CLEAN)
    save_record(new_record(tmp_path / "history", library, plan.moves))
    assert apply(plan.moves, library) == []
    assert undo(load_record(tmp_path / "history")) == []
    assert tree(library) == before


def test_undo_never_overwrites_and_can_be_retried(tmp_path: Path) -> None:
    library = tmp_path / "library"
    make(library, "Quarry.1979.mkv")
    plan = plan_movies(library, finder("Quarry", 1979), CLEAN)
    save_record(new_record(tmp_path / "history", library, plan.moves))
    apply(plan.moves, library)
    make(library, "Quarry.1979.mkv")
    assert len(undo(load_record(tmp_path / "history"))) == 1
    (library / "Quarry.1979.mkv").unlink()
    assert undo(load_record(tmp_path / "history")) == []
    assert tree(library) == ["Quarry.1979.mkv"]


def test_undo_command_needs_no_key(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert main(["--undo"]) == 0
    assert "nothing to undo" in capsys.readouterr().out


def test_undo_drops_a_deleted_file_and_makes_no_folder(tmp_path: Path) -> None:
    library = tmp_path / "library"
    make(library, "Show S01E01.720p.mkv", "Other/Show S01E02 720p.mkv")
    plan = plan_shows(library, finder("Show", 2020), CLEAN)
    history = rename_with_record(library, plan)
    (library / "Show (2020)" / "Season 01" / "Show S01E02.mkv").unlink()
    failed = undo(load_record(history))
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
    assert len(undo(load_record(history))) == 2
    assert len(load_record(history).moves) == 2
    (library / "Quarry 1979 1080p" / "new.txt").unlink()
    (library / "Quarry 1979 1080p").rmdir()
    assert undo(load_record(history)) == []
    assert tree(library) == ["Quarry 1979 1080p/a.mkv"]


def test_undo_keeps_the_record_if_the_library_is_missing(tmp_path: Path) -> None:
    library = tmp_path / "library"
    make(library, "Quarry.1979.mkv")
    plan = plan_movies(library, finder("Quarry", 1979), CLEAN)
    history = rename_with_record(library, plan)
    library.rename(tmp_path / "unplugged")
    assert len(undo(load_record(history))) == 1
    assert load_latest_record(history) is not None
