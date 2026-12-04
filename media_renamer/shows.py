"""Plan renames for a TV library."""

import re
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

SEASON_FOLDER = re.compile(r"(?i)^(?:S|SE|Season ?)(\d{1,2})$")
MEDIA = names.VIDEO_SUFFIXES | names.SUBTITLE_SUFFIXES


def _parse_season_number(folder: str) -> int | None:
    if folder.lower() == "specials":
        return 0
    found = SEASON_FOLDER.match(folder)
    return int(found.group(1)) if found else None


def _find_episode_files(show: Path) -> list[Path]:
    found = []
    for path in sorted(show.iterdir()):
        if path.is_file():
            found.append(path)
        elif _parse_season_number(path.name) is not None:
            season_files = [f for f in path.iterdir() if f.is_file()]
            found.extend(sorted(season_files))
    return [f for f in found if f.suffix.lower() in MEDIA]


def _remove_year_from_name(name: str) -> str:
    title_and_year = name.rsplit(" (", 1)
    return title_and_year[0]


def _is_already_filed(path: Path, title: str) -> bool:
    TIDY_PATTERN = rf"{re.escape(title)}(?: \(\d{{4}}\))? S\d\dE\d\d"
    has_tidy_name = re.match(TIDY_PATTERN, path.stem)
    if not has_tidy_name:
        return False
    return path.parent.name.startswith("Season ")


def _should_keep_filename(
    path: Path,
    title: str,
    episode: names.Episode,
) -> bool:
    # Specials keep descriptive names; filed episodes keep their titles.
    is_special = episode.season == 0
    if is_special:
        return True
    return _is_already_filed(path, title)


def _find_episode_video(
    subtitle: Path,
    episode: names.Episode,
) -> Path | None:
    for path in sorted(subtitle.parent.iterdir()):
        is_video = path.suffix.lower() in names.VIDEO_SUFFIXES
        if is_video and names.parse_episode(path.stem) == episode:
            return path
    return None


def _build_episode_filename(
    path: Path,
    name: str,
    episode: names.Episode,
    naming: Naming,
) -> str:
    title = _remove_year_from_name(name)
    if naming.files == "keep" or _should_keep_filename(path, title, episode):
        return path.name
    base = f"{title} {episode.code}"
    if path.suffix.lower() not in names.SUBTITLE_SUFFIXES:
        return f"{build_video_stem(path, base, naming)}{path.suffix}"
    # A subtitle must carry the same details as its video to stay matched.
    video = _find_episode_video(path, episode)
    stem = build_video_stem(video, base, naming) if video else base
    return f"{stem}{names.build_subtitle_suffix(path.stem)}{path.suffix}"


def _plan_episode_move(
    path: Path,
    target: Path,
    name: str,
    naming: Naming,
    plan: Plan,
) -> None:
    episode = names.parse_episode(path.stem)
    if episode is None:
        plan.skip(path, "no SxxEyy in the filename")
        return
    season = target / f"Season {episode.season:02}"
    try:
        filename = _build_episode_filename(path, name, episode, naming)
    except OSError as error:
        plan.skip(path, str(error))
        return
    plan.move(path, season / filename)


def _plan_extras_moves(
    show: Path,
    target: Path,
    plan: Plan,
) -> None:
    for path in sorted(show.iterdir()):
        is_extra_folder = path.is_dir() and _parse_season_number(path.name) is None
        is_other_file = path.is_file() and path.suffix.lower() not in MEDIA
        if is_extra_folder or is_other_file:
            plan.move(path, target / path.name)


def plan_shows(
    root: Path,
    find: Finder,
    naming: Naming,
) -> Plan:
    plan = Plan()
    for path in report_progress(find_ready_entries(root, plan)):
        try:
            name = build_proper_name(path, "tv", find)
        except (LookupFailed, OSError) as error:
            plan.skip(path, str(error))
            continue
        target = root / name
        if path.is_file():
            _plan_episode_move(path, target, name, naming, plan)
            continue
        for media in _find_episode_files(path):
            _plan_episode_move(media, target, name, naming, plan)
        if str(path) != str(target):
            _plan_extras_moves(path, target, plan)
    return plan
