"""
Text rendering for the bio card: a box-drawing card with a back box, built
on the same character grid as the SVG so both outputs align identically::

    ┌────────────────────────────────────┐
    │  isaac                             ├─┐
    │   ├─ age         // 22             │ │
    │   └─ fav anime   // steins;gate    │ │
    └┬───────────────────────────────────┘ │
     └─────────────────────────────────────┘

Every line has the same display width, so the block stays aligned when the
README centres it.
"""

from __future__ import annotations

from typing import List

from ..core.request import BioRequest
from .grid import BioGrid, GridLine, build_grid, display_width, pad_cells

PADDING_LEFT = 2  # cells between the left border and the content
PADDING_RIGHT = 4  # roomier on the right, like the SVG card


def _content_line(grid: BioGrid, line: GridLine) -> str:
    if line.is_first:
        tree = "└─ " if line.is_last_row else "├─ "
    else:
        tree = "   " if line.is_last_row else "│  "

    label = pad_cells(line.label, grid.label_width)
    gap = " " * (grid.prefix_col - grid.label_col - grid.label_width)
    prefix = pad_cells(line.prefix, grid.prefix_width)
    if line.align == "right":
        value = pad_cells(line.value, grid.right_value_width, "right")
    else:
        value = line.value
    indent = " " * grid.tree_col
    return f"{indent}{tree}{label}{gap}{prefix}{value}"


def render_content_lines(request: BioRequest) -> List[str]:
    """The tree and columns without any border (title first)."""
    grid = build_grid(request)
    lines = [grid.title] + [_content_line(grid, line) for line in grid.lines]
    return [line.rstrip() for line in lines]


def render_text_lines(request: BioRequest) -> List[str]:
    content = render_content_lines(request)
    content_width = max(display_width(line) for line in content)
    inner = PADDING_LEFT + content_width + PADDING_RIGHT

    lines = ["┌" + "─" * inner + "┐  "]
    for index, text in enumerate(content):
        body = "│" + " " * PADDING_LEFT + pad_cells(text, content_width) + " " * PADDING_RIGHT
        lines.append(body + ("├─┐" if index == 0 else "│ │"))
    lines.append("└┬" + "─" * (inner - 1) + "┘ │")
    lines.append(" └" + "─" * (inner + 1) + "┘")
    return lines
