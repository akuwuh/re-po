"""
SVG renderer for bio card output.
"""

from __future__ import annotations

from typing import Dict, List

from repo.core.shared.extrusion import ExtrusionStyleFactory
from repo.core.shared.svg import escape_xml

from ...core.request import BioRequest
from .layout import BioLayout, BioLayoutConfig, TextSpan, build_layout

# Same palette and font stack as the languages card so the two match.
FONT_FAMILY = "'Courier New', Courier, monospace"
THEME_COLORS: Dict[str, Dict[str, str]] = {
    "light": {"text": "#000000", "border": "#000000"},
    "dark": {"text": "#FFFFFF", "border": "#FFFFFF"},
}


def _num(value: float) -> str:
    """Compact number formatting for attributes (12.0 -> 12, 12.50 -> 12.5)."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


def _text(span: TextSpan, y: float) -> str:
    anchor = ' text-anchor="end"' if span.anchor == "end" else ""
    return (
        f'<text x="{_num(span.x)}" y="{_num(y)}"{anchor} class="bio-text">'
        f"{escape_xml(span.text)}</text>"
    )


def _tree_path(layout: BioLayout) -> str:
    """Trunk plus one branch per row as a single path, so corners join cleanly."""
    x = _num(layout.trunk_x)
    end = _num(layout.branch_end_x)
    segments: List[str] = []
    for row in layout.rows:
        y = _num(round((row.y + layout.branch_y_offset) * 2) / 2)
        if row.is_last:
            # trunk runs down into the last branch: one stroke, mitred corner (└)
            segments.append(f"M{x} {_num(layout.trunk_top_y)}V{y}H{end}")
        else:
            segments.append(f"M{x} {y}H{end}")
    return "".join(segments)


def render_svg(request: BioRequest, theme: str, config: BioLayoutConfig | None = None) -> str:
    colors = THEME_COLORS["dark"] if theme == "dark" else THEME_COLORS["light"]
    layout = build_layout(request, config)
    width, height = _num(layout.svg_width), _num(layout.svg_height)

    parts = [
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        'xmlns="http://www.w3.org/2000/svg">',
        "  <style>",
        f"    .bio-text {{ font-family: {FONT_FAMILY}; font-size: {layout.font_size}px; "
        f'fill: {colors["text"]}; white-space: pre; dominant-baseline: central; }}',
        f'    .bio-guides {{ stroke: {colors["text"]}; stroke-width: {_num(layout.guide_stroke_width)}; '
        "fill: none; stroke-linecap: butt; stroke-linejoin: miter; }",
        "  </style>",
        "",
        '  <g id="boxes">',
    ]

    extrusion = ExtrusionStyleFactory.create(
        style_number=1, stroke_width=layout.stroke_width, corner_radius=0
    )
    for element in extrusion.render(
        layout.box_x,
        layout.box_y,
        layout.box_width,
        layout.box_height,
        layout.shadow_offset,
        layout.shadow_offset,
        colors["border"],
    ):
        parts.append(f"    {element}")

    parts += [
        "  </g>",
        "",
        '  <g id="content">',
        f'    <path d="{_tree_path(layout)}" class="bio-guides" />',
        f"    {_text(TextSpan(layout.title_text, layout.title_x), layout.title_y)}",
    ]
    for row in layout.rows:
        for line in row.lines:
            if line.label:
                parts.append(f"    {_text(line.label, line.y)}")
            if line.prefix:
                parts.append(f"    {_text(line.prefix, line.y)}")
            parts.append(f"    {_text(line.value, line.y)}")

    parts += ["  </g>", "</svg>"]
    return "\n".join(parts) + "\n"
