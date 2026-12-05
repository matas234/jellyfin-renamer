"""Show the planned renames in a scrollable screen and ask whether to apply."""

from pathlib import Path

from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import VerticalScroll
from textual.widgets import Footer, Static

from media_renamer.plan import Plan
from media_renamer.preview import build_summary, build_tree, draw_tree


class PreviewScreen(App[bool]):
    """Exits with True only when the renames are confirmed."""

    BINDINGS = [("y", "answer(True)", "Apply"), ("n,q,escape", "answer(False)", "No")]
    CSS = """
    VerticalScroll { padding: 0 2; }
    #summary { padding: 1 2; }
    """

    def __init__(self, plan: Plan, root: Path) -> None:
        super().__init__()
        self.plan = plan
        self.root = root

    def compose(self) -> ComposeResult:
        question = f"Apply {len(self.plan.moves)} renames?"
        summary = f"{build_summary(self.plan)}. {question}"
        yield Static(summary, id="summary", markup=False)
        lines = draw_tree(build_tree(self.plan, self.root), use_colour=True)
        drawing = "\n".join([str(self.root), *lines])
        with VerticalScroll():
            yield Static(Text.from_ansi(drawing), id="tree")
        yield Footer()

    def on_mount(self) -> None:
        # Focus lets the arrow and page keys scroll without a click first.
        self.query_one(VerticalScroll).focus()

    def action_answer(self, apply: bool) -> None:
        self.exit(apply)
