"""GitHub's theme switch selects the palette; each picture keeps its own width and motion sources."""

from html import escape


MOBILE = "(max-width: 600px), (min-width: 768px) and (max-width: 1011px)"


def light_fragment(url: str) -> str:
    # Keep cached image responses for the two SVG views distinct across origins.
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}theme=light#light"


def themed_picture(desktop, sources, alt, width="100%", light_url=light_fragment):
    pictures = []
    for light in (False, True):
        other_theme = "dark" if light else "light"
        # GitHub rewrites theme conditions for explicit account themes. Keep them independent of size.
        tags = [f'<source media="(prefers-color-scheme: {other_theme})" width="0" height="0" srcset="assets/empty.svg">']
        for media, url in sources:
            srcset = escape(light_url(url) if light else url, quote=True)
            tags.append(f'<source media="{escape(media, quote=True)}" srcset="{srcset}">')
        src = escape(light_url(desktop) if light else desktop, quote=True)
        # Both pictures are inside the same link. Expose its description exactly once.
        description = "" if light else escape(alt, quote=True)
        tags.append(f'<img align="top" width="{width}" src="{src}" alt="{description}">')
        pictures.append("<picture>" + "".join(tags) + "</picture>")
    return "".join(pictures)
