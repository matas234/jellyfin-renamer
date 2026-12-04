"""Plan renames for a movie library."""

from pathlib import Path

from media_renamer import names
from media_renamer.plan import (
    Finder,
    Naming,
    Plan,
    build_proper_name,
    build_video_stem,
    find_ready_entries,
)
from media_renamer.progress import report_progress
from media_renamer.tmdb import LookupFailed


def _find_files_by_suffix(folder: Path, suffixes: set[str]) -> list[Path]:
    wanted_files = []
    for path in folder.iterdir():
        if path.is_file() and path.suffix.lower() in suffixes:
            wanted_files.append(path)
    return sorted(wanted_files)


def _is_main_video(video: Path) -> bool:
    stem = video.stem.lower()
    return not stem.endswith(("sample", "trailer"))


def _find_movie_edition(folder: Path, video: Path) -> str | None:
    return names.find_edition(video.stem) or names.find_edition(folder.name)


def _plan_video_move(
    folder: Path,
    video: Path,
    name: str,
    naming: Naming,
    plan: Plan,
) -> str:
    # A name like "Title (Year) - 4K" is already a labelled version.
    if video.stem.startswith(f"{name} - "):
        return video.stem
    edition = _find_movie_edition(folder, video)
    stem = build_video_stem(video, name, naming, edition)
    plan.move(video, folder / f"{stem}{video.suffix}")
    return stem


def _plan_files_inside_folder(
    folder: Path,
    name: str,
    naming: Naming,
    plan: Plan,
) -> None:
    # Files move first: renaming the folder would break their source paths.
    all_videos = _find_files_by_suffix(folder, names.VIDEO_SUFFIXES)
    videos = [v for v in all_videos if _is_main_video(v)]
    if len(videos) != 1:
        plan.skip(folder, f"{len(videos)} main videos, files left as they are")
        return
    stem = _plan_video_move(folder, videos[0], name, naming, plan)
    for sub in _find_files_by_suffix(folder, names.SUBTITLE_SUFFIXES):
        tags = names.build_subtitle_suffix(sub.stem)
        plan.move(sub, folder / f"{stem}{tags}{sub.suffix}")


def _plan_loose_file(
    path: Path,
    name: str,
    naming: Naming,
    plan: Plan,
) -> None:
    filename = path.name
    if naming.files != "keep":
        edition = names.find_edition(path.stem)
        stem = build_video_stem(path, name, naming, edition)
        filename = f"{stem}{path.suffix}"
    plan.move(path, path.parent / name / filename)


def _plan_movie(
    path: Path,
    name: str,
    naming: Naming,
    plan: Plan,
) -> None:
    if path.is_file():
        _plan_loose_file(path, name, naming, plan)
        return
    if naming.files != "keep":
        _plan_files_inside_folder(path, name, naming, plan)
    plan.move(path, path.parent / name)


def plan_movies(
    root: Path,
    find: Finder,
    naming: Naming,
) -> Plan:
    plan = Plan()
    for path in report_progress(find_ready_entries(root, plan)):
        try:
            name = build_proper_name(path, "movie", find)
            _plan_movie(path, name, naming, plan)
        except (LookupFailed, OSError) as error:
            plan.skip(path, str(error))
    return plan
