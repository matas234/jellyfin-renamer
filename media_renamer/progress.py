"""A one-line progress bar that redraws itself and disappears when done."""

import os
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path

BAR_WIDTH = 16
GREEN = "\033[32m"
RESET = "\033[0m"


def _choose_bar_characters() -> tuple[str, str]:
    try:
        "█░".encode(sys.stdout.encoding or "ascii")
    except UnicodeEncodeError:
        return "#", "-"
    return "█", "░"


def _shorten(text: str, width: int) -> str:
    if len(text) <= width:
        return text
    return f"{text[: max(width - 3, 0)]}..."


def build_progress_line(
    number: int,
    total: int,
    name: str,
    columns: int,
) -> str:
    full, empty = _choose_bar_characters()
    filled = BAR_WIDTH * number // total
    count = f"{number}/{total}"
    # The extra 5 are the two brackets and three spaces.
    name_width = columns - BAR_WIDTH - len(count) - 5
    bar = f"{GREEN}{full * filled}{RESET}{empty * (BAR_WIDTH - filled)}"
    return f"[{bar}] {count}  {_shorten(name, name_width)}"


def _redraw_line(text: str) -> None:
    # \r returns to the line's start and \033[K erases what was there.
    print(f"\r\033[K{text}", end="", flush=True)


def report_progress(entries: list[Path]) -> Iterator[Path]:
    # Redirected output would fill up with redraw characters.
    if not sys.stdout.isatty():
        yield from entries
        return
    # An empty command switches on colour codes in older Windows consoles.
    os.system("")
    for number, path in enumerate(entries, 1):
        # One column is left free so the line never wraps.
        columns = shutil.get_terminal_size().columns - 1
        _redraw_line(build_progress_line(number, len(entries), path.name, columns))
        yield path
    _redraw_line("")
