"""
Character-grid layout shared by the bio SVG and text renderers.

Everything is measured in monospace cells first, so both outputs agree on
alignment. The card is a small tree with two aligned columns::

    isaac
     ├─ age         // 22
     ├─ location    // toronto, ca
     └─ fav anime   // steins;gate

* the title sits at column 0 and the tree trunk is indented one cell in,
* labels start after the branch (``├─ ``) and are padded to the widest label,
* the prefix (``// ``) column and the value column are aligned across rows,
* values wider than ``max_value_cells`` wrap onto continuation lines that keep
  the value column (and the trunk, for rows that aren't last).
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from typing import List, Optional, Tuple

from ..core.request import BioRequest

TREE_INDENT = 1  # trunk sits one cell in from the title
BRANCH_CELLS = 3  # "├─ " / "└─ "
DEFAULT_COLUMN_GAP = 3
DEFAULT_MAX_VALUE_CELLS = 40


def display_width(text: str) -> int:
    """Number of monospace cells ``text`` occupies (wide/emoji = 2, combining = 0)."""
    width = 0
    for char in text:
        if unicodedata.combining(char):
            continue
        width += 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1
    return width


def pad_cells(text: str, width: int, align: str = "left") -> str:
    """Pad ``text`` with spaces to ``width`` display cells."""
    fill = " " * max(0, width - display_width(text))
    return fill + text if align == "right" else text + fill


def wrap_cells(text: str, width: int) -> List[str]:
    """Greedy word wrap by display cells; over-long words are hard-split."""
    if width <= 0 or display_width(text) <= width:
        return [text]

    lines: List[str] = []
    current = ""
    for word in text.split(" "):
        candidate = f"{current} {word}" if current else word
        if display_width(candidate) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        while display_width(word) > width:
            head, cells = "", 0
            for char in word:
                char_cells = display_width(char)
                if cells + char_cells > width:
                    break
                head += char
                cells += char_cells
            lines.append(head)
            word = word[len(head):]
        current = word
    if current:
        lines.append(current)
    return lines


@dataclass(frozen=True)
class GridLine:
    """One rendered line below the title."""

    row_index: int
    label: str  # "" on continuation lines
    prefix: str  # "" on continuation lines
    value: str
    align: str
    is_first: bool  # first line of its row (carries the branch)
    is_last_row: bool


@dataclass(frozen=True)
class BioGrid:
    title: str
    lines: Tuple[GridLine, ...]
    tree_col: int
    label_col: int
    label_width: int
    prefix_col: int
    prefix_width: int
    value_col: int
    value_width: int
    # right-aligned values align with each other, not the widest value overall
    right_value_width: int = 0

    @property
    def width(self) -> int:
        """Total content width in cells (title or widest row, whichever wins)."""
        return max(display_width(self.title), self.value_col + self.value_width)

    @property
    def line_count(self) -> int:
        """Lines including the title."""
        return 1 + len(self.lines)


def build_grid(
    request: BioRequest,
    *,
    column_gap: int = DEFAULT_COLUMN_GAP,
    max_value_cells: Optional[int] = DEFAULT_MAX_VALUE_CELLS,
) -> BioGrid:
    rows = request.rows
    label_width = max(display_width(row.label) for row in rows)
    prefix_width = max(display_width(row.prefix) for row in rows)
    # per-row ``pad`` can only widen the shared gap, so columns stay aligned
    gap = max([column_gap, *(row.pad for row in rows)])

    wrapped = [wrap_cells(row.value, max_value_cells or 0) for row in rows]
    value_width = max(display_width(part) for parts in wrapped for part in parts)
    right_value_width = max(
        (display_width(part) for row, parts in zip(rows, wrapped) if row.align == "right" for part in parts),
        default=0,
    )

    tree_col = TREE_INDENT
    label_col = tree_col + BRANCH_CELLS
    prefix_col = label_col + label_width + gap
    value_col = prefix_col + prefix_width

    lines: List[GridLine] = []
    for index, (row, parts) in enumerate(zip(rows, wrapped)):
        is_last_row = index == len(rows) - 1
        for part_index, part in enumerate(parts):
            first = part_index == 0
            lines.append(
                GridLine(
                    row_index=index,
                    label=row.label if first else "",
                    prefix=row.prefix if first else "",
                    value=part,
                    align=row.align,
                    is_first=first,
                    is_last_row=is_last_row,
                )
            )

    return BioGrid(
        title=request.title,
        lines=tuple(lines),
        tree_col=tree_col,
        label_col=label_col,
        label_width=label_width,
        prefix_col=prefix_col,
        prefix_width=prefix_width,
        value_col=value_col,
        value_width=value_width,
        right_value_width=right_value_width,
    )
