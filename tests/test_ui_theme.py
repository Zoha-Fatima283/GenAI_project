import re

import pytest

from securespec.ui import theme

HOSTILE = '<img src=x onerror=alert(1)> "quoted" <script>x</script> [l](http://evil) &amp;'


def test_stat_card_escapes_every_text_field():
    h = theme.stat_card(HOSTILE, HOSTILE, HOSTILE, HOSTILE, tone="mint")
    assert "<img" not in h and "<script" not in h
    assert "&lt;img" in h and "&quot;quoted&quot;" in h


def test_unknown_tone_falls_back_and_cannot_inject_css():
    h = theme.stat_card("t", 1, tone='red;background:url(//evil)')
    assert "evil" not in h and theme.TONES["grey"][0] in h


@pytest.mark.parametrize("fill,expected", [(0.5, "50%"), (7, "100%"), (-3, "0%"), (float("nan"), "0%"), ("<x>", "0%")])
def test_progress_fill_is_clamped(fill, expected):
    assert f"width:{expected}" in theme.stat_card("t", 1, fill=fill)


def test_no_progress_line_without_fill():
    assert "si-bar-fill" not in theme.stat_card("t", 1)


def test_top_bar_escapes_and_shows_state():
    on, off = theme.top_bar("<b>x</b>", "s", True), theme.top_bar("t", "s", False)
    assert "&lt;b&gt;" in on and "<b>" not in on and "Service online" in on and "si-dot" in on
    assert "Service offline" in off and "si-dot" not in off


def test_donut_total_and_slices():
    h = theme.donut({"Satisfied": 3, "Violated": 1, "Insufficient Evidence": 0})
    assert ">4</text>" in h and h.count("stroke-dasharray") == 2          # zero slice is not drawn
    assert "Satisfied 3" in h and theme.DONUT_COLOURS["Violated"] in h


def test_empty_or_hostile_donut_is_a_grey_ring_with_escaped_legend():
    h = theme.donut({})
    assert ">0</text>" in h and h.count("stroke-dasharray") == 0
    h = theme.donut({HOSTILE: 2, "Satisfied": -5}, centre_label=HOSTILE)
    assert "<img" not in h and "<script" not in h and ">2</text>" in h


def test_panel_escapes_its_title_but_keeps_inner_html():
    h = theme.panel(HOSTILE, "<svg></svg>")
    assert "<svg></svg>" in h and "<img" not in h


def test_css_is_a_single_style_block_with_no_remote_urls():
    assert theme.CSS.strip().startswith("<style>") and theme.CSS.strip().endswith("</style>")
    assert not re.search(r"https?://|@import|url\(", theme.CSS)
