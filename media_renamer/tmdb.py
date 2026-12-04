"""Look up the official title and year on TMDB."""

import json
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from media_renamer.names import Guess

Kind = Literal["movie", "tv"]
# How many times more votes a film needs to win between identical titles.
DOMINANCE = 10


@dataclass(frozen=True)
class Match:
    title: str
    year: int
    original_title: str
    votes: int


class LookupFailed(Exception):
    pass


def _normalize_title(title: str) -> str:
    plain = (
        unicodedata
        # split accents from their letters
        .normalize("NFKD", title)
        .casefold()  # ignore upper and lower case
        .replace("&", "and")  # match either spelling
    )
    PUNCTUATION_PATTERN = r"[\W_]+"
    return re.sub(PUNCTUATION_PATTERN, "", plain)


def _parse_search_result(item: dict[str, object]) -> Match | None:
    date = str(
        item.get("release_date")  # movies
        or item.get("first_air_date")  # shows
        or ""
    )
    title = str(
        item.get("title")  # movies
        or item.get("name")  # shows
        or ""
    )
    original = str(
        item.get("original_title")  # movies
        or item.get("original_name")  # shows
        or ""
    )
    if not date or not title:
        return None
    votes = item.get("vote_count")
    count = votes if isinstance(votes, int) else 0
    return Match(
        title,
        int(date[:4]),
        original,
        count,
    )


def _is_exact_title_match(match: Match, key: str) -> bool:
    title_key = _normalize_title(match.title)
    original_key = _normalize_title(match.original_title)
    return key in (title_key, original_key)


def _top_match_is_dominant(ranked: list[Match]) -> bool:
    best = ranked[0]
    runner_up = ranked[1]
    votes_needed = DOMINANCE * max(runner_up.votes, 1)
    return best.votes >= votes_needed


def _is_confident(ranked: list[Match], titles_are_exact: bool) -> bool:
    # Only one candidate, so there is nothing to confuse it with.
    if len(ranked) == 1:
        return True
    # Several candidates and none has your exact title: don't guess.
    if not titles_are_exact:
        return False
    # Several share the title: the top one needs far more votes than the next.
    return _top_match_is_dominant(ranked)


def _describe_candidates(ranked: list[Match]) -> str:
    if not ranked:
        return "nothing"
    labels = [f"{match.title} ({match.year})" for match in ranked[:4]]
    return ", ".join(labels)


def _filter_by_year(matches: list[Match], year: int) -> list[Match]:
    same_year = [match for match in matches if match.year == year]
    if same_year:
        return same_year
    # Release years often differ by one between sources.
    return [match for match in matches if abs(match.year - year) <= 1]


def choose_best_match(wanted: Guess, matches: list[Match]) -> Match:
    if wanted.year:
        matches = _filter_by_year(matches, wanted.year)
    key = _normalize_title(wanted.title)
    exact_titles = [match for match in matches if _is_exact_title_match(match, key)]
    candidates = exact_titles or matches
    ranked = sorted(
        candidates,
        key=lambda match: match.votes,
        reverse=True,
    )
    if _is_confident(ranked, bool(exact_titles)):
        return ranked[0]
    found = _describe_candidates(ranked)
    raise LookupFailed(f"no confident TMDB match, found: {found}")


class Tmdb:
    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def _build_search_request(self, kind: Kind, query: str) -> Request:
        params = {"query": query}
        headers = {"User-Agent": "media-renamer"}
        # Long keys are v4 read access tokens, short ones are v3 API keys.
        if len(self.api_key) > 40:
            headers["Authorization"] = f"Bearer {self.api_key}"
        else:
            params["api_key"] = self.api_key
        url = f"https://api.themoviedb.org/3/search/{kind}?{urlencode(params)}"
        return Request(url, headers=headers)

    def find(self, kind: Kind, wanted: Guess) -> Match:
        request = self._build_search_request(kind, wanted.title)
        with urlopen(request, timeout=15) as response:
            results = json.load(response)["results"]
        matches = []
        for item in results:
            match = _parse_search_result(item)
            if match:
                matches.append(match)
        return choose_best_match(wanted, matches)
