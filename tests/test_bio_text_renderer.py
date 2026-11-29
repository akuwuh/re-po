from __future__ import annotations

from repo.features.bio.core.request import BioRequest, BioRow
from repo.features.bio.rendering.grid import display_width
from repo.features.bio.rendering.text import render_content_lines, render_text_lines


def _request(*rows: BioRow) -> BioRequest:
    return BioRequest(token="token", username="isaac", title="isaac", rows=rows, output_mode="text")


def test_content_lines_form_an_aligned_tree() -> None:
    lines = render_content_lines(_request(
        BioRow(label="age", value="22"),
        BioRow(label="location", value="toronto"),
        BioRow(label="learning", value="infra"),
    ))
    assert lines == [
        "isaac",
        " ├─ age        // 22",
        " ├─ location   // toronto",
        " └─ learning   // infra",
    ]


def test_boxed_card_has_back_box_and_uniform_width() -> None:
    lines = render_text_lines(_request(BioRow(label="age", value="22")))
    assert lines == [
        "┌─────────────────────┐  ",
        "│  isaac              ├─┐",
        "│   └─ age   // 22    │ │",
        "└┬────────────────────┘ │",
        " └──────────────────────┘",
    ]
    assert len({display_width(line) for line in lines}) == 1


def test_alignment_prefix_and_wrapping() -> None:
    lines = render_content_lines(_request(
        BioRow(label="short", value="x", prefix="// "),
        BioRow(label="n", value="123", align="right", prefix="=> "),
        BioRow(label="long", value=" ".join(["word"] * 12)),
    ))
    assert lines[1] == " ├─ short   // x"
    assert lines[2] == " ├─ n       => 123"
    assert lines[3].startswith(" └─ long    // word")
    # continuation stays in the value column (1 indent + 3 tree + 5 label + 3 gap + 3 prefix)
    assert lines[4] == " " * 15 + "word word word word"
