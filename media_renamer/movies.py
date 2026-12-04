"""Plan renames for a movie library."""

from pathlib import Path

from media_renamer import names
from media_renamer.plan import Finder, Plan, build_proper_name, find_ready_entries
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


def _add_edition_to_name(name: str, folder: Path, video: Path) -> str:
    cut = names.find_edition(video.stem) or names.find_edition(folder.name)
    return f"{name} - {cut}" if cut else name


def _plan_files_inside_folder(folder: Path, name: str, plan: Plan) -> None:
    # Files move first: renaming the folder would break their source paths.
    all_videos = _find_files_by_suffix(folder, names.VIDEO_SUFFIXES)
    videos = [v for v in all_videos if _is_main_video(v)]
    if len(videos) != 1:
        plan.skip(folder, f"{len(videos)} main videos, files left as they are")
        return
    stem = _add_edition_to_name(name, folder, videos[0])
    if not videos[0].stem.startswith(f"{name} - "):
        plan.move(videos[0], folder / f"{stem}{videos[0].suffix}")
    for sub in _find_files_by_suffix(folder, names.SUBTITLE_SUFFIXES):
        tags = names.build_subtitle_suffix(sub.stem)
        plan.move(sub, folder / f"{stem}{tags}{sub.suffix}")


def plan_movies(root: Path, find: Finder) -> Plan:
    plan = Plan()
    for path in find_ready_entries(root, plan):
        try:
            name = build_proper_name(path, "movie", find)
        except (LookupFailed, OSError) as error:
            plan.skip(path, str(error))
            continue
        if path.is_file():
            stem = _add_edition_to_name(name, path, path)
            plan.move(path, root / name / f"{stem}{path.suffix}")
            continue
        _plan_files_inside_folder(path, name, plan)
        plan.move(path, root / name)
    return plan
