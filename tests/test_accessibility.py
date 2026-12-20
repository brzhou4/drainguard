"""WCAG AA contrast for the app's own colors: 4.5:1 for text, 3:1 for map marks and other graphics."""
import re
import tomllib
from pathlib import Path

import pytest

from src import maps

ROOT = Path(__file__).resolve().parents[1]
THEME = tomllib.loads((ROOT / ".streamlit/config.toml").read_text())["theme"]
PAGE, CARD = THEME["backgroundColor"], THEME["secondaryBackgroundColor"]


def luminance(color):
    c = [int(color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def faded(fg, bg, opacity):
    mix = [round(int(fg[i:i + 2], 16) * opacity + int(bg[i:i + 2], 16) * (1 - opacity)) for i in (1, 3, 5)]
    return "#" + "".join(f"{v:02X}" for v in mix)


def test_text_colors_on_the_dark_theme():
    source = (ROOT / "views/command_center.py").read_text()
    labels = re.findall(r'^    "\w+": \("(#\w{6})"', source, re.M)
    assert len(labels) == 5
    for color in [THEME["textColor"], THEME["primaryColor"], "#A1A1AA", *labels]:
        assert contrast(color, PAGE) >= 4.5 and contrast(color, CARD) >= 4.5, color
    assert contrast("#FDE68A", "#2A2410") >= 4.5  # safety note


def test_primary_button_text():
    color = re.search(r"--dg-on-primary: (#\w{6})", (ROOT / "app.py").read_text()).group(1)
    assert contrast(color, THEME["primaryColor"]) >= 4.5


def test_faded_tooltip_text_on_white():
    for f in ("src/maps.py", "src/flood/render.py"):
        for opacity in re.findall(r'style="opacity:(\.\d+)', (ROOT / f).read_text()):
            assert contrast(faded("#1B1F24", "#FFFFFF", float(opacity)), "#FFFFFF") >= 4.5, (f, opacity)


@pytest.mark.parametrize("basemap,ground", [("Dark", "#2B2B2B"), ("Streets", "#F2EFE9")])
def test_map_lines_and_report_dots(basemap, ground):
    assert contrast(maps.ink(basemap), ground) >= 3


def test_every_map_is_followed_by_a_labeled_text_version():
    for view in ("command_center", "flood_calculator", "volunteer"):
        source = (ROOT / f"views/{view}.py").read_text()
        assert "text version" in source or 'T("map_text")' in source, view
