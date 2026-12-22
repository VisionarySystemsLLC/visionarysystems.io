#!/usr/bin/env python3
"""Renders the link-preview images and the Reddit assets with the site's own fonts and mark.

    python3 tools/og.py            # essays + site card into src/assets/og and src/assets, Reddit assets into brand/,
                                   # the Substack wordmark and welcome plate into src/assets/substack

Needs Playwright with Chromium. Each image is an HTML page screenshotted at its exact size, so the type is
the self-hosted Spectral and the mark is the same SVG the site uses. Run it again whenever an essay is added;
then run build.py so docs/ picks up the new files. The Reddit assets are the profile banner and avatar for
u/VisionarySystems and the banner for r/TheVisionary.
"""
import asyncio, html, math, os, random, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import build  # noqa: E402

PORT = 8766
OG_DIR = os.path.join(ROOT, "src", "assets", "og")
BRAND_DIR = os.path.join(ROOT, "brand")
SUBSTACK_DIR = os.path.join(ROOT, "src", "assets", "substack")

NAVY, NAVY_0, NAVY_2 = "#0A1628", "#0A1020", "#132340"
GOLD, GOLD_HOT, ION, STAR, SLATE = "#FFB830", "#FFCB5C", "#5CE1FF", "#EEF2FF", "#8B9AAD"
ION_HOT, ORANGE = "#A6F0FF", "#FF8A3D"   # bright stars and the dawn, used by the subreddit banner only

CSS = f"""
@font-face {{ font-family: "Spectral"; font-weight: 300; src: url("src/assets/fonts/spectral-latin-300-normal.woff2") format("woff2"); }}
@font-face {{ font-family: "Spectral"; font-weight: 400; src: url("src/assets/fonts/spectral-latin-400-normal.woff2") format("woff2"); }}
@font-face {{ font-family: "Spectral"; font-weight: 500; src: url("src/assets/fonts/spectral-latin-500-normal.woff2") format("woff2"); }}
@font-face {{ font-family: "Spectral"; font-weight: 600; src: url("src/assets/fonts/spectral-latin-600-normal.woff2") format("woff2"); }}
@font-face {{ font-family: "Spectral SC"; font-weight: 500; src: url("src/assets/fonts/spectral-sc-latin-500-normal.woff2") format("woff2"); }}
:root {{ --star: {STAR}; --gold: {GOLD}; --gold-hot: {GOLD_HOT}; --ion: {ION}; --mark-gold: {GOLD}; }}
* {{ box-sizing: border-box; }}
html, body {{ margin: 0; }}
body {{ font-family: "Spectral", Georgia, serif; color: {STAR}; background: {NAVY}; position: relative; overflow: hidden; }}
.sky, .aurora {{ position: absolute; inset: 0; }}
.aurora {{ background: radial-gradient(50% 70% at 82% 40%, rgba(255,184,48,0.17), transparent 68%), radial-gradient(42% 60% at 6% 100%, rgba(92,225,255,0.14), transparent 68%); }}
.horizon {{ position: absolute; left: 0; right: 0; bottom: 0; width: 100%; display: block; }}
.lockup {{ display: flex; align-items: center; gap: 0.6em; }}
.lockup svg {{ display: block; }}
.wordmark {{ font-weight: 600; letter-spacing: 0.18em; text-transform: uppercase; white-space: nowrap; }}
.wordmark span {{ color: {SLATE}; font-weight: 400; }}
.caps {{ font-family: "Spectral SC", "Spectral", serif; font-weight: 500; letter-spacing: 0.1em; color: {ION}; }}
.glow {{ filter: drop-shadow(0 0 22px rgba(255,184,48,0.35)) drop-shadow(0 0 60px rgba(255,184,48,0.14)); }}
"""


def stars_svg(w, h, seed, density=9000, ion=0.10, gold=0.05, clear=0.0):
    """A seeded star field. `clear` keeps a circle at the center (a fraction of the width) empty."""
    rnd = random.Random(seed)
    n = round(w * h / density)
    out = []
    for _ in range(n):
        x, y, s = rnd.random() * w, rnd.random() * h, 0.6 + rnd.random() * 1.3
        roll = rnd.random()
        if clear and ((x - w / 2) ** 2 + (y - h / 2) ** 2) ** 0.5 < clear * w:
            continue
        if roll > 1 - gold:
            c, a = GOLD, 0.8
        elif roll > 1 - gold - ion:
            c, a = ION, 0.7
        else:
            c, a = STAR, 0.12 + rnd.random() * 0.42
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{s:.2f}" fill="{c}" fill-opacity="{a:.2f}"/>')
    return f'<svg class="sky" width="{w}" height="{h}" viewBox="0 0 {w} {h}">' + "".join(out) + "</svg>"


def constellation(w, h, pts, seed_color=STAR):
    path = " ".join(("M" if i == 0 else "L") + f" {x*w:.1f} {y*h:.1f}" for i, (x, y) in enumerate(pts))
    dots = "".join(f'<circle cx="{x*w:.1f}" cy="{y*h:.1f}" r="{1.9 if i == 2 else 1.4}" fill="{GOLD if i == 2 else (ION if i == len(pts)-1 else STAR)}" fill-opacity="0.7"/>' for i, (x, y) in enumerate(pts))
    return f'<path d="{path}" fill="none" stroke="{SLATE}" stroke-opacity="0.28" stroke-width="0.7"/>{dots}'


