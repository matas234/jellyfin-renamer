"""Command line interface: preview first, rename on confirmation."""

import argparse
import io
import os
import re
import shutil
import sys
from getpass import getpass
from pathlib import Path

from media_renamer.apply import apply
from media_renamer.cache import Cache, find_cache_path
from media_renamer.history import (
    Record,
    find_history_folder,
    load_latest_record,
    new_record,
    reverse_moves,
    save_record,
    undo,
)
from media_renamer.media_info import DEFAULT_TAGS, INFO_READERS, TAGS
from media_renamer.movies import plan_movies
from media_renamer.plan import Finder, Move, Naming, Plan
from media_renamer.preview import print_preview
from media_renamer.reading import plan_with_parallel_reads
from media_renamer.shows import plan_shows
from media_renamer.tmdb import Tmdb

PLANNERS = {"movies": plan_movies, "tv": plan_shows}
EXAMPLES = r"""examples:
  python -m media_renamer --tv "D:\Media\TV Shows" --dry-run
  python -m media_renamer --movies "D:\Media\Movies" --files clean
  python -m media_renamer --undo
"""


def _parse_tags(text: str) -> tuple[str, ...]:
    tags = []
    for part in text.split(","):
        tag = part.strip().lower()
        if tag not in TAGS:
            raise argparse.ArgumentTypeError(f"unknown tag: {tag}")
        tags.append(tag)
    return tuple(tags)


def _add_library_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("libraries")
    group.add_argument(
        "--movies",
        type=Path,
        metavar="FOLDER",
        help="movie library",
    )
    group.add_argument(
        "--tv",
        type=Path,
        metavar="FOLDER",
        help="TV library",
    )


def _add_filename_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("filenames")
    group.add_argument(
        "--files",
        choices=("keep", "info", "clean"),
        default="keep",
        help="keep them (default), Title (Year) [details], or Title (Year)",
    )
    group.add_argument(
        "--tags",
        type=_parse_tags,
        default=DEFAULT_TAGS,
        help="details for info, in order: resolution,video,audio,language",
    )
    group.add_argument(
        "--info-from",
        choices=tuple(INFO_READERS),
        default="name",
        help="read details from the filename (default) or the file itself",
    )


def _add_safety_options(parser: argparse.ArgumentParser) -> None:
    group = parser.add_argument_group("safety")
    group.add_argument(
        "--dry-run",
        action="store_true",
        help="only preview",
    )
    group.add_argument(
        "--undo",
        action="store_true",
        help="reverse the latest renames (use alone or with --dry-run)",
    )


def _build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="media-renamer",
        usage="media-renamer [options]",
        description="Rename media files for Jellyfin.",
        epilog=EXAMPLES,
        # Keeps the examples on their own lines.
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    _add_library_options(parser)
    _add_filename_options(parser)
    _add_safety_options(parser)
    parser.add_argument_group("cache").add_argument(
        "--no-cache",
        action="store_true",
        help="look everything up again and save nothing",
    )
    return parser


def _repair_trailing_backslash(argv: list[str]) -> list[str]:
    r"""Undo Windows PowerShell reading a path's closing \" as a literal quote.

    Example:
        ['--tv', 'D:\TV Shows" --dry-run']
        -> ['--tv', 'D:\TV Shows\', '--dry-run']
    """
    # Windows paths cannot hold a quote, so one marks a swallowed backslash.
    if not any('"' in argument for argument in argv):
        return argv
    text = " ".join(argv).replace('"', "\\")
    repaired = []
    # No option takes two values, so everything up to the next one belongs to it.
    for chunk in re.split(r"\s+(?=--)", text):
        repaired.extend(part.strip() for part in chunk.split(" ", 1))
    return repaired


def _parse_and_validate_arguments(argv: list[str] | None) -> argparse.Namespace:
    parser = _build_argument_parser()
    if argv is None:
        argv = sys.argv[1:]
    if os.name == "nt":
        argv = _repair_trailing_backslash(argv)
    args = parser.parse_args(argv)
    has_library = args.movies or args.tv
    if args.undo and has_library:
        parser.error("--undo takes no folders: it reverses the latest renames")
    if args.undo:
        return args
    if not has_library:
        parser.error("give --movies, --tv or both")
    for folder in (args.movies, args.tv):
        if folder and not folder.is_dir():
            parser.error(f"not a folder: {folder}")
    if args.info_from == "ffprobe" and not shutil.which("ffprobe"):
        parser.error("ffprobe not found: install FFmpeg or use --info-from name")
    return args


