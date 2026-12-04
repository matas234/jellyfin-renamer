from pathlib import Path

from media_renamer import names
from media_renamer.plan import Naming
from media_renamer.tmdb import Kind, Match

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