def horizon(height):
    """The planetary curve under the link-preview cards and the profile banner (the site itself now uses the scale)."""
    return f'''<svg class="horizon" style="height:{height}px" viewBox="0 0 1000 80" preserveAspectRatio="none" aria-hidden="true" focusable="false">
<defs><linearGradient id="hz" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5CE1FF" stop-opacity="0.11"/><stop offset="1" stop-color="#5CE1FF" stop-opacity="0"/></linearGradient></defs>
<path d="M0 80 L0 58 Q 500 -34 1000 58 L1000 80 Z" fill="url(#hz)"/>
<path d="M0 58 Q 500 -34 1000 58" fill="none" stroke="#5CE1FF" stroke-opacity="0.38" stroke-width="1" vector-effect="non-scaling-stroke"/>
</svg>'''


def lockup(mark_px, text_px, suffix):
    return (f'<div class="lockup"><svg width="{mark_px}" height="{mark_px}" viewBox="0 0 200 200" fill="none">{build.mark_body(suffix)}</svg>'
            f'<div class="wordmark" style="font-size:{text_px}px">Visionary <span>Systems</span></div></div>')


def essay_card(e, index):
    title = html.escape(e["title"])
    return f"""<!doctype html><html><head><meta charset="utf-8"><base href="http://127.0.0.1:{PORT}/"><style>{CSS}
body {{ width: 1200px; height: 630px; }}
.frame {{ position: absolute; inset: 0; padding: 56px 64px 52px; display: flex; flex-direction: column; }}
.title {{ font-weight: 500; line-height: 1.12; letter-spacing: -0.01em; max-width: 1000px; text-wrap: balance; margin-top: 22px; }}
.meta {{ margin-top: auto; display: flex; justify-content: space-between; align-items: baseline; color: {SLATE}; font-size: 24px; }}
.rule {{ position: absolute; left: 64px; right: 64px; top: 0; height: 2px; background: linear-gradient(90deg, {GOLD}, {ION}); box-shadow: 0 0 14px rgba(92,225,255,0.35); }}
</style></head><body>
<div class="aurora"></div>{stars_svg(1200, 630, 1618 + index)}{horizon(70)}
<div class="frame">
<div class="rule"></div>
{lockup(44, 20, "og")}
<div class="caps" style="font-size:24px;margin-top:64px">The Calibration Series, {build.series_no(index)}</div>
<div class="title" id="title" style="font-size:66px">{title}</div>
<div class="meta"><span>{e["date"]}</span><span>visionarysystems.io</span></div>
</div></body></html>"""


def site_card():
    return f"""<!doctype html><html><head><meta charset="utf-8"><base href="http://127.0.0.1:{PORT}/"><style>{CSS}
body {{ width: 1200px; height: 630px; }}
.frame {{ position: absolute; inset: 0; padding: 0 72px; display: grid; grid-template-columns: 300px 1fr; gap: 56px; align-items: center; }}
.tag {{ font-weight: 500; font-size: 58px; line-height: 1.1; letter-spacing: -0.01em; margin-top: 18px; text-wrap: balance; }}
.sub {{ color: {SLATE}; font-size: 24px; margin-top: 26px; }}
</style></head><body>
<div class="aurora"></div>{stars_svg(1200, 630, 1618)}{horizon(70)}
<div class="frame">
<svg class="glow" width="300" height="300" viewBox="0 0 200 200" fill="none">{build.mark_body("og")}</svg>
<div>
<div class="wordmark" style="font-size:30px">Visionary <span>Systems</span></div>
<div class="tag">What tests can and can't tell you.</div>
<div class="sub">The Visionary Psychometric Scan, in beta calibration, and The Visionary, coming in 2027.</div>
</div></div></body></html>"""


def reddit_banner(w=1600, h=480, mark=124, text=58):
    """Profile banner. 1600x480 (10:3) is what the new profile page shows whole; the lockup sits in the
    middle band so a wider surface that crops top and bottom (5:1) still keeps it."""
    left = constellation(w, h, [(0.05, 0.18), (0.11, 0.36), (0.16, 0.30), (0.20, 0.52), (0.17, 0.74)])
    right = constellation(w, h, [(0.95, 0.20), (0.90, 0.34), (0.85, 0.30), (0.80, 0.54), (0.84, 0.76)])
    return f"""<!doctype html><html><head><meta charset="utf-8"><base href="http://127.0.0.1:{PORT}/"><style>{CSS}
body {{ width: {w}px; height: {h}px; background: {NAVY}; }}
.aurora {{ background: radial-gradient(28% 90% at 50% 50%, rgba(255,184,48,0.10), transparent 70%), radial-gradient(30% 80% at 4% 100%, rgba(92,225,255,0.10), transparent 70%), radial-gradient(30% 80% at 96% 100%, rgba(92,225,255,0.08), transparent 70%); }}
.frame {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; }}
.wordmark {{ letter-spacing: 0.2em; }}
</style></head><body>
<div class="aurora"></div>{stars_svg(w, h, 2718, density=8000, ion=0.09, gold=0.05)}
<svg class="sky" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{left}{right}</svg>
{horizon(round(h / 6))}
<div class="frame">{lockup(mark, text, "rb")}</div>
</body></html>"""


def reddit_avatar():
    return f"""<!doctype html><html><head><meta charset="utf-8"><base href="http://127.0.0.1:{PORT}/"><style>{CSS}
body {{ width: 512px; height: 512px; background: {NAVY_0}; }}
.frame {{ position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; }}
</style></head><body>
{stars_svg(512, 512, 3141, density=12000, ion=0.14, gold=0.06, clear=0.3)}
<div class="frame"><svg class="glow" width="372" height="372" viewBox="0 0 200 200" fill="none">{build.mark_body("ra")}</svg></div>
</body></html>"""


