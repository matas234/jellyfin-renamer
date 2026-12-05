import asyncio
from pathlib import Path

import pytest
from helpers import CLEAN, finder, make
from textual.widgets import Static

from media_renamer.movies import plan_movies
from media_renamer.screen import PreviewScreen


def press(root: Path, key: str) -> tuple[bool | None, str]:
    plan = plan_movies(root, finder("Quarry", 1979), CLEAN)

    async def drive() -> tuple[bool | None, str]:
        app = PreviewScreen(plan, root)
        async with app.run_test() as pilot:
            drawn = str(app.query_one("#tree", Static).render())
            await pilot.press(key)
        return app.return_value, drawn

    return asyncio.run(drive())


@pytest.mark.parametrize(
    ("key", "answer"),
    [("y", True), ("n", False), ("q", False), ("escape", False)],
)
def test_only_y_applies(tmp_path: Path, key: str, answer: bool) -> None:
    make(tmp_path, "Quarry 1979 1080p/a.mkv")
    result, drawn = press(tmp_path, key)
    assert result is answer
    assert "Quarry 1979 1080p  ---> Quarry (1979)" in drawn
