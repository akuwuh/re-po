from __future__ import annotations

import xml.etree.ElementTree as ET

from repo.features.bio.core.request import BioRequest, BioRow
from repo.features.bio.rendering.svg.renderer import render_svg

NS = "{http://www.w3.org/2000/svg}"


def _request() -> BioRequest:
    return BioRequest(
        token="token",
        username="isaac",
        title="isaac",
        rows=(
            BioRow(label="age", value="22"),
            BioRow(label="location", value="toronto & <ca>", align="right", pad=2),
        ),
    )


def test_svg_renderer_emits_well_formed_structure() -> None:
    svg = render_svg(_request(), "light")
    root = ET.fromstring(svg)  # escaping keeps it valid XML

    assert root.get("viewBox") == f"0 0 {root.get('width')} {root.get('height')}"
    assert root.find(f"{NS}g[@id='boxes']") is not None
    assert len(root.findall(f".//{NS}rect")) == 1
    texts = [t.text for t in root.iter(f"{NS}text")]
    assert texts == ["isaac", "age", "//", "22", "location", "//", "toronto & <ca>"]
    assert len(root.findall(f".//{NS}path")) == 1  # whole tree is one path


def test_tree_path_has_one_branch_per_row_and_joins_the_last() -> None:
    svg = render_svg(_request(), "dark")
    d = ET.fromstring(svg).find(f".//{NS}path").get("d")
    assert d.count("M") == 2
    assert "V" in d.split("M")[-1]  # trunk drawn into the last branch (└)


def test_svg_renderer_uses_languages_card_palette() -> None:
    assert "#000000" in render_svg(_request(), "light")
    assert "#FFFFFF" in render_svg(_request(), "dark")
    assert "Courier New" in render_svg(_request(), "dark")
