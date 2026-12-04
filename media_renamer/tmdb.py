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
    plain = unicodedata.normalize("NFKD", title).casefold().replace("&", "and")
    PUNCTUATION_PATTERN = r"[\W_]+"
    return re.sub(PUNCTUATION_PATTERN, "", plain)


def _parse_search_result(item: dict[str, object]) -> Match | None:
    date = str(item.get("release_date") or item.get("first_air_date") or "")
    title = str(item.get("title") or item.get("name") or "")
    original = str(item.get("original_title") or item.get("original_name") or "")
    if not date or not title:
        return None
    votes = item.get("vote_count")
    count = votes if isinstance(votes, int) else 0
    return Match(title, int(date[:4]), original, count)


def _is_exact_title_match(match: Match, key: str) -> bool:
    title_key = _normalize_title(match.title)
    original_key = _normalize_title(match.original_title)
    return key in (title_key, original_key)


def _top_match_is_dominant(ranked: list[Match]) -> bool:
    best = ranked[0]
    runner_up = ranked[1]
    votes_needed = DOMINANCE * max(runner_up.votes, 1)
    return best.votes >= votes_needed


def _describe_candidates(ranked: list[Match]) -> str:
    if not ranked:
        return "nothing"
    labels = [f"{match.title} ({match.year})" for match in ranked[:4]]
    return ", ".join(labels)


def choose_best_match(wanted: Guess, matches: list[Match]) -> Match:
    if wanted.year:
        matches = [m for m in matches if abs(m.year - wanted.year) <= 1]
        exact_year = [m for m in matches if m.year == wanted.year]
        matches = exact_year or matches
    key = _normalize_title(wanted.title)
    exact = [m for m in matches if _is_exact_title_match(m, key)]
    ranked = sorted(exact or matches, key=lambda m: m.votes, reverse=True)
    if len(ranked) == 1:
        return ranked[0]
    if exact and _top_match_is_dominant(ranked):
        return ranked[0]
    candidates = _describe_candidates(ranked)
    raise LookupFailed(f"no confident TMDB match, found: {candidates}")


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
