"""Look and feel: mint background, one rounded panel, pastel stat cards, pill navigation, rose accent (buttons, active step, links).
The accent is only an interface colour. Verdicts keep their own colours (red, amber, mint) AND their text labels and icons.

SECURITY: this is the only module that produces HTML for st.markdown(unsafe_allow_html=True). Every value that goes into
a card is passed through html.escape and cards accept only short strings and numbers, so no text written by a model or by
a code author can add markup, links or images to the page. CSS is a constant."""
import html
import math

MINT = "#7FCB9F"
MINT_DARK = "#4FB985"
PANEL = "#E9EEF5"
INK = "#14171F"
ACCENT = "#E11D48"          # THE accent (rose): fills and borders: primary buttons, active step and nav pill, checkboxes, focus ring, chart.
                            # White text on it is 4.70:1. Change the accent here; config.toml primaryColor must carry the same value (tested).
ACCENT_HOVER = "#A5133A"    # hover of primary buttons (darker); white text on it is 7.6:1
ACCENT_TEXT = "#9F1239"     # the accent as SMALL TEXT (links, active step label, IDs): #E11D48 itself is only 4.0:1 on the panel, this is 6.9:1
ACCENT_SOFT = "#FFE4E6"     # pale tint behind the "Step n of 4" pill (ACCENT_TEXT on it is 6.6:1)
# All three accent colours must stay clearly different from every verdict colour, see tests/test_ui_theme.py (minimum distance 20).
MUTED = "#566075"           # secondary text: 6.3:1 on white, 5.4:1 on the panel (the old #6B7385 was 4.1:1 on the panel)
STEPS = ("Analyse", "Confirm", "Verify", "Report")
TONES = {  # card background, accent
    "grey": ("#E3E7EE", "#566075"),
    "mint": ("#DDF1E5", "#1B6F46"),
    "blue": ("#D6DFF3", "#34509F"),
    "red": ("#F8E1E1", "#B01E1E"),
    "amber": ("#FBEFD3", "#7A4E08"),
}
DONUT_COLOURS = {"Satisfied": "#7FCB9F", "Insufficient Evidence": "#C9D3EE", "Violated": "#14171F"}

