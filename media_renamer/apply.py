"""Carry out planned moves without ever overwriting a file."""

from contextlib import suppress
from pathlib import Path

from media_renamer.plan import Move


def _is_taken(move: Move) -> bool:
    # Windows treats a case-only rename as the same, existing file.
    target = move.target
    return target.exists() and not target.samefile(move.source)


def _remove_empty(folder: Path, root: Path) -> None:
    while folder != root and folder.is_relative_to(root):
        with suppress(OSError):
            folder.rmdir()
        folder = folder.parent


def apply(moves: list[Move], root: Path) -> list[tuple[Move, str]]:
    """Run the moves in order and return the ones that failed."""
    failed = []
    for move in moves:
        try:
            if _is_taken(move):
                failed.append((move, "target already exists"))
                continue
            move.target.parent.mkdir(parents=True, exist_ok=True)
            move.source.rename(move.target)
        except OSError as error:
            failed.append((move, str(error)))
            continue
        _remove_empty(move.source.parent, root)
    return failed
