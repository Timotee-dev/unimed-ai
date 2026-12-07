"""Draws the Android launcher icons, splash screens and notification icon from the
UNIMED AI logo. Needs rsvg-convert and Pillow. Run from mobile/:  python scripts/make-icons.py
The results are committed, so you only need this if the logo changes."""
import io
import subprocess
from pathlib import Path

from PIL import Image

RES = Path(__file__).resolve().parent.parent / "android/app/src/main/res"
NAVY, WHITE = "#0e2a47", "#ffffff"

# The logo from frontend/assets/img/favicon.svg, as a reusable group.
LOGO = '<path d="M9 3h17a3 3 0 0 1 3 3v20a3 3 0 0 1-3 3H9l-6-6V9z" fill="{shape}"/><circle cx="8.5" cy="16" r="2" fill="{mark}"/><path d="M19 10v12M13 16h12" stroke="{mark}" stroke-width="3" stroke-linecap="round"/>'


def svg(size, background, logo_share, shape=NAVY, mark=WHITE, round_bg=False, w=None, h=None):
    w, h = w or size, h or size
    side = min(w, h) * logo_share
    scale = side / 32
    x, y = (w - side) / 2, (h - side) / 2
    bg = ""
    if background:
        bg = (f'<circle cx="{w/2}" cy="{h/2}" r="{w/2}" fill="{background}"/>' if round_bg
              else f'<rect width="{w}" height="{h}" rx="{w*0.18 if w == h else 0}" fill="{background}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{bg}'
            f'<g transform="translate({x} {y}) scale({scale})">{LOGO.format(shape=shape, mark=mark)}</g></svg>')


def render(markup, path):
    png = subprocess.run(["rsvg-convert", "-f", "png"], input=markup.encode(), capture_output=True, check=True).stdout
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.open(io.BytesIO(png)).save(path, optimize=True)


DENSITIES = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}
for name, k in DENSITIES.items():
    render(svg(round(48 * k), WHITE, 0.72), RES / f"mipmap-{name}/ic_launcher.png")
    render(svg(round(48 * k), WHITE, 0.62, round_bg=True), RES / f"mipmap-{name}/ic_launcher_round.png")
    # Adaptive icon foreground: 108dp canvas, logo inside the 66dp safe zone.
    render(svg(round(108 * k), None, 0.5), RES / f"mipmap-{name}/ic_launcher_foreground.png")
    # Notification icon: white logo shape with the dot and cross cut out, on transparent.
    n = round(24 * k)
    render(f'''<svg xmlns="http://www.w3.org/2000/svg" width="{n}" height="{n}" viewBox="1.5 1.5 29 29">
<mask id="m"><rect x="0" y="0" width="32" height="32" fill="#fff"/><circle cx="8.5" cy="16" r="2" fill="#000"/>
<path d="M19 10v12M13 16h12" stroke="#000" stroke-width="3" stroke-linecap="round"/></mask>
<path d="M9 3h17a3 3 0 0 1 3 3v20a3 3 0 0 1-3 3H9l-6-6V9z" fill="#fff" mask="url(#m)"/></svg>''', RES / f"drawable-{name}/ic_stat_unimed.png")

# Older-Android splash images: white logo on navy.
for folder in sorted(p for p in RES.glob("drawable*") if (p / "splash.png").exists()):
    w, h = Image.open(folder / "splash.png").size
    render(svg(None, NAVY, 0.22, shape=WHITE, mark=NAVY, w=w, h=h), folder / "splash.png")
print("icons written")
