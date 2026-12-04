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


# ---------------------------------------------------------------- purple accent and step indicator
def test_steps_marks_done_active_and_counts_without_relying_on_colour():
    h = theme.steps(3)
    assert "Step 3 of 4" in h and h.count("is-done") == 2 and h.count("is-active") == 1 and h.count('aria-current="step"') == 1
    assert "&#10003;" in h                                   # a tick, not only a colour, marks a finished step
    assert all(label in h for label in theme.STEPS)


@pytest.mark.parametrize("bad", [0, -4, 99, None, "<script>", 2.5, True])
def test_steps_clamps_any_input(bad):
    h = theme.steps(bad)                                       # never raises, never echoes the input
    assert "<script" not in h and "Step " in h and h.count("is-active") == 1


def test_purple_is_the_interface_accent_but_not_a_verdict_colour():
    assert theme.PURPLE == "#7C3AED"
    assert theme.PURPLE in theme.CSS and 'kind="primary"' in theme.CSS
    verdict_colours = {c for k, (bg, ac) in theme.TONES.items() for c in (bg, ac)} | set(theme.DONUT_COLOURS.values())
    purples = {theme.PURPLE.upper(), theme.PURPLE_DARK.upper(), theme.PURPLE_SOFT.upper()}
    assert not purples & {c.upper() for c in verdict_colours}                  # no verdict card or donut slice uses purple


def _contrast(a: str, b: str) -> float:
    def lum(h: str) -> float:
        r, g, bl = (int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
        f = lambda c: c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4  # noqa: E731
        return .2126 * f(r) + .7152 * f(g) + .0722 * f(bl)
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def test_text_colours_meet_wcag_aa_for_small_text():
    assert _contrast("#FFFFFF", theme.PURPLE) >= 4.5                       # primary button
    assert _contrast(theme.PURPLE_DARK, "#FFFFFF") >= 4.5                  # links
    assert _contrast(theme.MUTED, "#FFFFFF") >= 4.5 and _contrast(theme.MUTED, theme.PANEL) >= 4.5
    for name, (bg, accent) in theme.TONES.items():                         # the note line on every pastel card
        assert _contrast(accent, bg) >= 4.5, name
