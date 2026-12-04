"""Types shared by the movie and TV planners."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from media_renamer import names
from media_renamer.media_info import (
    DEFAULT_TAGS,
    InfoReader,
    build_label,
    read_info_from_name,
)
from media_renamer.tmdb import Kind, LookupFailed, Match

Finder = Callable[[Kind, names.Guess], Match]


@dataclass(frozen=True)
class Naming:
    # "keep" leaves filenames alone, "info" adds details, "clean" drops them.
    files: str = "keep"
    tags: tuple[str, ...] = DEFAULT_TAGS
    read_info: InfoReader = read_info_from_name


def build_video_stem(
    video: Path,
    name: str,
    naming: Naming,
    edition: str | None = None,
) -> str:
    label = ""
    if naming.files == "info":
        label = build_label(naming.read_info(video), naming.tags)
    details = " ".join(part for part in (edition, label) if part)
    if not details:
        return name
    return f"{name} - {details}"


@dataclass(frozen=True)
class Move:
    source: Path
    target: Path


@dataclass
class Plan:
    """Collect what would be renamed and skipped, before touching any file.

    This lets the user preview the changes and confirm them first.
    """

    moves: list[Move] = field(default_factory=list)
    skipped: list[tuple[Path, str]] = field(default_factory=list)

    def move(self, source: Path, target: Path) -> None:
        if str(source) != str(target):
            self.moves.append(Move(source, target))

    def skip(self, path: Path, reason: str) -> None:
        self.skipped.append((path, reason))


def is_downloading(path: Path) -> bool:
    files = path.rglob("*") if path.is_dir() else [path]
    found_suffixes = {file.suffix.lower() for file in files}
    return bool(found_suffixes & names.PARTIAL_SUFFIXES)


def find_ready_entries(root: Path, plan: Plan) -> list[Path]:
    """List the library's folders and videos that are ready to rename.

    Example:
        .cache, notes.txt, Dune.mkv, Harbor (still downloading)
        -> Dune.mkv
        -> Harbor is added to plan.skipped
    """
    ready = []
    for path in sorted(root.iterdir()):
        is_media = path.is_dir() or path.suffix.lower() in names.VIDEO_SUFFIXES
        if path.name.startswith(".") or not is_media:
            continue
        if is_downloading(path):
            plan.skip(path, "still downloading")
            continue
        ready.append(path)
    return ready


def build_proper_name(path: Path, kind: Kind, find: Finder) -> str:
    """Return "Title (Year)", looking it up only if not already in that shape.

    Example:
        Station.Nine.2049.2017.1080p.mkv, "movie"
        -> Station Nine 2049 (2017)
    """
    name = path.name if path.is_dir() else path.stem
    if names.FORMATTED.match(name):
        return name
    wanted = names.guess_title_and_year(name)
    if not wanted.title:
        raise LookupFailed("could not read a title from the name")
    match = find(kind, wanted)
    return f"{names.remove_illegal_characters(match.title)} ({match.year})"
