"""Plan a library while reading several videos at once."""

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import replace
from pathlib import Path

from media_renamer.media_info import InfoReader, MediaInfo
from media_renamer.names import Guess
from media_renamer.plan import Finder, Naming, Plan
from media_renamer.progress import report_progress
from media_renamer.tmdb import Kind, LookupFailed, Match

# Measured on a hard disk: 4 was slower than 8, and 16 no faster.
WORKERS = 8

Planner = Callable[[Path, Finder, Naming], Plan]


def _remember_lookups(find: Finder) -> Finder:
    answers: dict[tuple[Kind, Guess], Match | Exception] = {}

    def find_once(kind: Kind, wanted: Guess) -> Match:
        key = (kind, wanted)
        if key not in answers:
            try:
                answers[key] = find(kind, wanted)
            except (LookupFailed, OSError) as error:
                answers[key] = error
        answer = answers[key]
        if isinstance(answer, Exception):
            raise answer
        return answer

    return find_once


def _read_all(videos: list[Path], read: InfoReader) -> dict[Path, Future]:
    pool = ThreadPoolExecutor(WORKERS)
    try:
        futures = {video: pool.submit(read, video) for video in videos}
        for video in report_progress(videos):
            wait([futures[video]])
    finally:
        # Without this, Ctrl+C would still read every queued video.
        pool.shutdown(cancel_futures=True)
    return futures


def plan_with_parallel_reads(
    planner: Planner,
    root: Path,
    find: Finder,
    naming: Naming,
) -> Plan:
    find_once = _remember_lookups(find)
    # A dict keeps the order and drops videos asked for twice.
    wanted: dict[Path, None] = {}

    def note_video(video: Path) -> MediaInfo:
        wanted[video] = None
        return MediaInfo()

    first_plan = planner(root, find_once, replace(naming, read_info=note_video))
    if not wanted:
        return first_plan
    futures = _read_all(list(wanted), naming.read_info)

    def use_result(video: Path) -> MediaInfo:
        # A failed read raises here, so the planner skips that item as usual.
        return futures[video].result()

    return planner(root, find_once, replace(naming, read_info=use_result))
