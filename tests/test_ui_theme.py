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


# ---------------------------------------------------------------- rose accent and step indicator
def test_steps_marks_done_active_and_counts_without_relying_on_colour():
    h = theme.steps(3)
    assert "Step 3 of 4" in h and h.count("is-done") == 2 and h.count("is-active") == 1 and h.count('aria-current="step"') == 1
    assert "&#10003;" in h                                   # a tick, not only a colour, marks a finished step
    assert all(label in h for label in theme.STEPS)


@pytest.mark.parametrize("bad", [0, -4, 99, None, "<script>", 2.5, True])
def test_steps_clamps_any_input(bad):
    h = theme.steps(bad)                                       # never raises, never echoes the input
    assert "<script" not in h and "Step " in h and h.count("is-active") == 1


def _lab(h: str) -> tuple[float, float, float]:
    """sRGB hex -> CIE L*a*b* (D65), for a perceptual colour distance."""
    lin = [(c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4) for c in (int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))]
    x = (.4124 * lin[0] + .3576 * lin[1] + .1805 * lin[2]) / .95047
    y = .2126 * lin[0] + .7152 * lin[1] + .0722 * lin[2]
    z = (.0193 * lin[0] + .1192 * lin[1] + .9505 * lin[2]) / 1.08883
    f = lambda t: t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116  # noqa: E731
    return 116 * f(y) - 16, 500 * (f(x) - f(y)), 200 * (f(y) - f(z))


def _delta_e(a: str, b: str) -> float:
    return sum((p - q) ** 2 for p, q in zip(_lab(a), _lab(b), strict=True)) ** .5


MIN_DELTA_E = 20     # CIE76; below about 20 two colours are easy to confuse at a glance. The rose accent #E11D48 is 21.0 from the Violated
                     # note colour #B01E1E (it was 25 with the earlier burgundy); darkening that note to #9F1B1B would restore 25.


def test_accent_differs_from_every_verdict_colour_by_a_minimum_distance():
    verdict_colours = {c for bg, ac in theme.TONES.values() for c in (bg, ac)} | set(theme.DONUT_COLOURS.values())
    for accent in (theme.ACCENT, theme.ACCENT_HOVER, theme.ACCENT_TEXT):
        for colour in verdict_colours:
            assert _delta_e(accent, colour) >= MIN_DELTA_E, (accent, colour, round(_delta_e(accent, colour), 1))


def test_the_accent_is_one_constant_used_by_the_css_and_by_config_toml():
    from pathlib import Path
    cfg = (Path(__file__).resolve().parent.parent / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert f'primaryColor = "{theme.ACCENT}"' in cfg
    assert theme.ACCENT == "#E11D48" and theme.CSS.count(theme.ACCENT) >= 5 and 'kind="primary"' in theme.CSS
    assert theme.ACCENT_HOVER in theme.CSS and theme.ACCENT_SOFT in theme.CSS and theme.ACCENT_TEXT in theme.CSS
    assert not re.search(r"#7C3AED|#5B21B6|#6D28D9|#881337|#6B0F2C", theme.CSS, re.I)   # no leftover purple or burgundy


def _contrast(a: str, b: str) -> float:
    def lum(h: str) -> float:
        r, g, bl = (int(h.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4))
        f = lambda c: c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4  # noqa: E731
        return .2126 * f(r) + .7152 * f(g) + .0722 * f(bl)
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def test_text_colours_meet_wcag_aa_for_small_text():
    assert _contrast("#FFFFFF", theme.ACCENT) >= 4.5 and _contrast("#FFFFFF", theme.ACCENT_HOVER) >= 4.5   # white text on the primary button, also hovered
    assert _contrast(theme.ACCENT_TEXT, "#FFFFFF") >= 4.5 and _contrast(theme.ACCENT_TEXT, theme.PANEL) >= 4.5   # links, active step label
    assert _contrast(theme.ACCENT_TEXT, theme.ACCENT_SOFT) >= 4.5          # "Step n of 4" pill
    assert _contrast(theme.MUTED, "#FFFFFF") >= 4.5 and _contrast(theme.MUTED, theme.PANEL) >= 4.5
    for name, (bg, accent) in theme.TONES.items():                         # the note line on every pastel card
        assert _contrast(accent, bg) >= 4.5, name


def test_product_title_is_large_bold_dark_with_the_tagline_under_it():
    h = theme.top_bar("Ship It?", "Which security requirements does this feature need, and does the code meet them?", True)
    assert h.index("si-title") < h.index("si-tagline") < h.index("si-pill")             # title, tagline directly under, status after
    assert "🛡️ Ship It" in h and '<span class="si-q">?</span>' in h and h.count("si-q") == 1
    assert "Which security requirements does this feature need, and does the code meet them?" in h
    title_rule = re.search(r"\.si-title \{\{?([^}]*)\}", theme.CSS).group(1)
    assert "font-weight: 800" in title_rule and "clamp(" in title_rule and f"color: {theme.INK}" in title_rule
    assert theme.ACCENT not in title_rule                                                # the title text itself is near-black, not accent
    assert _contrast(theme.INK, theme.PANEL) >= 4.5 and _contrast(theme.MUTED, theme.PANEL) >= 4.5
    assert _contrast(theme.ACCENT, theme.PANEL) >= 3.0                                   # large bold "?" only: the 3:1 large-text rule
    assert re.search(r"max\(|rem", title_rule) and "2.6rem" in title_rule


def test_a_hostile_title_is_still_escaped():
    h = theme.top_bar("<img src=x onerror=1>?", "<script>x</script>", False)
    assert "<img" not in h and "<script" not in h and "Service offline" in h