CSS = f"""
<style>
.stApp {{ background: {MINT}; }}
header[data-testid="stHeader"], footer, #MainMenu {{ visibility: hidden; height: 0; }}
.block-container {{ background: {PANEL}; border-radius: 28px; padding: 1.6rem 2.2rem 2.4rem; margin: 2.2rem auto;
    max-width: 1180px; box-shadow: 0 18px 50px rgba(20, 60, 40, .18); }}
h1, h2, h3 {{ color: {INK}; letter-spacing: -.01em; }}
h2 {{ font-size: 1.6rem !important; padding-top: .4rem; }}
h3 {{ font-size: 1.15rem !important; }}
a {{ color: {ACCENT_TEXT}; }}
/* readable line width and plain-text blocks: st.text keeps the model's text inert, so let it wrap like prose instead of one long line */
[data-testid="stText"] {{ font-family: inherit; white-space: pre-wrap; overflow-wrap: anywhere; max-width: 80ch; line-height: 1.5; }}
[data-testid="stCaptionContainer"], [data-testid="stMarkdownContainer"] p {{ max-width: 80ch; }}
[data-testid="stCaptionContainer"] {{ color: {MUTED}; }}
:focus-visible {{ outline: 2px solid {ACCENT}; outline-offset: 2px; }}
/* top bar */
.si-bar {{ display: flex; align-items: flex-start; justify-content: space-between; flex-wrap: wrap; gap: .6rem 1.5rem;
    margin: .6rem 0 1.4rem; }}
.si-brand {{ min-width: 0; }}
.si-title {{ font-weight: 800; font-size: clamp(1.9rem, 1.2rem + 2.4vw, 2.6rem); line-height: 1.1; letter-spacing: -.02em; color: {INK};
    white-space: nowrap; }}
.si-title .si-q {{ color: {ACCENT}; }}
.si-tagline {{ margin-top: .45rem; font-weight: 400; font-size: .95rem; line-height: 1.4; color: {MUTED}; max-width: 46ch; }}
.si-pill {{ display: inline-flex; align-items: center; gap: .45rem; background: {INK}; color: #fff; border-radius: 999px;
    padding: .45rem 1rem; font-size: .8rem; font-weight: 600; }}
.si-dot {{ width: .5rem; height: .5rem; border-radius: 50%; background: {MINT}; display: inline-block; }}
/* pill navigation (st.radio, horizontal) */
div[data-testid="stRadioGroup"] {{ background: #fff; border-radius: 999px; padding: .25rem; gap: .15rem; display: inline-flex;
    box-shadow: 0 2px 10px rgba(20, 30, 60, .06); }}
label[data-testid="stRadioOption"] {{ border-radius: 999px; padding: .3rem 1.1rem; margin: 0; cursor: pointer; }}
label[data-testid="stRadioOption"] > div > div:first-child {{ display: none; }}
label[data-testid="stRadioOption"][data-selected="true"] {{ background: {ACCENT}; }}
label[data-testid="stRadioOption"][data-selected="true"] p {{ color: #fff; }}
/* cards */
.si-card {{ border-radius: 22px; padding: 1.1rem 1.3rem; min-height: 8.2rem; margin-bottom: 1rem; }}
.si-card .t {{ font-size: .85rem; font-weight: 600; color: {INK}; display: flex; justify-content: space-between; }}
.si-card .v {{ font-size: 2.6rem; font-weight: 700; line-height: 1.1; color: {INK}; margin-top: .5rem; }}
.si-card .u {{ font-size: .85rem; font-weight: 500; color: {MUTED}; margin-left: .35rem; }}
.si-card .s {{ font-size: .8rem; font-weight: 500; margin-top: .6rem; }}
.si-bar-track {{ height: 4px; border-radius: 4px; background: rgba(20, 30, 60, .1); margin-top: .7rem; overflow: hidden; }}
.si-bar-fill {{ height: 100%; border-radius: 4px; }}
.si-panel {{ background: #fff; border-radius: 22px; padding: 1rem 1.3rem; }}
.si-panel .t {{ font-size: .85rem; font-weight: 600; color: {INK}; margin-bottom: .4rem; }}
.si-legend {{ display: flex; gap: 1rem; font-size: .78rem; color: {MUTED}; flex-wrap: wrap; justify-content: center; }}
.si-legend i {{ display: inline-block; width: .55rem; height: .55rem; border-radius: 50%; margin-right: .3rem; }}
/* buttons, expanders, inputs */
.stButton > button, .stDownloadButton > button {{ border-radius: 999px; border: 1px solid #cdd5e2; background: #fff; color: {INK};
    font-weight: 600; padding: .35rem 1.2rem; }}
.stButton > button[kind="primary"] {{ background: {ACCENT}; color: #fff; border-color: {ACCENT}; }}
.stButton > button:hover, .stDownloadButton > button:hover {{ border-color: {ACCENT}; color: {ACCENT_TEXT}; }}
.stButton > button[kind="primary"]:hover {{ background: {ACCENT_HOVER}; border-color: {ACCENT_HOVER}; color: #fff; }}
/* white rounded cards: containers created with key="si_..." (Streamlit adds the class st-key-si_...) */
[class*="st-key-si_"] {{ background: #fff; border: none !important; border-radius: 22px; padding: 1rem 1.3rem; }}
div[data-testid="stExpander"] {{ background: #fff; border-radius: 18px; border: none; box-shadow: 0 2px 10px rgba(20, 30, 60, .05); }}
div[data-testid="stExpander"] details {{ border: none; }}
textarea, input {{ border-radius: 14px !important; }}
/* step indicator: number + word + "Step n of 4", so the active step never relies on colour alone */
.si-steps {{ display: flex; flex-wrap: wrap; align-items: center; gap: .5rem .9rem; margin: .2rem 0 .8rem; }}
.si-step {{ display: inline-flex; align-items: center; gap: .45rem; font-size: .85rem; color: {MUTED}; }}
.si-step b {{ display: inline-flex; align-items: center; justify-content: center; width: 1.5rem; height: 1.5rem; border-radius: 50%;
    border: 2px solid #b8c0d0; font-size: .75rem; color: {MUTED}; background: #fff; }}
.si-step.is-done b {{ background: {ACCENT_SOFT}; border-color: {ACCENT}; color: {ACCENT_TEXT}; }}
.si-step.is-active {{ color: {ACCENT_TEXT}; font-weight: 700; }}
.si-step.is-active b {{ background: {ACCENT}; border-color: {ACCENT}; color: #fff; }}
.si-stepcount {{ margin-left: auto; font-size: .78rem; font-weight: 600; color: {ACCENT_TEXT}; background: {ACCENT_SOFT}; border-radius: 999px;
    padding: .2rem .7rem; }}
/* requirement cards on the confirm screen (containers created with key="rq_...") */
[class*="st-key-rq_"] {{ background: #fff; border-radius: 16px; padding: .7rem 1rem; margin-bottom: .5rem; border-left: 4px solid {ACCENT}; }}
[class*="st-key-rq_"][class*="rec"] {{ border-left-color: #b8c0d0; }}
[class*="st-key-id_"] [data-testid="stText"] {{ font-weight: 700; font-size: .85rem; color: {ACCENT_TEXT}; }}
[class*="st-key-mu_"] [data-testid="stText"] {{ font-size: .8rem; color: {MUTED}; }}
/* the confirm bar stays in view at the bottom while the list scrolls (it simply sits under the list when the list is short) */
.st-key-si_confirmbar {{ position: sticky; bottom: .6rem; z-index: 20; border: 1px solid {ACCENT} !important; box-shadow: 0 10px 30px rgba(20, 30, 60, .18); }}
div[data-testid="stAlert"] {{ border-radius: 16px; }}
</style>
"""


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _tone(tone: str) -> tuple[str, str]:
    return TONES.get(tone, TONES["grey"])