# ---- The subreddit banner (r/TheVisionary) -----------------------------------------------------------------------
# Design units are Reddit's 1x banner: 1072 x 128 on desktop and 1080 x 128 in the apps. It is drawn at SUB_SCALE
# css px per unit, so the files are exactly twice Reddit's stated minimums.
SUB_SCALE = 2


def _n(v):
    """A short number for markup."""
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return s if s != "-0" else "0"


def _glow(uid, color, peak, n=10):
    """A radial gradient that falls off smoothly to nothing, so a glow has no visible edge."""
    stops = "".join(f'<stop offset="{i / n:.3f}" stop-color="{color}" stop-opacity="{peak * math.cos(math.pi * i / (2 * n)) ** 2:.4f}"/>'
                    for i in range(n + 1))
    return f'<radialGradient id="{uid}">{stops}</radialGradient>'


def _mix(c0, c1, t):
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (c0, c1))
    return "#" + "".join(f"{round(a[i] + (b[i] - a[i]) * t):02X}" for i in range(3))


def _starfield(w, seed, n, prob, keep_clear, y_max):
    """Seeded stars above y_max. `prob(x, y)` thins them by place; nothing lands inside a `keep_clear` box."""
    rnd = random.Random(seed)
    out = []
    for _ in range(n):
        x, y, r = rnd.random() * w, rnd.random() * y_max, 0.3 + rnd.random() ** 2 * 0.85
        roll, keep, a = rnd.random(), rnd.random(), 0.2 + rnd.random() * 0.55
        if keep > prob(x, y) or any(x0 <= x <= x1 and y0 <= y <= y1 for x0, y0, x1, y1 in keep_clear):
            continue
        c = STAR
        if roll > 0.93:
            c, a = GOLD_HOT, 0.9
        elif roll > 0.72:
            c, a = ION, min(0.95, a + 0.2)
        out.append(f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(r)}" fill="{c}" fill-opacity="{_n(a)}"/>')
    return "".join(out)


def _glint(x, y, size, color, halo_id):
    """A bright star: soft halo, core, and a four-point flare."""
    return (f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(size * 2.6)}" fill="url(#{halo_id})"/>'
            f'<path d="M {_n(x - size * 2.4)} {_n(y)} H {_n(x + size * 2.4)} M {_n(x)} {_n(y - size * 2.4)} V {_n(y + size * 2.4)}" '
            f'stroke="{color}" stroke-opacity="0.55" stroke-width="0.35" stroke-linecap="round"/>'
            f'<circle cx="{_n(x)}" cy="{_n(y)}" r="{_n(size * 0.55)}" fill="{STAR}"/>')


