"""Fetch and downsample real post covers for the generated SVG cards."""

from base64 import b64encode
from html.parser import HTMLParser
from io import BytesIO
from urllib.error import URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen

from PIL import Image, UnidentifiedImageError
from PIL.Image import DecompressionBombError


USER_AGENT = "Mozilla/5.0 (compatible; profile reader/1.0)"
MAX_BYTES = 8_000_000
MAX_PIXELS = 24_000_000
IMAGE_HOSTS = {
    "tech.itplace.click", "deveddie.tistory.com", "img1.daumcdn.net",
    "tistory1.daumcdn.net", "blog.kakaocdn.net",
}


class _Images(HTMLParser):
    def __init__(self):
        super().__init__()
        self.metas = {}
        self.images = []
        self.article_depth = 0
        self.figure_depth = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.article_depth += 1
        elif tag == "figure":
            self.figure_depth += 1
        if tag == "meta":
            key = attrs.get("property") or attrs.get("name")
            if key and attrs.get("content"):
                self.metas.setdefault(key.lower(), attrs["content"].strip())
        elif tag == "img" and (self.article_depth or self.figure_depth):
            src = attrs.get("src") or attrs.get("data-src")
            if src:
                self.images.append(src.strip())

    def handle_endtag(self, tag):
        if tag == "article":
            self.article_depth = max(0, self.article_depth - 1)
        elif tag == "figure":
            self.figure_depth = max(0, self.figure_depth - 1)


def rss_content_images(fragment: str) -> list[str]:
    """Extract images from an RSS article-content fragment, excluding page chrome."""
    parser = _Images()
    parser.feed(f"<article>{fragment}</article>")
    return parser.images


def _safe_url(url: str) -> bool:
    try:
        p = urlsplit(url)
        return (p.scheme == "https" and p.hostname in IMAGE_HOSTS and not p.username and not p.password
                and p.port in (None, 443))
    except ValueError:
        return False


def _fetch(url: str, article_url: str) -> bytes:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Referer": article_url})
    with urlopen(request, timeout=20) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Image exceeds byte limit")
    return data


def _jpeg_uri(data: bytes) -> str:
    image = Image.open(BytesIO(data))
    width, height = image.size
    if width <= 0 or height <= 0 or width * height > MAX_PIXELS:
        raise ValueError("Image exceeds decoded pixel limit")
    image.thumbnail((1200, 750))
    if image.mode not in ("RGB", "L"):
        image = image.convert("RGB")
    output = BytesIO()
    image.save(output, format="JPEG", quality=82, optimize=True, progressive=True)
    return f"data:image/jpeg;base64,{b64encode(output.getvalue()).decode('ascii')}"


def discover_cover(article_url: str, rss_images: list[str] | str | None = None) -> str | None:
    """Try OG, Twitter, RSS, then article/figure images; return an optimized JPEG URI."""
    parser = _Images()
    try:
        page = _fetch(article_url, article_url)[:2_000_000].decode("utf-8", "replace")
        parser.feed(page)
    except (URLError, TimeoutError, OSError, ValueError):
        pass

    if isinstance(rss_images, str):
        rss_images = [rss_images]
    candidates = [parser.metas.get("og:image"), parser.metas.get("twitter:image")]
    candidates.extend(rss_images or ())
    candidates.extend(parser.images)
    attempts = set()
    for candidate in candidates:
        if not candidate:
            continue
        image_url = urljoin(article_url, candidate)
        if image_url in attempts or not _safe_url(image_url):
            continue
        attempts.add(image_url)
        if len(attempts) > 6:
            break
        try:
            return _jpeg_uri(_fetch(image_url, article_url))
        except (URLError, TimeoutError, OSError, ValueError, UnidentifiedImageError, DecompressionBombError):
            continue
    return None
