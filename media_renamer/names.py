"""Parse release names and build Jellyfin-safe ones."""

import re
from dataclasses import dataclass

VIDEO_SUFFIXES = {".mkv", ".mp4", ".avi", ".m4v", ".mov", ".ts", ".webm"}
SUBTITLE_SUFFIXES = {".srt", ".ass", ".ssa", ".sub", ".vtt"}
PARTIAL_SUFFIXES = {".!qb", ".part", ".crdownload"}

FORMATTED = re.compile(r"^.+ \((19|20)\d\d\)$")
EPISODE = re.compile(r"(?i)\bS(\d{1,2})[ ._-]?E(\d{1,3})(?:-E?(\d{1,3}))?\b")
YEAR = re.compile(r"(?<!\d)(?:19|20)\d\d(?!\d)")
BRACKET_YEAR = re.compile(r"\(((?:19|20)\d\d)\)")
SEASON_MARK = re.compile(r"(?i)\b(?:S\d{1,2}(?:E\d+)?|Season \d+)\b")
RELEASE_TAG = re.compile(r"(?i)\b(?:2160p|1080p|720p|480p|bluray|web-?dl|webrip)\b")
EDITION = re.compile(r"(?i)\b(extended(?: cut)?|director'?s cut|final cut|unrated)\b")


@dataclass(frozen=True)
class Guess:
    title: str
    year: int | None


@dataclass(frozen=True)
class Episode:
    season: int
    first: int
    last: int | None

    @property
    def code(self) -> str:
        code = f"S{self.season:02}E{self.first:02}"

        if self.last is None:
            # S01E01
            return code
        else:
            # S01E01-E02
            return f"{code}-E{self.last:02}"


def _replace_separators_with_spaces(name: str) -> str:
    """Replace dots and underscores with spaces

    Example:
        Wonder.Woman.1984.2020.1080p.mkv
        -> Wonder Woman 1984 2020 1080p mkv
    """
    SEP_PATTERN = r"[._]+"
    return re.sub(SEP_PATTERN, " ", name).strip()


def _remove_brackets_and_extra_spaces(title: str) -> str:
    BRACKET_PATTERN = r"[\[(][^\])]*[\])]?"
    title = re.sub(BRACKET_PATTERN, " ", title)
    return " ".join(title.split()).strip(" -")


def _find_release_year(text: str) -> re.Match[str] | None:
    bracketed = BRACKET_YEAR.search(text)
    if bracketed:
        return bracketed
    # A year at the very start is the title itself, as in "1917".
    later = [match for match in YEAR.finditer(text) if match.start() > 0]
    if not later:
        return None
    return later[-1]


def _cut_at_marker(text: str, marker: re.Pattern[str]) -> str:
    """Cut the text where a season or release marker starts.

    Examples:
        "Dark S01 1080p", SEASON_MARK
        -> Dark
        "Solstice 2016 1080p BluRay", RELEASE_TAG
        -> Solstice 2016
    """
    found = marker.search(text)
    if not found:
        return text
    text_after_marker = text[found.start() :]
    if BRACKET_YEAR.search(text_after_marker):
        return text
    text_before_marker = text[: found.start()]
    return text_before_marker.strip()


def _split_title_and_year(text: str) -> Guess:
    year = _find_release_year(text)
    if year is None:
        return Guess(_remove_brackets_and_extra_spaces(text), None)
    digits = year.group(0).strip("()")
    text_before_year = text[: year.start()]
    title = _remove_brackets_and_extra_spaces(text_before_year)
    return Guess(title, int(digits))


def guess_title_and_year(name: str) -> Guess:
    text = _replace_separators_with_spaces(name)
    text = _cut_at_marker(text, SEASON_MARK)
    text = _cut_at_marker(text, RELEASE_TAG)
    return _split_title_and_year(text)


def parse_episode(name: str) -> Episode | None:
    found = EPISODE.search(name)
    if not found:
        return None
    season, first, last = found.groups()
    last_number = None
    if last:
        last_number = int(last)
    return Episode(int(season), int(first), last_number)


def find_edition(name: str) -> str | None:
    found = EDITION.search(_replace_separators_with_spaces(name))
    return found.group(1).title() if found else None


def remove_illegal_characters(title: str) -> str:
    COLON_PATTERN = r"\s*:\s*"
    ILLEGAL_PATTERN = r'[<>"/\\|?*]'
    title = re.sub(COLON_PATTERN, " - ", title)
    title = re.sub(ILLEGAL_PATTERN, "", title)
    return " ".join(title.split()).rstrip(". ")


def build_subtitle_suffix(stem: str) -> str:
    NON_LETTER_PATTERN = r"[^a-z]+"
    words = set(re.split(NON_LETTER_PATTERN, stem.lower()))
    tags = ".en" if words & {"en", "eng", "english"} else ""
    if "forced" in words:
        tags += ".forced"
    if "sdh" in words:
        tags += ".sdh"
    return tags
