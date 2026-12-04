"""Record applied renames so the latest ones can be reversed."""

import json
import time
from dataclasses import dataclass
from pathlib import Path

from media_renamer.apply import apply
from media_renamer.cache import find_cache_path
from media_renamer.plan import Move


@dataclass(frozen=True)
class Record:
    """One library's renames from one run, in the order they were made."""

    path: Path
    root: Path
    moves: list[Move]


def find_history_folder() -> Path:
    return find_cache_path().parent / "history"


def new_record(folder: Path, root: Path, moves: list[Move]) -> Record:
    # Nanosecond names sort from oldest to newest and never collide in practice.
    return Record(folder / f"{time.time_ns()}.json", root, moves)


def save_record(record: Record) -> None:
    moves = [[str(move.source), str(move.target)] for move in record.moves]
    record.path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps({"root": str(record.root), "moves": moves})
    record.path.write_text(text, encoding="utf-8")


def load_latest_record(folder: Path) -> Record | None:
    paths = sorted(folder.glob("*.json"))
    if not paths:
        return None
    data = json.loads(paths[-1].read_text(encoding="utf-8"))
    moves = [Move(Path(source), Path(target)) for source, target in data["moves"]]
    return Record(paths[-1], Path(data["root"]), moves)


def reverse_moves(moves: list[Move]) -> list[Move]:
    # Last first: a renamed folder must go back before the files inside it.
    return [Move(move.target, move.source) for move in reversed(moves)]


GONE = "no longer there, dropped from the undo record"
Failure = tuple[Move, str]


def _is_blocked(move: Move, failed: list[Failure]) -> bool:
    # A folder that could not go back hides the files recorded inside it.
    return any(move.source.is_relative_to(other.target) for other, _ in failed)


def _run_reversed(
    moves: list[Move],
    root: Path,
) -> tuple[list[Failure], list[Failure]]:
    """Return the moves worth retrying, then the ones whose file is gone."""
    retry: list[Failure] = []
    gone: list[Failure] = []
    for move in reverse_moves(moves):
        if move.source.exists():
            retry += apply([move], root)
        elif _is_blocked(move, retry):
            retry.append((move, "its folder could not be restored"))
        # A run stopped halfway records moves that never happened.
        elif not move.target.exists():
            gone.append((move, GONE))
    return retry, gone


def undo(record: Record) -> list[Failure]:
    """Reverse a record, keeping only what can be tried again."""
    # An unplugged drive must not look like a library full of deleted files.
    if not record.root.is_dir():
        reason = "library folder not found"
        return [(move, reason) for move in reverse_moves(record.moves)]
    retry, gone = _run_reversed(record.moves, record.root)
    if gone:
        # Kept aside in case the files were only moved; --undo ignores it.
        backup = record.path.with_suffix(".incomplete")
        backup.write_bytes(record.path.read_bytes())
    if not retry:
        record.path.unlink()
        return gone
    left = [Move(move.target, move.source) for move, _ in reversed(retry)]
    save_record(Record(record.path, record.root, left))
    return retry + gone