def subreddit_banner_markup(mobile=False):
    """The r/TheVisionary banner, "Past the Scale": an instrument scale along the horizon that stops at a gold tick, the
    observer standing past the end of it at dawn, and the mark in the sky on the telescope's line of sight.

    Returns the size in design units and the markup, which carries its own inline styles and one SVG with literal
    colors, so the same markup can be shown outside this page. On desktop the lower-left corner stays quiet because
    the community avatar overlaps it.

    The mobile version is laid out for the Reddit app, which shows only the middle two fifths of the file at full
    height (about 447 of its 1080 units on a 393 pt phone), under the status bar and its own floating buttons. So it
    has no tagline, a small nameplate in the gap between the back button and the action buttons, and the scale below
    the buttons. The observer stays right of what a phone shows and appears on wider screens."""
    S = SUB_SCALE
    W, H = (1080, 128) if mobile else (1072, 128)
    uid = "sm" if mobile else "sd"
    if mobile:
        base, x_end = 121.5, 800        # the horizon (the scale's spine) and where the scale stops: just right of what a phone shows
        fs, name_cx, name_base, name_glow = 26, 472, 100.0, 7
        tick_h, dawn_rx = (8, 5, 0), 230
    else:
        base, x_end = 108.0, 876
        fs, name_cx, name_base, name_glow = 66, W / 2, 69.0, 12
        tick_h, dawn_rx = (11, 7, 4), 205
    step = (x_end - 130) / 75           # one tick
    k = 0.42                            # the observer's size against the kit's drawing
    fx0, fy0 = x_end + 15 - 92 * k, base - 212 * k
    tube = (fx0 + 272 * k, fy0 + 77 * k)                      # the telescope's upper end
    mk = (tube[0] + 0.7028 * 23, tube[1] - 0.7114 * 23)      # the mark, on the line of sight
    halo_r = min(mk[1] - 3, 33)                              # the whole halo stays inside the frame

    # The nameplate is Spectral Light, as on the site's page titles: fs is its size, name_cx its centre, name_base its baseline.
    name_top = name_base - 0.80 * fs    # Spectral's ascent is 1.06 em and its descent 0.46, so the baseline sits 0.80 em down a 1 em line
    name_w = 6.08 * fs
    keep_clear = [(name_cx - name_w / 2 - 10, name_base - 0.75 * fs - 12, name_cx + name_w / 2 + 10, name_base + 0.24 * fs + 3),
                  (fx0 + 32, fy0 + 26, fx0 + 122, base), (mk[0] - 13, mk[1] - 18, mk[0] + 13, mk[1] + 18)]
    if not mobile:
        keep_clear.append((140, 26, W / 2 - name_w / 2 - 10, 86))    # the tagline, and the gap between it and the nameplate

    # Light: a night sky over a darker ground, ion along the measured scale and high in the sky, and a warm dawn
    # where the scale ends. The dawn hugs the horizon so that orange and ion do not mix into grey.
    defs = (f'<linearGradient id="sky-{uid}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="{H}">'
            f'<stop offset="0" stop-color="#070D1B"/><stop offset="{base / H * 0.62:.3f}" stop-color="{NAVY}"/><stop offset="{base / H:.4f}" stop-color="#0E1F3A"/>'
            f'<stop offset="{base / H + 0.001:.4f}" stop-color="#080F1E"/><stop offset="1" stop-color="#060B17"/></linearGradient>'
            + _glow(f"ion-{uid}", ION, 0.21) + _glow(f"ionlow-{uid}", ION, 0.19) + _glow(f"dawn-{uid}", ORANGE, 0.72) + _glow(f"core-{uid}", GOLD_HOT, 0.78)
            + _glow(f"halo-{uid}", GOLD, 0.36) + _glow(f"gl-{uid}", ION_HOT, 0.5) + _glow(f"gw-{uid}", GOLD_HOT, 0.5)
            + f'<clipPath id="up-{uid}"><rect x="0" y="0" width="{W}" height="{_n(base)}"/></clipPath>'
            f'<clipPath id="dn-{uid}"><rect x="0" y="{_n(base)}" width="{W}" height="{_n(H - base)}"/></clipPath>'
            f'<linearGradient id="sp-{uid}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{x_end}" y2="0">'
            f'<stop offset="0" stop-color="{ION}" stop-opacity="0"/><stop offset="0.2" stop-color="{ION}" stop-opacity="0.75"/>'
            f'<stop offset="0.86" stop-color="{ION}" stop-opacity="0.95"/><stop offset="1" stop-color="{GOLD_HOT}" stop-opacity="1"/></linearGradient>'
            f'<linearGradient id="streak-{uid}" gradientUnits="userSpaceOnUse" x1="{_n(x_end - 150)}" y1="0" x2="{_n(x_end + 150)}" y2="0">'
            f'<stop offset="0" stop-color="{GOLD_HOT}" stop-opacity="0"/><stop offset="0.5" stop-color="{GOLD_HOT}" stop-opacity="0.9"/><stop offset="1" stop-color="{GOLD_HOT}" stop-opacity="0"/></linearGradient>'
            f'<filter id="blur-{uid}" x="-5%" y="-400%" width="110%" height="900%"><feGaussianBlur stdDeviation="1.6"/></filter>')
    light = (f'<rect x="0" y="0" width="{W}" height="{H}" fill="url(#sky-{uid})"/>'
             f'<g clip-path="url(#up-{uid})">'
             f'<ellipse cx="{_n(x_end * 0.47)}" cy="{_n(base)}" rx="{_n(x_end * 0.56)}" ry="27" fill="url(#ionlow-{uid})"/>'
             f'<ellipse cx="{_n(x_end + 58)}" cy="{_n(base - 46)}" rx="400" ry="92" fill="url(#ion-{uid})"/>'
             f'<ellipse cx="{_n(x_end)}" cy="{_n(base + 2)}" rx="{dawn_rx}" ry="40" fill="url(#dawn-{uid})"/>'
             f'<ellipse cx="{_n(x_end)}" cy="{_n(base + 1)}" rx="92" ry="15" fill="url(#core-{uid})"/></g>'
             f'<g clip-path="url(#dn-{uid})" opacity="0.55">'
             f'<ellipse cx="{_n(x_end * 0.47)}" cy="{_n(base)}" rx="{_n(x_end * 0.56)}" ry="13" fill="url(#ionlow-{uid})"/>'
             f'<ellipse cx="{_n(x_end)}" cy="{_n(base)}" rx="200" ry="20" fill="url(#dawn-{uid})"/></g>'
             f'<path d="M {_n(x_end - 150)} {_n(base)} H {_n(x_end + 150)}" stroke="url(#streak-{uid})" stroke-width="3.2" filter="url(#blur-{uid})" fill="none"/>')

    # Sky: thin over the measured range, full past the end of it, with a few bright stars.
    measured = _starfield(W, 1618, 190, lambda x, y: 0.62 if x < x_end - 150 else 0.0, keep_clear, base - 16)
    beyond = _starfield(W, 2718, 520, lambda x, y: min(1.0, max(0.0, (x - (x_end - 190)) / 170)) * (1.0 if y < base - 20 else 0.35), keep_clear, base - 4)
    bright = [(W - 148, 22, 1.5, ION_HOT, "gl"), (W - 34, 64, 1.25, ION_HOT, "gl"), (W - 238, 46, 1.0, GOLD_HOT, "gw"), (W - 66, 14, 1.0, ION_HOT, "gl"),
              (x_end - 104, 26, 1.15, ION_HOT, "gl"), (64, 26, 1.2, ION_HOT, "gl"), (118, 78, 0.8, ION_HOT, "gl")]
    if mobile:                          # those lie outside what a phone shows; these sit clear of its clock and buttons
        bright += [(338, 50, 1.1, ION_HOT, "gl"), (632, 58, 0.9, ION_HOT, "gl"), (748, 50, 1.0, ION_HOT, "gl")]
    sky = measured + beyond + "".join(_glint(x, y, s, c, f"{g}-{uid}") for x, y, s, c, g in bright)

    # The scale: ticks fade in from the left, warm from ion to gold over the last dozen, and stop at a gold tick.
    ticks = []
    for v in range(72, 160):
        x = x_end - (160 - v) * step
        if x < 4 or (mobile and v % 5):
            continue
        warm = max(0.0, min(1.0, (v - 147) / 12))
        col = _mix(ION, GOLD_HOT, warm * warm * (3 - 2 * warm))
        hgt, op = (tick_h[0], 1.0) if v % 15 == 10 else (tick_h[1], 0.78) if v % 5 == 0 else (tick_h[2], 0.5)
        fade = max(0.0, min(1.0, (x - 14) / 160))
        ticks.append(f'<path d="M {_n(x)} {_n(base)} V {_n(base - hgt)}" stroke="{col}" stroke-opacity="{_n(op * fade)}" stroke-width="{_n(1.7 if mobile else 1.0)}"/>')
    scale = (f'<path d="M 0 {_n(base)} H {_n(x_end)}" stroke="url(#sp-{uid})" stroke-width="5" opacity="0.5" filter="url(#blur-{uid})" fill="none"/>'
             f'<path d="M 0 {_n(base)} H {_n(x_end)}" stroke="url(#sp-{uid})" stroke-width="1.1" fill="none"/>'
             + "".join(ticks)
             + f'<path d="M {_n(x_end)} {_n(base + 0.5)} V {_n(base - 17)}" stroke="{GOLD_HOT}" stroke-width="4.5" opacity="0.55" filter="url(#blur-{uid})" stroke-linecap="round"/>'
             f'<path d="M {_n(x_end)} {_n(base + 0.5)} V {_n(base - 17)}" stroke="{GOLD_HOT}" stroke-width="1.9" stroke-linecap="round"/>')
    dots, n = [], 30                    # past the last tick the line is only dotted, and it fades out
    for i in range(n):
        x = x_end + 8 + i * 6.4
        if x > W - 2:
            break
        dots.append(f'<circle cx="{_n(x)}" cy="{_n(base)}" r="{_n(0.85 - 0.3 * i / n)}" fill="{_mix(GOLD_HOT, ION_HOT, min(1.0, i / 12))}" fill-opacity="{_n(0.95 * (1 - i / n) ** 0.8)}"/>')

    # The kit's figure at the eyepiece (build.observer), as a silhouette against the dawn and without its ground shadow.
    figure = (f'<g transform="translate({_n(fx0)} {_n(fy0)}) scale({k})">'
              f'<path d="M 92 212 L 92 158 Q 92 122 126 122 Q 160 122 160 158 L 160 212 Z" fill="#0B1528" stroke="{STAR}" stroke-width="5" stroke-linejoin="round"/>'
              f'<circle cx="126" cy="96" r="25" fill="#0B1528" stroke="{STAR}" stroke-width="5"/>'
              f'<path d="M 231 118 L 214 212 M 231 118 L 258 212" stroke="{GOLD}" stroke-width="6" stroke-linecap="round" fill="none"/>'
              f'<path d="M 190 160 L 272 77" stroke="{GOLD}" stroke-width="9" stroke-linecap="round" fill="none"/></g>')
    mark = build.mark_body(uid).replace("var(--star)", STAR).replace("var(--mark-gold, var(--gold))", GOLD)
    mark = f'<g transform="translate({_n(mk[0] - 17)} {_n(mk[1] - 17)}) scale(0.17)">{mark}</g>'

    svg = (f'<svg aria-hidden="true" viewBox="0 0 {W} {H}" preserveAspectRatio="none" style="position: absolute; left: 0; top: 0; width: 100%; height: 100%; display: block">'
           f"<defs>{defs}</defs>" + light + sky + scale + "".join(dots)
           + f'<circle cx="{_n(mk[0])}" cy="{_n(mk[1])}" r="{_n(halo_r)}" fill="url(#halo-{uid})"/>' + figure + mark + "</svg>")

    serif, caps = "'Spectral', Georgia, 'Times New Roman', serif", "'Spectral SC', 'Spectral', Georgia, serif"
    # The r's flag meets the y's serif at this size, so that one pair is opened by hand.
    name = (f'<h1 style="position: absolute; left: {_n((name_cx - W / 2) * S)}px; top: {_n(name_top * S)}px; width: 100%; margin: 0; text-align: center; white-space: nowrap; '
            f'font-family: {serif}; font-weight: 300; font-size: {fs * S}px; line-height: 1; letter-spacing: -0.01em; color: {STAR}; '
            f'text-shadow: 0 0 {name_glow * S}px rgba(92,225,255,0.30)">The Visiona<span style="letter-spacing: 0.05em">r</span>y</h1>')
    tagline = ""
    if not mobile:
        tagline = (f'<div style="position: absolute; left: {150 * S}px; top: {37 * S}px; display: flex; flex-direction: column; gap: {6 * S}px">'
                   f'<div style="width: {30 * S}px; height: {1 * S}px; border-radius: {1 * S}px; background: linear-gradient(90deg, {GOLD}, {ION})"></div>'
                   f'<p style="margin: 0; font-family: {caps}; font-weight: 500; font-size: {10.5 * S}px; line-height: 1.38; letter-spacing: 0.14em; color: {ION}">A publication<br>on psychometrics</p></div>')
    root = f'<div style="position: relative; width: {W * S}px; height: {H * S}px; overflow: hidden; background: {NAVY}; color: {STAR}; font-family: {serif}">'
    return W, H, root + svg + tagline + name + "</div>"