def steps(current: int, labels: tuple[str, ...] = STEPS) -> str:
    """Step indicator. `current` is a 1-based int (clamped); labels are constants of this module, never user or model text."""
    n = len(labels)
    cur = current if isinstance(current, int) and not isinstance(current, bool) else 1
    cur = min(n, max(1, cur))
    items = []
    for i, lab in enumerate(labels, start=1):
        state = "is-done" if i < cur else "is-active" if i == cur else ""
        mark = "&#10003;" if i < cur else str(i)
        aria = ' aria-current="step"' if i == cur else ""
        items.append(f'<span class="si-step {state}"{aria}><b>{mark}</b>{_e(lab)}</span>')
    return f'<div class="si-steps">{"".join(items)}<span class="si-stepcount">Step {cur} of {n}</span></div>'


def top_bar(title: str, subtitle: str, online: bool) -> str:
    dot = '<span class="si-dot"></span>' if online else ""
    status = "Service online" if online else "Service offline"
    name = _e(title)
    if name.endswith("?"):
        name = f'{name[:-1]}<span class="si-q">?</span>'          # the only accent in the title: its question mark
    return (f'<div class="si-bar"><div class="si-brand"><div class="si-title" role="heading" aria-level="1">🛡️ {name}</div>'
            f'<div class="si-tagline">{_e(subtitle)}</div></div>'
            f'<span class="si-pill" role="status">{dot}{_e(status)}</span></div>')


def stat_card(title: str, value: object, unit: str = "", note: str = "", tone: str = "grey", fill: float | None = None) -> str:
    """fill is 0..1 and draws the thin progress line; out-of-range or NaN values are clamped, never trusted."""
    bg, accent = _tone(tone)
    bar = ""
    if fill is not None:
        f = 0.0 if not isinstance(fill, int | float) or math.isnan(fill) else min(1.0, max(0.0, float(fill)))
        bar = f'<div class="si-bar-track"><div class="si-bar-fill" style="width:{f * 100:.0f}%;background:{accent}"></div></div>'
    unit_html = f'<span class="u">{_e(unit)}</span>' if unit else ""
    note_html = f'<div class="s" style="color:{accent}">{_e(note)}</div>' if note else ""
    return (f'<div class="si-card" style="background:{bg}"><div class="t"><span>{_e(title)}</span></div>'
            f'<div class="v">{_e(value)}{unit_html}</div>{bar}{note_html}</div>')


def panel(title: str, inner_html: str) -> str:
    """inner_html must come from this module (donut, legend), never from user or model text."""
    return f'<div class="si-panel"><div class="t">{_e(title)}</div>{inner_html}</div>'


def donut(parts: dict[str, int], centre_label: str = "Total") -> str:
    """SVG ring. Slices are drawn with stroke-dasharray; an empty set draws a grey ring."""
    total = sum(max(0, int(v)) for v in parts.values())
    r, c = 52, 2 * math.pi * 52
    rings, offset = [], 0.0
    for name, v in parts.items():
        v = max(0, int(v))
        if not total or not v:
            continue
        length = c * v / total
        colour = DONUT_COLOURS.get(name, "#A9B2C6")
        rings.append(f'<circle cx="70" cy="70" r="{r}" fill="none" stroke="{colour}" stroke-width="18" '
                     f'stroke-dasharray="{length:.2f} {c - length:.2f}" stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 70 70)"/>')
        offset += length
    base = f'<circle cx="70" cy="70" r="{r}" fill="none" stroke="#E3E7EE" stroke-width="18"/>'
    svg = (f'<svg viewBox="0 0 140 140" width="150" height="150" role="img" aria-label="{_e(centre_label)}: {total}">{base}{"".join(rings)}'
           f'<text x="70" y="70" text-anchor="middle" font-size="26" font-weight="700" fill="{INK}">{total}</text>'
           f'<text x="70" y="88" text-anchor="middle" font-size="9" fill="{MUTED}">{_e(centre_label)}</text></svg>')
    legend = "".join(f'<span><i style="background:{DONUT_COLOURS.get(k, "#A9B2C6")}"></i>{_e(k)} {max(0, int(v))}</span>'
                     for k, v in parts.items())
    return f'<div style="text-align:center">{svg}</div><div class="si-legend">{legend}</div>'
