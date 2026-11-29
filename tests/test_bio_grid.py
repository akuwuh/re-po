from __future__ import annotations

from repo.features.bio.core.request import BioRequest, BioRow
from repo.features.bio.rendering.grid import build_grid, display_width, pad_cells, wrap_cells


def _request(*rows: BioRow, title: str = "isaac") -> BioRequest:
    return BioRequest(token="t", username="isaac", title=title, rows=rows)


def test_display_width_counts_wide_and_combining_characters() -> None:
    assert display_width("abc") == 3
    assert display_width("日本") == 4
    assert display_width("é") == 1  # e + combining acute
    assert pad_cells("日本", 6) == "日本  "
    assert pad_cells("7", 3, "right") == "  7"


def test_wrap_cells_breaks_on_words_and_hard_splits_long_words() -> None:
    assert wrap_cells("short", 10) == ["short"]
    assert wrap_cells("one two three four", 9) == ["one two", "three", "four"]
    assert wrap_cells("abcdefghij", 4) == ["abcd", "efgh", "ij"]
    assert wrap_cells("anything", 0) == ["anything"]


def test_columns_align_to_widest_label_and_prefix() -> None:
    grid = build_grid(_request(
        BioRow(label="age", value="22"),
        BioRow(label="fav anime", value="steins;gate", prefix="=> "),
    ))

    assert grid.tree_col == 1
    assert grid.label_col == 4  # 1 indent + "├─ "
    assert grid.label_width == len("fav anime")
    assert grid.prefix_col == 4 + 9 + 3  # default gap of 3 after the widest label
    assert grid.value_col == grid.prefix_col + 3
    assert grid.width == grid.value_col + len("steins;gate")


def test_row_pad_widens_the_shared_gap_only() -> None:
    grid = build_grid(_request(BioRow(label="a", value="1", pad=6), BioRow(label="bb", value="2")))
    assert grid.prefix_col == 4 + 2 + 6


def test_long_values_wrap_into_continuation_lines() -> None:
    grid = build_grid(
        _request(BioRow(label="role", value="aaaa bbbb cccc"), BioRow(label="x", value="y")),
        max_value_cells=9,
    )

    assert [(line.label, line.value, line.is_first) for line in grid.lines] == [
        ("role", "aaaa bbbb", True),
        ("", "cccc", False),
        ("x", "y", True),
    ]
    assert grid.line_count == 4


def test_right_aligned_values_align_to_each_other() -> None:
    grid = build_grid(_request(
        BioRow(label="a", value="a much longer left aligned value"),
        BioRow(label="b", value="7", align="right"),
        BioRow(label="c", value="1234", align="right"),
    ))
    assert grid.right_value_width == 4