def subreddit_banner(mobile=False):
    w, h, markup = subreddit_banner_markup(mobile)
    return f"""<!doctype html><html><head><meta charset="utf-8"><base href="http://127.0.0.1:{PORT}/"><style>{CSS}
body {{ width: {w * SUB_SCALE}px; height: {h * SUB_SCALE}px; }}
</style></head><body>{markup}</body></html>"""


# ---- Substack (read.visionarysystems.io) ---------------------------------------------------------------------------
# Two images for the publication's pages on Substack, both in the banner's terms. They are published with the site
# (src/assets/substack/) because Substack's editor takes them from there.

NAMEPLATE = 'The Visiona<span style="letter-spacing: 0.05em">r</span>y'   # the r's flag meets the y's serif, so that pair is opened by hand


def substack_wordmark(w=2688, h=512):
    """The nameplate alone on a clear ground. Substack shows it in the header in place of the publication's name."""
    fs = round(h * 0.72)
    top = round(h / 2 - 0.57 * fs)      # the letters run from 0.10 em to 1.04 em down a 1 em line, so their middle sits at 0.57 em
    return f"""<!doctype html><html><head><meta charset="utf-8"><base href="http://127.0.0.1:{PORT}/"><style>{CSS}
html, body {{ background: transparent; }}
body {{ width: {w}px; height: {h}px; }}
h1 {{ position: absolute; left: 0; top: {top}px; width: 100%; margin: 0; text-align: center; white-space: nowrap; font-weight: 300;
     font-size: {fs}px; line-height: 1; letter-spacing: -0.01em; color: {STAR}; text-shadow: 0 0 {round(fs * 0.11)}px rgba(92,225,255,0.30); }}
</style></head><body><h1>{NAMEPLATE}</h1></body></html>"""


