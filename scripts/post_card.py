"""Render standalone latest-post cards for the profile README."""

from datetime import date as _date
from html import escape
from pathlib import Path
import base64
import re
import unicodedata


_BG = "#24222D"
_CARD = "#292733"
_FG = "#FCFAF6"
_MUTED = "#CAC4D4"
_RULE = "#514D5F"
_FONT = "system-ui,-apple-system,'Apple SD Gothic Neo','Malgun Gothic',sans-serif"
_DATA_IMAGE = re.compile(r"data:image/(?:png|jpeg|webp|gif|avif);base64,[A-Za-z0-9+/]+={0,2}\Z")
_ASSET_DIR = Path(__file__).resolve().parents[1] / "assets"


_LATIN_ADVANCES = {
    "W": 0.962, "M": 0.86, "@": 0.891, "%": 0.9,
    "w": 0.78, "m": 0.868, "i": 0.29, "l": 0.29,
    "L": 0.55, "0": 0.64,
    "f": 0.36, "r": 0.39, "t": 0.36, "j": 0.3,
    ".": 0.3, ",": 0.3, ":": 0.3, ";": 0.3,
    "!": 0.36, "'": 0.25, '"': 0.43, "|": 0.28,
    "-": 0.4, "_": 0.55, "/": 0.42, "\\": 0.42,
    "(": 0.3765, ")": 0.3765,
}


def _source_icon(first: bool) -> str:
    """Embed the supplied source mark without recreating or altering it."""
    filename = "source-itplace-tech.png" if first else "source-eddie.png"
    path = _ASSET_DIR / filename
    data = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{data}"


def _cover_art(cover: str, x: float, y: float, width: float, height: float) -> str:
    """Embed and center-crop original artwork in the fixed landscape viewport."""
    if not _DATA_IMAGE.fullmatch(cover):
        raise ValueError("cover must be a base64 image data URI")
    return f'<image class="post-cover" x="{x}" y="{y}" width="{width}" height="{height}" xlink:href="{cover}" preserveAspectRatio="xMidYMid slice" />'


def _single_line_title(value: str, max_width: float, font_size: float) -> tuple[str, float]:
    """Clip using system-font width estimates; the SVG title retains the full text."""
    def advance(char: str) -> float:
        if unicodedata.combining(char):
            return 0.0
        if char.isspace():
            return 0.25 if font_size == 15 else 0.24
        if char == "…":
            return 0.791
        if "가" <= char <= "힣":
            return 0.866
        east = unicodedata.east_asian_width(char)
        if east in ("W", "F"):
            return 1.0
        if east == "A":
            return 0.72
        return _LATIN_ADVANCES.get(char, 0.66 if char.isupper() else 0.56)

    capacity = max_width / font_size
    natural = sum(map(advance, value))
    if natural <= capacity:
        return value, natural * font_size
    used = 0.0
    visible = ""
    for char in value:
        amount = advance(char)
        if used + amount + advance("…") > capacity:
            break
        visible += char
        used += amount
    visible = visible.rstrip() + "…"
    return visible, sum(map(advance, visible)) * font_size


def render_post(source: str, title: str, date: str, mobile: bool, first: bool, cover: str | None = None) -> str:
    """Return a standalone post card. ``cover`` must be an image data URI."""
    display_date = _date.fromisoformat(date).strftime("%Y.%m.%d")
    width = 440 if mobile else 1000
    height = 126 if mobile else 162
    card_x = 24 if mobile else 50
    card_y = 8 if mobile else 10
    card_width = width - card_x * 2
    card_height = height - card_y * 2
    title_size = 15 if mobile else 21
    icon_size = 33 if mobile else 44
    inset = 12 if mobile else 16
    image_width = (118 if mobile else 230) if cover else 0
    right = card_x + card_width
    image_margin = (8 if mobile else 12) if cover else 0
    image_x = right - image_margin - image_width
    icon_x = card_x + inset
    body_y = card_y + (44 if mobile else 52)
    text_x = icon_x + icon_size + (10 if mobile else 16)
    text_width = (image_x - text_x - (10 if mobile else 12)) if cover else right - (18 if mobile else 27) - text_x
    visible_title, visible_width = _single_line_title(title, text_width, title_size)
    # Keep near-edge labels inside their slot when the viewer uses a different fallback font.
    fit = f' textLength="{visible_width:.2f}" lengthAdjust="spacingAndGlyphs"' if visible_width > 0.85 * text_width else ""
    meta_y = card_y + (16 if mobile else 18)
    title_y = body_y + title_size
    date_y = title_y + (19 if mobile else 25)
    icon_y = (title_y - title_size + date_y + 3 - icon_size) / 2

    image_height = image_width / 1.9 if cover else 0
    image_y = card_y + (card_height - image_height) / 2
    image = _cover_art(cover, image_x, image_y, image_width, image_height) if cover else ""
    source_icon = _source_icon(first)

    title_markup = escape(visible_title)
    return f'''<svg id="light" xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="post-title">
  <title id="post-title">{escape(source)} · {escape(title)} · {display_date}</title>
  <rect class="canvas" width="100%" height="100%" fill="{_BG}" />
  <style>
    text {{ font-family:{_FONT}; }}
    .card {{ fill:{_CARD}; stroke:{_RULE}; stroke-width:1; }}
    .source {{ fill:{_MUTED}; font-size:12px; font-weight:550; }}
    .date {{ fill:{_MUTED}; font-size:13px; font-weight:450; font-variant-numeric:tabular-nums; }}
    .post-title {{ fill:{_FG}; font-size:{title_size}px; font-weight:600; }}
    :root:target {{
      .canvas {{ fill:#F8F8FC; }}
      .card {{ fill:#FFFFFF; stroke:#DAD8E4; }}
      .source {{ fill:#6253AA; }}
      .date {{ fill:#555367; }}
      .post-title {{ fill:#252332; }}
      .card-border {{ stroke:#DAD8E4; }}
    }}
  </style>
  <rect x="{card_x}" y="{card_y}" width="{card_width}" height="{card_height}" rx="14" class="card" />
  <image class="source-icon" aria-hidden="true" x="{icon_x}" y="{icon_y}" width="{icon_size}" height="{icon_size}" preserveAspectRatio="xMidYMid meet" href="{source_icon}" />
  <text x="{icon_x}" y="{meta_y}" class="source">{escape(source)}</text>
  {image}
  <rect x="{card_x}" y="{card_y}" width="{card_width}" height="{card_height}" rx="14" fill="none" stroke="{_RULE}" stroke-width="1" class="card-border" />
  <text x="{text_x}" y="{title_y}" class="post-title"{fit}>{title_markup}</text>
  <text x="{text_x}" y="{date_y}" class="date">{display_date}</text>
</svg>'''