def _user_confirms_renames(count: int, root: Path) -> bool:
    answer = input(f"\nApply {count} renames in {root}? [y/N] ")
    cleaned_answer = answer.strip().lower()
    return cleaned_answer == "y"


def _report_result(
    done: str,
    total: int,
    failed: list[tuple[Move, str]],
) -> int:
    for move, reason in failed:
        print(f"  failed {move.source}: {reason}")
    print(f"{done} {total - len(failed)}, failed {len(failed)}")
    return 1 if failed else 0


def _rename_and_record(moves: list[Move], root: Path) -> int:
    record = new_record(find_history_folder(), root, moves)
    # Saved first, so a run that is stopped halfway can still be undone.
    try:
        save_record(record)
    except OSError as error:
        print(f"nothing renamed, could not save the undo record: {error}")
        return 1
    failed = apply(moves, root)
    failed_moves = {move for move, _ in failed}
    done = [move for move in moves if move not in failed_moves]
    if done:
        save_record(Record(record.path, root, done))
    else:
        record.path.unlink()
    return _report_result("renamed", len(moves), failed)


def _confirm_and_rename(plan: Plan, root: Path) -> int:
    if not plan.moves:
        return 0
    if not _user_confirms_renames(len(plan.moves), root):
        return 0
    return _rename_and_record(plan.moves, root)


def _print_undo_preview(record: Record) -> None:
    print(f"\n== {record.root}")
    for move in reverse_moves(record.moves):
        print(f"  {move.source.relative_to(record.root)}")
        print(f"    ---> {move.target.relative_to(record.root)}")


def _undo_latest(dry_run: bool) -> int:
    record = load_latest_record(find_history_folder())
    if not record:
        print("nothing to undo")
        return 0
    _print_undo_preview(record)
    if dry_run:
        return 0
    total = len(record.moves)
    answer = input(f"\nUndo {total} renames in {record.root}? [y/N] ")
    if answer.strip().lower() != "y":
        return 0
    return _report_result("restored", total, undo(record))


def _read_tmdb_api_key() -> str:
    key = os.environ.get("TMDB_API_KEY")
    if not key:
        key = getpass("TMDB API key: ")
    return key.strip()


def _prevent_console_encoding_errors() -> None:
    # Titles can hold characters the Windows console cannot encode.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")


def _rename_library(
    root: Path,
    kind: str,
    find: Finder,
    naming: Naming,
    dry_run: bool,
    cache: Cache | None,
) -> int:
    planner = PLANNERS[kind]
    full_root = root.resolve()
    try:
        plan = plan_with_parallel_reads(planner, full_root, find, naming)
    finally:
        # Saving here keeps what was found even if the run is stopped.
        if cache:
            cache.save()
    print_preview(plan, full_root)
    if dry_run:
        return 0
    return _confirm_and_rename(plan, full_root)


def _build_lookups(
    args: argparse.Namespace,
    key: str,
    cache: Cache | None,
) -> tuple[Finder, Naming]:
    find = Tmdb(key).find
    read_info = INFO_READERS[args.info_from]
    if cache:
        find = cache.wrap_finder(find)
    # Reading a filename is instant, so only ffprobe results are worth keeping.
    if cache and args.info_from == "ffprobe":
        read_info = cache.wrap_reader(read_info)
    return find, Naming(args.files, args.tags, read_info)


def main(argv: list[str] | None = None) -> int:
    _prevent_console_encoding_errors()
    args = _parse_and_validate_arguments(argv)
    if args.undo:
        return _undo_latest(args.dry_run)
    key = _read_tmdb_api_key()
    cache = None if args.no_cache else Cache(find_cache_path())
    find, naming = _build_lookups(args, key, cache)
    status = 0
    for kind in PLANNERS:
        root = getattr(args, kind)
        if root:
            status |= _rename_library(
                root,
                kind,
                find,
                naming,
                args.dry_run,
                cache,
            )
    return status
