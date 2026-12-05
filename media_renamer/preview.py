"""Draw the planned renames as a folder tree."""

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

from media_renamer.plan import Move, Plan

GREY = "\033[90m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
BLUE = "\033[34m"
RESET = "\033[0m"
ARROW = "--->"


@dataclass
class Node:
    """One file or folder, under the name it will have after renaming."""

    name: str
    is_folder: bool = False
    # Several old folders can merge into one new folder.
    old_names: list[str] = field(default_factory=list)
    skip_reason: str | None = None
    moved_in: bool = False
    children: dict[str, "Node"] = field(default_factory=dict)

    def child(self, name: str) -> "Node":
        return self.children.setdefault(name, Node(name))

    def find_by_either_name(self, name: str) -> "Node":
        for node in self.children.values():
            if name == node.name or name in node.old_names:
                return node
        return self.child(name)

    def remember_old_name(self, old_name: str) -> None:
        if old_name != self.name and old_name not in self.old_names:
            self.old_names.append(old_name)


def _find_final_target(move: Move, folder_moves: dict[Path, Path]) -> Path:
    # Files move first, so their folder may be renamed afterwards.
    for parent in move.target.parents:
        if parent in folder_moves:
            return folder_moves[parent] / move.target.relative_to(parent)
    return move.target


def _add_move(tree: Node, old: Path, new: Path, is_folder: bool) -> None:
    node = tree
    for depth, name in enumerate(new.parts[:-1]):
        node = node.child(name)
        node.is_folder = True
        # The last old part is the item itself, not one of its folders.
        if depth < len(old.parts) - 1:
            node.remember_old_name(old.parts[depth])
    leaf = node.child(new.name)
    leaf.is_folder = leaf.is_folder or is_folder
    leaf.remember_old_name(old.name)
    leaf.moved_in = len(old.parts) < len(new.parts)


def _add_skipped(tree: Node, path: Path, reason: str, is_folder: bool) -> None:
    node = tree
    for name in path.parts:
        node.is_folder = True
        node = node.find_by_either_name(name)
    node.is_folder = node.is_folder or is_folder
    node.skip_reason = reason


def build_tree(plan: Plan, root: Path) -> Node:
    tree = Node(str(root), is_folder=True)
    folder_moves = {m.source: m.target for m in plan.moves if m.source.is_dir()}
    for move in plan.moves:
        target = _find_final_target(move, folder_moves)
        old = move.source.relative_to(root)
        new = target.relative_to(root)
        _add_move(tree, old, new, move.source.is_dir())
    for path, reason in plan.skipped:
        _add_skipped(tree, path.relative_to(root), reason, path.is_dir())
    return tree


def _paint(text: str, colour: str, use_colour: bool) -> str:
    if not use_colour:
        return text
    return f"{colour}{text}{RESET}"


def _describe(node: Node, use_colour: bool) -> list[str]:
    """Give a folder's rename on one line and a file's on two.

    Example:
        Node("new.mkv", old_names=["old.mkv"])
        -> old.mkv
        ->        ---> new.mkv
    """
    if not node.old_names:
        lines = [node.name]
    else:
        old = _paint(", ".join(node.old_names), GREY, use_colour)
        new = f"{ARROW} {_paint(node.name, GREEN, use_colour)}"
        lines = [f"{old}  {new}"] if node.is_folder else [old, f"       {new}"]
    if node.skip_reason:
        note = f"skipped: {node.skip_reason}"
        lines.append(f"       {_paint(note, YELLOW, use_colour)}")
    return lines


def _sorted_children(node: Node) -> list[Node]:
    return sorted(node.children.values(), key=lambda child: child.name.lower())


def _draw_children(node: Node, indent: str, use_colour: bool) -> list[str]:
    lines = []
    children = _sorted_children(node)
    for number, child in enumerate(children, 1):
        is_last = number == len(children)
        branch = "`-- " if is_last else "|-- "
        below = indent + ("    " if is_last else "|   ")
        first, *rest = _describe(child, use_colour)
        lines.append(f"{indent}|")
        lines.append(f"{indent}{branch}{first}")
        lines.extend(f"{below}{line}" for line in rest)
        lines.extend(_draw_children(child, below, use_colour))
    return lines


def _find_loose_file(folder: Node) -> Node | None:
    if folder.old_names or len(folder.children) != 1:
        return None
    (child,) = folder.children.values()
    return child if child.moved_in and not child.is_folder else None


def _draw_loose_file(folder: Node, file: Node, use_colour: bool) -> list[str]:
    """Join a loose file to the folder it will move into."""
    first, *rest = _describe(file, use_colour)
    folder_name = _paint(folder.name, BLUE, use_colour)
    below = [f"    {line}" for line in rest]
    return [folder_name, "|", f"`-- {first}", *below]


def _draw_entry(entry: Node, use_colour: bool) -> list[str]:
    loose_file = _find_loose_file(entry)
    if loose_file:
        return _draw_loose_file(entry, loose_file, use_colour)
    children = _draw_children(entry, "", use_colour)
    return [*_describe(entry, use_colour), *children]


def draw_tree(tree: Node, use_colour: bool) -> list[str]:
    lines = []
    for entry in _sorted_children(tree):
        lines.append("")
        lines.extend(_draw_entry(entry, use_colour))
    return lines


def _count(number: int, noun: str) -> str:
    plural = "" if number == 1 else "s"
    return f"{number} {noun}{plural}"


def build_summary(plan: Plan) -> str:
    folders = sum(move.source.is_dir() for move in plan.moves)
    files = len(plan.moves) - folders
    renames = f"{_count(files, 'file')} and {_count(folders, 'folder')} to rename"
    return f"{renames}, {len(plan.skipped)} skipped"


def print_preview(plan: Plan, root: Path) -> None:
    use_colour = sys.stdout.isatty()
    if use_colour:
        # An empty command switches on colour codes in older Windows consoles.
        os.system("")
    print(f"\n== {root}")
    for line in draw_tree(build_tree(plan, root), use_colour):
        print(line)
    print(f"\n{build_summary(plan)}")
