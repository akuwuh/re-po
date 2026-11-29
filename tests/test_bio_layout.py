from __future__ import annotations

import pytest

from repo.features.bio.core.request import BioRequest, BioRow
from repo.features.bio.rendering.svg.layout import BioLayoutConfig, build_layout


def _request(*rows: BioRow) -> BioRequest:
    return BioRequest(token="token", username="isaac", title="isaac", rows=rows, output_mode="vector")


def test_layout_single_row_respects_min_width() -> None:
    layout = build_layout(_request(BioRow(label="age", value="22")))
    assert layout.box_width >= BioLayoutConfig().min_box_width
    assert len(layout.rows) == 1


def test_padding_matches_config_on_every_side() -> None:
    cfg = BioLayoutConfig()
    layout = build_layout(_request(
        BioRow(label="location", value="toronto, ca"),
        BioRow(label="fav anime", value="steins;gate"),
    ))

    left = layout.title_x - layout.box_x
    content_right = layout.value_x + len("steins;gate") * cfg.char_width
    right = (layout.box_x + layout.box_width) - content_right
    assert left == pytest.approx(cfg.padding_left)
    assert right == pytest.approx(cfg.padding_right)

    top = layout.title_y - layout.box_y
    bottom = (layout.box_y + layout.box_height) - layout.rows[-1].y
    assert top == pytest.approx(cfg.padding_top + cfg.line_height / 2)
    assert bottom == pytest.approx(cfg.padding_bottom + cfg.line_height / 2)


def test_columns_are_shared_across_rows() -> None:
    layout = build_layout(_request(
        BioRow(label="age", value="22"),
        BioRow(label="fav anime", value="steins;gate"),
    ))
    assert {line.label.x for row in layout.rows for line in row.lines if line.label} == {layout.label_x}
    assert {line.prefix.x for row in layout.rows for line in row.lines if line.prefix} == {layout.prefix_x}
    assert {line.value.x for row in layout.rows for line in row.lines} == {layout.value_x}
    assert layout.label_x < layout.prefix_x < layout.value_x


def test_tree_trunk_spans_title_to_last_branch() -> None:
    cfg = BioLayoutConfig()
    layout = build_layout(_request(BioRow(label="a", value="1"), BioRow(label="b", value="2")))
    # trunk is indented one cell in from the title, under the centre of cell 1
    assert layout.trunk_x == pytest.approx(layout.title_x + 1.5 * cfg.char_width, abs=0.5)
    assert layout.trunk_x < layout.branch_end_x < layout.label_x
    assert layout.title_y < layout.trunk_top_y < layout.rows[0].y
    assert layout.trunk_bottom_y == pytest.approx(layout.rows[-1].y + BioLayoutConfig().branch_y_offset, abs=0.5)


def test_wrapped_rows_grow_the_box_and_keep_value_column() -> None:
    cfg = BioLayoutConfig(max_value_chars=12)
    long_value = "distributed systems and observability"
    layout = build_layout(_request(BioRow(label="learning", value=long_value), BioRow(label="x", value="y")), cfg)

    first = layout.rows[0]
    assert len(first.lines) > 1
    assert all(line.value.x == layout.value_x for line in first.lines)
    assert first.lines[1].label is None and first.lines[1].prefix is None
    assert layout.rows[1].y > first.lines[-1].y


def test_right_aligned_values_anchor_at_their_own_column_edge() -> None:
    layout = build_layout(_request(
        BioRow(label="location", value="toronto, ca"),
        BioRow(label="age", value="22", align="right"),
    ))
    value = layout.rows[1].lines[0].value
    assert value.anchor == "end"
    assert value.x == pytest.approx(layout.value_x + 2 * BioLayoutConfig().char_width)


def test_layout_config_validation_rejects_invalid_values() -> None:
    with pytest.raises(ValueError, match="char_width must be positive"):
        BioLayoutConfig(char_width=0)
    with pytest.raises(ValueError, match="max_value_chars"):
        BioLayoutConfig(max_value_chars=3)
