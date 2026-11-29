"""
Pixel layout for the bio SVG, derived from the shared character grid.

Sizing mirrors the languages card (same font metrics, 2px strokes, 15px back
box, 20px outer margin) and so does the box padding: 20px on the left, a
roomier ~2 extra cells on the right, and a top/bottom split that puts the
first and last lines where the languages card puts its rows.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

from ...core.request import BioRequest, BioRow
from ..grid import DEFAULT_COLUMN_GAP, DEFAULT_MAX_VALUE_CELLS, BioGrid, build_grid, display_width


@dataclass(frozen=True)
class TextSpan:
    text: str
    x: float
    anchor: str = "start"  # "start" or "end"


@dataclass(frozen=True)
class LineLayout:
    y: float
    label: Optional[TextSpan]
    prefix: Optional[TextSpan]
    value: TextSpan


@dataclass(frozen=True)
class RowLayout:
    row: BioRow
    label_text: str
    value_text: str  # full (unwrapped) value
    value_x: float  # left edge of the value column
    y: float  # centre of the row's first line (where its branch sits)
    is_last: bool
    lines: Tuple[LineLayout, ...]


@dataclass(frozen=True)
class BioLayoutConfig:
    font_size: int = 16
    char_width: float = 9.6  # Courier New advance at 16px, same as the languages card
    line_height: float = 28.0
    box_x: float = 20.0
    box_y: float = 20.0
    shadow_offset: float = 15.0
    outer_margin: float = 20.0
    padding_left: float = 20.0  # languages card box_padding_x
    padding_right: float = 39.2  # 20px + 2 cells, like the languages card's right gap
    padding_top: float = 18.0
    padding_bottom: float = 12.0
    min_box_width: float = 160.0
    column_gap_chars: int = DEFAULT_COLUMN_GAP
    max_value_chars: Optional[int] = DEFAULT_MAX_VALUE_CELLS
    stroke_width: float = 2.0
    guide_stroke_width: float = 1.5
    # lowercase text sits a touch below the em-box centre; nudge branches to it
    branch_y_offset: float = 1.0

    def __post_init__(self) -> None:
        if self.font_size <= 0:
            raise ValueError("font_size must be positive")
        if self.char_width <= 0:
            raise ValueError("char_width must be positive")
        if self.line_height <= 0:
            raise ValueError("line_height must be positive")
        if min(self.padding_left, self.padding_right, self.padding_top, self.padding_bottom) < 0:
            raise ValueError("padding values must be non-negative")
        if self.min_box_width <= 0:
            raise ValueError("min_box_width must be positive")
        if self.column_gap_chars < 1:
            raise ValueError("column_gap_chars must be at least 1")
        if self.max_value_chars is not None and self.max_value_chars < 8:
            raise ValueError("max_value_chars must be at least 8 (or None to disable wrapping)")
        if self.stroke_width <= 0 or self.guide_stroke_width <= 0:
            raise ValueError("stroke widths must be positive")


@dataclass(frozen=True)
class BioLayout:
    title_text: str
    title_x: float
    title_y: float
    trunk_x: float
    trunk_top_y: float
    trunk_bottom_y: float
    branch_end_x: float
    label_x: float
    prefix_x: float
    value_x: float
    box_x: float
    box_y: float
    box_width: float
    box_height: float
    shadow_offset: float
    svg_width: float
    svg_height: float
    char_width: float
    line_height: float
    font_size: int
    stroke_width: float
    guide_stroke_width: float
    branch_y_offset: float
    grid: BioGrid
    rows: Tuple[RowLayout, ...]


def _snap(value: float) -> float:
    """Round to the half pixel so strokes land crisply."""
    return round(value * 2) / 2


def build_layout(request: BioRequest, config: BioLayoutConfig | None = None) -> BioLayout:
    cfg = config or BioLayoutConfig()
    grid = build_grid(
        request,
        column_gap=cfg.column_gap_chars,
        max_value_cells=cfg.max_value_chars,
    )
    cw = cfg.char_width

    content_x = cfg.box_x + cfg.padding_left
    content_width = grid.width * cw
    box_width = max(content_width + cfg.padding_left + cfg.padding_right, cfg.min_box_width)
    box_height = grid.line_count * cfg.line_height + cfg.padding_top + cfg.padding_bottom

    def line_center(index: int) -> float:
        return cfg.box_y + cfg.padding_top + (index + 0.5) * cfg.line_height

    label_x = content_x + grid.label_col * cw
    prefix_x = content_x + grid.prefix_col * cw
    value_x = content_x + grid.value_col * cw
    value_right = value_x + grid.right_value_width * cw

    rows = []
    current: list = []
    for line_index, line in enumerate(grid.lines, start=1):
        y = line_center(line_index)
        value_span = (
            TextSpan(line.value, value_right, "end")
            if line.align == "right"
            else TextSpan(line.value, value_x)
        )
        current.append(
            LineLayout(
                y=y,
                label=TextSpan(line.label, label_x) if line.label else None,
                prefix=TextSpan(line.prefix.rstrip(), prefix_x) if line.prefix.strip() else None,
                value=value_span,
            )
        )
        next_line = grid.lines[line_index] if line_index < len(grid.lines) else None
        if next_line is None or next_line.row_index != line.row_index:
            row = request.rows[line.row_index]
            rows.append(
                RowLayout(
                    row=row,
                    label_text=row.label,
                    value_text=row.value,
                    value_x=value_x,
                    y=current[0].y,
                    is_last=line.is_last_row,
                    lines=tuple(current),
                )
            )
            current = []

    title_y = line_center(0)
    trunk_x = _snap(content_x + (grid.tree_col + 0.5) * cw)
    last_branch_y = _snap(rows[-1].y + cfg.branch_y_offset)

    return BioLayout(
        title_text=grid.title,
        title_x=content_x,
        title_y=title_y,
        trunk_x=trunk_x,
        trunk_top_y=_snap(title_y + cfg.font_size * 0.6),
        trunk_bottom_y=last_branch_y,
        branch_end_x=_snap(content_x + (grid.label_col - 1) * cw),
        label_x=label_x,
        prefix_x=prefix_x,
        value_x=value_x,
        box_x=cfg.box_x,
        box_y=cfg.box_y,
        box_width=box_width,
        box_height=box_height,
        shadow_offset=cfg.shadow_offset,
        svg_width=cfg.box_x + box_width + cfg.shadow_offset + cfg.outer_margin,
        svg_height=cfg.box_y + box_height + cfg.shadow_offset + cfg.outer_margin,
        char_width=cw,
        line_height=cfg.line_height,
        font_size=cfg.font_size,
        stroke_width=cfg.stroke_width,
        guide_stroke_width=cfg.guide_stroke_width,
        branch_y_offset=cfg.branch_y_offset,
        grid=grid,
        rows=tuple(rows),
    )


__all__ = [
    "BioLayout",
    "BioLayoutConfig",
    "LineLayout",
    "RowLayout",
    "TextSpan",
    "build_layout",
    "display_width",
]
