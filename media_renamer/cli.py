"""Command line interface: preview first, rename on confirmation."""

import argparse
import os
import shutil
import sys
from getpass import getpass
from pathlib import Path

from media_renamer.apply import apply
from media_renamer.media_info import INFO_READERS, TAGS
from media_renamer.movies import plan_movies
from media_renamer.plan import Finder, Move, Naming, Plan
from media_renamer.shows import plan_shows
from media_renamer.tmdb import Tmdb

PLANNERS = {"movies": plan_movies, "tv": plan_shows}


def _parse_tags(text: str) -> tuple[str, ...]:
    tags = tuple(tag.strip().lower() for tag in text.split(","))
    unknown = [tag for tag in tags if tag not in TAGS]
    if unknown:
        raise argparse.ArgumentTypeError(f"unknown tags: {', '.join(unknown)}")
    return tags


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="media-renamer",
        description="Rename media files for Jellyfin.",
    )
    parser.add_argument(
        "--movies",
        type=Path,
        help="movie library folder",
    )
    parser.add_argument(
        "--tv",
        type=Path,
        help="TV library folder",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="only preview",
    )
    parser.add_argument(
        "--files",
        choices=("keep", "info", "clean"),
        default="keep",
        help="filenames: keep them (default), Title (Year) [details], or Title (Year)",
    )
    parser.add_argument(
        "--tags",
        type=_parse_tags,
        default=TAGS,
        help="details for --files info, in order (default: resolution,video,audio)",
    )
    parser.add_argument(
        "--info-from",
        choices=tuple(INFO_READERS),
        default="name",
        help="read details from the filename (default) or the file itself",
    )
    return parser


def _parse_and_validate_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = _build_argument_parser()
    args = parser.parse_args(argv)
    has_library = args.movies or args.tv
    if not has_library:
        parser.error("give --movies, --tv or both")
    for folder in (args.movies, args.tv):
        if folder and not folder.is_dir():
            parser.error(f"not a folder: {folder}")
    if args.info_from == "ffprobe" and not shutil.which("ffprobe"):
        parser.error("ffprobe not found: install FFmpeg or use --info-from name")
    return args


def _print_rename(move: Move, root: Path) -> None:
    old_name = move.source.relative_to(root)
    new_name = move.target.relative_to(root)
    print(f"  {old_name}")
    print(f"    -> {new_name}")


def _print_preview(plan: Plan, root: Path) -> None:
    print(f"\n== {root}")
    for move in plan.moves:
        _print_rename(move, root)
    for path, reason in plan.skipped:
        short_path = path.relative_to(root)
        print(f"  skipped {short_path}: {reason}")
    if not plan.moves:
        print("  nothing to rename")


def _user_confirms_renames(count: int, root: Path) -> bool:
    answer = input(f"\nApply {count} renames in {root}? [y/N] ")
    cleaned_answer = answer.strip().lower()
    return cleaned_answer == "y"


def _confirm_and_rename(plan: Plan, root: Path) -> int:
    if not plan.moves:
        return 0
    total = len(plan.moves)
    if not _user_confirms_renames(total, root):
        return 0
    failed = apply(plan.moves, root)
    for move, reason in failed:
        print(f"  failed {move.source}: {reason}")
    renamed = total - len(failed)
    print(f"renamed {renamed}, failed {len(failed)}")
    if failed:
        return 1
    return 0


def _read_tmdb_api_key() -> str:
    key = os.environ.get("TMDB_API_KEY")
    if not key:
        key = getpass("TMDB API key: ")
    return key.strip()


def _prevent_console_encoding_errors() -> None:
    # Titles can hold characters the Windows console cannot encode.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")


def _rename_library(
    root: Path,
    kind: str,
    find: Finder,
    naming: Naming,
    dry_run: bool,
) -> int:
    planner = PLANNERS[kind]
    full_root = root.resolve()
    plan = planner(full_root, find, naming)
    _print_preview(plan, full_root)
    if dry_run:
        return 0
    return _confirm_and_rename(plan, full_root)


def main(argv: list[str] | None = None) -> int:
    _prevent_console_encoding_errors()
    args = _parse_and_validate_arguments(argv)
    key = _read_tmdb_api_key()
    find = Tmdb(key).find
    naming = Naming(args.files, args.tags, INFO_READERS[args.info_from])
    status = 0
    for kind in PLANNERS:
        root = getattr(args, kind)
        if root:
            status |= _rename_library(root, kind, find, naming, args.dry_run)
    return status