SCENE = dict(nameplate=False, W=720, H=480, base=372.0, x_end=392.0, f=2.2)   # the scene alone, 3:2
SCALE = dict(nameplate=False, figure=False, W=720, H=480, base=262.0, x_end=452.0, f=2.5)   # the scale alone, 3:2


def substack_welcome(nameplate=True, W=800, H=450, base=360.0, x_end=486.0, f=1.9, figure=True):
    """The plate on the publication's welcome page: the nameplate over the banner's scene, "Past the Scale". Every edge
    fades to the page's navy, so the plate has no frame when the welcome page's ground is set to the same navy.

    Without the nameplate it is the scene alone, which serves as a post's thumbnail on the publication's home page,
    where the header already carries the name. Without the figure as well it is the scale alone, up close: the picture
    beside The Calibration Series on that page. Its subject sits in the middle band, so a wide crop keeps it."""
    S, uid = 2, "sw"
    r = f / 1.9                          # f is the scene's size against the subreddit banner; r scales the plate's own details
    step = 12.6 * r
    k = 0.42 * f
    fx0, fy0 = x_end + 26 - 92 * k, base - 212 * k
    tube = (fx0 + 272 * k, fy0 + 77 * k)
    mk = (tube[0] + 0.7028 * 23 * f, tube[1] - 0.7114 * 23 * f)
    halo_r = 33 * f
    fs, name_cx, name_base = 88, W / 2, 142.0
    name_top, name_w = name_base - 0.80 * fs, 6.08 * fs
    keep_clear = [(fx0 + 32 * f, fy0 + 26 * f, fx0 + 122 * f, base), (mk[0] - 13 * f, mk[1] - 18 * f, mk[0] + 13 * f, mk[1] + 18 * f)]
    if not figure:
        keep_clear = []
    if nameplate:
        keep_clear.append((name_cx - name_w / 2 - 14, name_base - 0.75 * fs - 14, name_cx + name_w / 2 + 14, name_base + 0.24 * fs + 8))

    defs = (f'<linearGradient id="sky-{uid}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="{H}">'
            f'<stop offset="0" stop-color="{NAVY}"/><stop offset="{base / H * 0.55:.3f}" stop-color="{NAVY}"/><stop offset="{base / H:.4f}" stop-color="#0E1F3A"/>'
            f'<stop offset="{base / H + 0.001:.4f}" stop-color="#080F1E"/><stop offset="1" stop-color="#070D1B"/></linearGradient>'
            + _glow(f"ion-{uid}", ION, 0.21) + _glow(f"ionlow-{uid}", ION, 0.19) + _glow(f"dawn-{uid}", ORANGE, 0.72) + _glow(f"core-{uid}", GOLD_HOT, 0.78)
            + _glow(f"halo-{uid}", GOLD, 0.36) + _glow(f"gl-{uid}", ION_HOT, 0.5) + _glow(f"gw-{uid}", GOLD_HOT, 0.5)
            + f'<clipPath id="up-{uid}"><rect x="0" y="0" width="{W}" height="{_n(base)}"/></clipPath>'
            f'<clipPath id="dn-{uid}"><rect x="0" y="{_n(base)}" width="{W}" height="{_n(H - base)}"/></clipPath>'
            f'<linearGradient id="sp-{uid}" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="{x_end}" y2="0">'
            f'<stop offset="0" stop-color="{ION}" stop-opacity="0"/><stop offset="0.28" stop-color="{ION}" stop-opacity="0.75"/>'
            f'<stop offset="0.86" stop-color="{ION}" stop-opacity="0.95"/><stop offset="1" stop-color="{GOLD_HOT}" stop-opacity="1"/></linearGradient>'
            f'<linearGradient id="streak-{uid}" gradientUnits="userSpaceOnUse" x1="{_n(x_end - 200)}" y1="0" x2="{_n(x_end + 200)}" y2="0">'
            f'<stop offset="0" stop-color="{GOLD_HOT}" stop-opacity="0"/><stop offset="0.5" stop-color="{GOLD_HOT}" stop-opacity="0.9"/><stop offset="1" stop-color="{GOLD_HOT}" stop-opacity="0"/></linearGradient>'
            f'<filter id="blur-{uid}" x="-5%" y="-400%" width="110%" height="900%"><feGaussianBlur stdDeviation="2.4"/></filter>')
    light = (f'<rect x="0" y="0" width="{W}" height="{H}" fill="url(#sky-{uid})"/>'
             f'<g clip-path="url(#up-{uid})">'
             f'<ellipse cx="{_n(x_end * 0.5)}" cy="{_n(base)}" rx="{_n(x_end * 0.62)}" ry="{_n(27 * f)}" fill="url(#ionlow-{uid})"/>'
             f'<ellipse cx="{_n(x_end + 70)}" cy="{_n(base - 46 * f)}" rx="330" ry="{_n(92 * f)}" fill="url(#ion-{uid})"/>'
             f'<ellipse cx="{_n(x_end)}" cy="{_n(base + 3)}" rx="270" ry="{_n(40 * f)}" fill="url(#dawn-{uid})"/>'
             f'<ellipse cx="{_n(x_end)}" cy="{_n(base + 1.5)}" rx="140" ry="{_n(15 * f)}" fill="url(#core-{uid})"/></g>'
             f'<g clip-path="url(#dn-{uid})" opacity="0.55">'
             f'<ellipse cx="{_n(x_end * 0.5)}" cy="{_n(base)}" rx="{_n(x_end * 0.62)}" ry="{_n(13 * f)}" fill="url(#ionlow-{uid})"/>'
             f'<ellipse cx="{_n(x_end)}" cy="{_n(base)}" rx="260" ry="{_n(20 * f)}" fill="url(#dawn-{uid})"/></g>'
             f'<path d="M {_n(x_end - 200)} {_n(base)} H {_n(x_end + 200)}" stroke="url(#streak-{uid})" stroke-width="4.6" filter="url(#blur-{uid})" fill="none"/>')

    measured = _starfield(W, 1618, 520, lambda x, y: 0.5 if x < x_end - 120 else 0.0, keep_clear, base - 26)
    beyond = _starfield(W, 2718, 1500, lambda x, y: min(1.0, max(0.0, (x - (x_end - 150)) / 170)) * (1.0 if y < base - 30 else 0.35), keep_clear, base - 6)
    bright = [(W - 96, 62, 1.9, ION_HOT, "gl"), (W - 44, 196, 1.5, ION_HOT, "gl"), (W - 196, 250, 1.3, GOLD_HOT, "gw"), (x_end + 40, 214, 1.4, ION_HOT, "gl"),
              (74, 64, 1.6, ION_HOT, "gl"), (150, 236, 1.1, ION_HOT, "gl"), (330, 204, 1.0, ION_HOT, "gl"), (W - 250, 30, 1.2, ION_HOT, "gl")]
    sky = measured + beyond + "".join(_glint(x, y, s, c, f"{g}-{uid}") for x, y, s, c, g in bright)

    ticks = []
    for v in range(100, 160):
        x = x_end - (160 - v) * step
        if x < 4:
            continue
        warm = max(0.0, min(1.0, (v - 150) / 9))
        col = _mix(ION, GOLD_HOT, warm * warm * (3 - 2 * warm))
        hgt, op = (20 * r, 1.0) if v % 10 == 0 else (13 * r, 0.78) if v % 5 == 0 else (7.5 * r, 0.5)
        fade = max(0.0, min(1.0, (x - 30) / 150))
        ticks.append(f'<path d="M {_n(x)} {_n(base)} V {_n(base - hgt)}" stroke="{col}" stroke-opacity="{_n(op * fade)}" stroke-width="1.5"/>')
    scale = (f'<path d="M 0 {_n(base)} H {_n(x_end)}" stroke="url(#sp-{uid})" stroke-width="7" opacity="0.5" filter="url(#blur-{uid})" fill="none"/>'
             f'<path d="M 0 {_n(base)} H {_n(x_end)}" stroke="url(#sp-{uid})" stroke-width="1.7" fill="none"/>'
             + "".join(ticks)
             + f'<path d="M {_n(x_end)} {_n(base + 0.5)} V {_n(base - 31 * r)}" stroke="{GOLD_HOT}" stroke-width="7" opacity="0.55" filter="url(#blur-{uid})" stroke-linecap="round"/>'
             f'<path d="M {_n(x_end)} {_n(base + 0.5)} V {_n(base - 31 * r)}" stroke="{GOLD_HOT}" stroke-width="3" stroke-linecap="round"/>')
    dots, n = [], 26
    for i in range(n):
        x = x_end + 13 * r + i * 11.2 * r
        if x > W - 30:
            break
        dots.append(f'<circle cx="{_n(x)}" cy="{_n(base)}" r="{_n(1.5 - 0.5 * i / n)}" fill="{_mix(GOLD_HOT, ION_HOT, min(1.0, i / 12))}" fill-opacity="{_n(0.95 * (1 - i / n) ** 0.8)}"/>')

    person = (f'<g transform="translate({_n(fx0)} {_n(fy0)}) scale({_n(k)})">'
              f'<path d="M 92 212 L 92 158 Q 92 122 126 122 Q 160 122 160 158 L 160 212 Z" fill="#0B1528" stroke="{STAR}" stroke-width="5" stroke-linejoin="round"/>'
              f'<circle cx="126" cy="96" r="25" fill="#0B1528" stroke="{STAR}" stroke-width="5"/>'
              f'<path d="M 231 118 L 214 212 M 231 118 L 258 212" stroke="{GOLD}" stroke-width="6" stroke-linecap="round" fill="none"/>'
              f'<path d="M 190 160 L 272 77" stroke="{GOLD}" stroke-width="9" stroke-linecap="round" fill="none"/></g>')
    mark = build.mark_body(uid).replace("var(--star)", STAR).replace("var(--mark-gold, var(--gold))", GOLD)
    ms = 0.17 * f
    mark = f'<g transform="translate({_n(mk[0] - 100 * ms)} {_n(mk[1] - 100 * ms)}) scale({_n(ms)})">{mark}</g>'

    svg = (f'<svg aria-hidden="true" viewBox="0 0 {W} {H}" preserveAspectRatio="none" style="position: absolute; left: 0; top: 0; width: 100%; height: 100%; display: block">'
           f"<defs>{defs}</defs>" + light + sky + scale + "".join(dots)
           + (f'<circle cx="{_n(mk[0])}" cy="{_n(mk[1])}" r="{_n(halo_r)}" fill="url(#halo-{uid})"/>' + person + mark if figure else "") + "</svg>")
    name = (f'<h1 style="position: absolute; left: {_n((name_cx - W / 2) * S)}px; top: {_n(name_top * S)}px; width: 100%; margin: 0; text-align: center; white-space: nowrap; '
            f'font-weight: 300; font-size: {fs * S}px; line-height: 1; letter-spacing: -0.01em; color: {STAR}; text-shadow: 0 0 {14 * S}px rgba(92,225,255,0.30)">{NAMEPLATE}</h1>')
    # Each edge fades to the page's navy.
    if not nameplate:
        name = ""
    edge = "".join(f'<div style="position: absolute; {pos}; background: linear-gradient({d}, {NAVY}, rgba(10,22,40,0))"></div>'
                   for pos, d in ((f"left: 0; top: 0; width: 100%; height: {34 * S}px", "to bottom"), (f"left: 0; bottom: 0; width: 100%; height: {58 * S}px", "to top"),
                                  (f"left: 0; top: 0; height: 100%; width: {56 * S}px", "to right"), (f"right: 0; top: 0; height: 100%; width: {56 * S}px", "to left")))
    return f"""<!doctype html><html><head><meta charset="utf-8"><base href="http://127.0.0.1:{PORT}/"><style>{CSS}
body {{ width: {W * S}px; height: {H * S}px; }}
</style></head><body><div style="position: relative; width: {W * S}px; height: {H * S}px; overflow: hidden; background: {NAVY}">{svg}{name}{edge}</div></body></html>"""


