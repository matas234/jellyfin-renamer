import pytest

from media_renamer import names
from media_renamer.tmdb import LookupFailed, Match, choose_best_match


@pytest.mark.parametrize(
    (
        "name",
        "title",
        "year",
    ),
    [
        (
            "Copper.Harbor.1998.1080p.Remux",
            "Copper Harbor",
            1998,
        ),
        (
            "Station.Nine.2049.2017.PROPER.2160p",
            "Station Nine 2049",
            2017,
        ),
        (
            "Glass Orchard (2024) Extended Cut",
            "Glass Orchard",
            2024,
        ),
        (
            "Night Shift 2003",
            "Night Shift",
            2003,
        ),
        (
            "The Paper Fox (2024) S01",
            "The Paper Fox",
            2024,
        ),
        (
            "IRON LANTERN S03E04 VOSTFR 1080p",
            "IRON LANTERN",
            None,
        ),
        (
            "Marble Race the Animation S01 (BD 1080p)",
            "Marble Race the Animation",
            None,
        ),
        (
            "1917",
            "1917",
            None,
        ),
    ],
)
def test_guess(
    name: str,
    title: str,
    year: int | None,
) -> None:
    assert names.guess_title_and_year(name) == names.Guess(title, year)


def test_choose_prefers_the_dominant_exact_title() -> None:
    famous = Match("Solstice", 2016, "Solstice", 18000)
    obscure = Match("Solstice", 1996, "Solstice", 20)
    assert choose_best_match(names.Guess("Solstice", None), [obscure, famous]) == famous


def test_choose_refuses_a_close_call() -> None:
    matches = [Match("Ember", 2007, "", 300), Match("Ember", 2024, "", 100)]
    with pytest.raises(LookupFailed):
        choose_best_match(names.Guess("Ember", None), matches)