FIT = """async () => {
  await document.fonts.ready;
  const t = document.getElementById('title');
  if (t) { let fs = parseFloat(getComputedStyle(t).fontSize);
    while ((t.scrollHeight > 300 || t.scrollWidth > 1000) && fs > 34) { fs -= 2; t.style.fontSize = fs + 'px'; } }
  return true; }"""


TMP = os.path.join(ROOT, "tools", ".og-tmp")   # served alongside the fonts so they load same-origin


async def render(page, html_str, w, h, out, clear=False):
    os.makedirs(TMP, exist_ok=True)
    name = os.path.basename(out).replace(".png", ".html")
    with open(os.path.join(TMP, name), "w", encoding="utf-8") as f:
        f.write(html_str)
    await page.set_viewport_size({"width": w, "height": h})
    await page.goto(f"http://127.0.0.1:{PORT}/tools/.og-tmp/{name}", wait_until="load")
    await page.evaluate(FIT)
    await page.wait_for_timeout(150)
    await page.screenshot(path=out, clip={"x": 0, "y": 0, "width": w, "height": h}, omit_background=clear)
    print("wrote", os.path.relpath(out, ROOT))


async def main():
    from playwright.async_api import async_playwright
    os.makedirs(OG_DIR, exist_ok=True)
    os.makedirs(BRAND_DIR, exist_ok=True)
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT), "--bind", "127.0.0.1"], cwd=ROOT,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(0.8)
    try:
        async with async_playwright() as p:
            exe = "/usr/bin/google-chrome" if os.path.exists("/usr/bin/google-chrome") else None
            b = await p.chromium.launch(executable_path=exe) if exe else await p.chromium.launch()
            ctx = await b.new_context(device_scale_factor=1)
            page = await ctx.new_page()
            for i, e in enumerate(build.ESSAYS, start=1):
                await render(page, essay_card(e, i), 1200, 630, os.path.join(OG_DIR, f"{e['slug']}.png"))
            await render(page, site_card(), 1200, 630, os.path.join(ROOT, "src", "assets", "og-image.png"))
            await render(page, reddit_banner(), 1600, 480, os.path.join(BRAND_DIR, "reddit-banner-1600x480.png"))
            await render(page, reddit_banner(1920, 384, 118, 58), 1920, 384, os.path.join(BRAND_DIR, "reddit-banner-1920x384.png"))
            await render(page, reddit_avatar(), 512, 512, os.path.join(BRAND_DIR, "reddit-avatar-512.png"))
            await render(page, subreddit_banner(), 2144, 256, os.path.join(BRAND_DIR, "subreddit-banner-desktop-2144x256.png"))
            await render(page, subreddit_banner(mobile=True), 2160, 256, os.path.join(BRAND_DIR, "subreddit-banner-mobile-2160x256.png"))
            os.makedirs(SUBSTACK_DIR, exist_ok=True)
            await render(page, substack_wordmark(), 2688, 512, os.path.join(SUBSTACK_DIR, "wordmark-2688x512.png"), clear=True)
            await render(page, substack_welcome(), 1600, 900, os.path.join(SUBSTACK_DIR, "welcome-1600x900.png"))
            await render(page, substack_welcome(**SCENE), 1440, 960, os.path.join(SUBSTACK_DIR, "scene-1440x960.png"))
            await render(page, substack_welcome(**SCALE), 1440, 960, os.path.join(SUBSTACK_DIR, "scale-1440x960.png"))
            await b.close()
    finally:
        server.terminate()
        for f in os.listdir(TMP):
            os.remove(os.path.join(TMP, f))
        os.rmdir(TMP)


if __name__ == "__main__":
    asyncio.run(main())
