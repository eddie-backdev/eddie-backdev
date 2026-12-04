"""Refresh the two latest-post cards embedded in the profile README."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from html import unescape
from pathlib import Path
import re
import tempfile
from urllib.error import URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from profile_picture import MOBILE, themed_picture
from post_card import render_post
from post_cover import discover_cover, rss_content_images


ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
KST = ZoneInfo("Asia/Seoul")
USER_AGENT = "Mozilla/5.0 (compatible; profile reader/1.0)"
RAW_ASSET_ROOT = "https://raw.githubusercontent.com/eddie-backdev/eddie-backdev/main/"
FEEDS = (
    {
        "key": "tech",
        "source": "IT:PLACE Tech",
        "feed": "https://tech.itplace.click/rss.xml",
        "hosts": {"tech.itplace.click"},
    },
    {
        "key": "personal",
        "source": "Personal Blog",
        "feed": "https://deveddie.tistory.com/rss",
        "hosts": {"deveddie.tistory.com"},
    },
)


def _fetch_latest(config: dict) -> tuple[str, str, str, list[str]]:
    request = Request(config["feed"], headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=25) as response:
        payload = response.read(2_000_000)
    root = ElementTree.fromstring(payload)
    now = datetime.now(timezone.utc)
    candidates = []
    for item in root.findall("./channel/item"):
        title = " ".join(unescape(item.findtext("title") or "").split())
        link = (item.findtext("link") or "").strip()
        raw_date = (item.findtext("pubDate") or "").strip()
        if not title or not link or not raw_date:
            continue
        try:
            published = parsedate_to_datetime(raw_date)
            if published.tzinfo is None:
                published = published.replace(tzinfo=timezone.utc)
            parsed_link = urlsplit(link)
            if (parsed_link.scheme != "https" or parsed_link.hostname not in config["hosts"]
                    or parsed_link.username or parsed_link.password or parsed_link.port not in (None, 443)
                    or not parsed_link.path.startswith("/")):
                continue
            if published.astimezone(timezone.utc) > now:
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        rss_images = []
        for element in item:
            if element.tag.endswith("enclosure") or element.tag.endswith("}content") or element.tag.endswith("}thumbnail"):
                if element.get("url"):
                    rss_images.append(element.get("url"))
            elif element.tag.endswith("}encoded") and element.text:
                rss_images.extend(rss_content_images(element.text))
        candidates.append((published, title, link, rss_images))
    if not candidates:
        raise ValueError(f"No valid published posts in {config['feed']}")
    published, title, link, rss_image = max(candidates, key=lambda candidate: candidate[0])
    return title, published.astimezone(KST).date().isoformat(), link, rss_image


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        handle.write(content)
        temporary = Path(handle.name)
    temporary.replace(path)


def _previous_cover(key: str, readme: str, link: str) -> str | None:
    definition = re.search(rf"^\[latest-{re.escape(key)}\]:\s*<([^>]+)>", readme, re.MULTILINE)
    if not definition or definition.group(1) != quote(link, safe=":/?#[]@!$&'()*+,;=%"):
        return None
    asset = ROOT / "assets" / f"work-latest-{key}.svg"
    if not asset.exists():
        return None
    match = re.search(r'(?:xlink:)?href="(data:image/jpeg;base64,[^\"]+)"', asset.read_text(encoding="utf-8"))
    return match.group(1) if match else None


def _replace_row(readme: str, key: str, source: str, title: str, date: str, link: str, cover: str | None = None) -> tuple[str, dict[str, str]]:
    mobile_name = f"work-latest-{key}-mobile.svg"
    desktop_name = f"work-latest-{key}.svg"
    first = key == "tech"
    mobile = render_post(source, title, date, mobile=True, first=first, cover=cover)
    desktop = render_post(source, title, date, mobile=False, first=first, cover=cover)
    mobile_version = sha256(mobile.encode("utf-8")).hexdigest()[:8]
    desktop_version = sha256(desktop.encode("utf-8")).hexdigest()[:8]
    pattern = re.compile(rf"^\[<picture>[^\n]*?</picture>\]\[latest-{re.escape(key)}\]", re.MULTILINE)
    matches = list(pattern.finditer(readme))
    if len(matches) != 1:
        raise ValueError(f"Expected one README row containing assets/{desktop_name}; found {len(matches)}")
    picture = themed_picture(
        f"{RAW_ASSET_ROOT}assets/{desktop_name}?v={desktop_version}",
        [(MOBILE, f"{RAW_ASSET_ROOT}assets/{mobile_name}?v={mobile_version}")],
        f"{source} · {title} · {date}",
    )
    row = f"[{picture}][latest-{key}]"
    updated = readme[:matches[0].start()] + row + readme[matches[0].end():]
    definition = re.compile(rf"^\[latest-{re.escape(key)}\]:\s*<[^>]*>|^\[latest-{re.escape(key)}\]:\s*\S+", re.MULTILINE)
    definitions = list(definition.finditer(updated))
    if len(definitions) != 1:
        raise ValueError(f"Expected one [latest-{key}] definition; found {len(definitions)}")
    safe_link = quote(link, safe=":/?#[]@!$&'()*+,;=%")
    updated = updated[:definitions[0].start()] + f"[latest-{key}]: <{safe_link}>" + updated[definitions[0].end():]
    return updated, {desktop_name: desktop, mobile_name: mobile}


def main() -> int:
    readme = README.read_text(encoding="utf-8")
    updated_readme = readme
    output_assets: dict[str, str] = {}
    successes = 0
    for config in FEEDS:
        try:
            title, date, link, rss_image = _fetch_latest(config)
        except (URLError, TimeoutError, OSError, ValueError, ElementTree.ParseError) as error:
            print(f"Keeping previous {config['source']} card: {error}")
            continue
        # Structural or local write errors must fail the workflow, not be treated
        # as a temporary source outage.
        cover = discover_cover(link, rss_image)
        if not cover:
            cover = _previous_cover(config["key"], updated_readme, link)
        updated_readme, assets = _replace_row(updated_readme, config["key"], config["source"], title, date, link, cover)
        output_assets.update(assets)
        successes += 1

    # Publish successful feeds even if the other source is temporarily unavailable.
    for name, content in output_assets.items():
        path = ROOT / "assets" / name
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            _atomic_write(path, content)
    if updated_readme != readme:
        _atomic_write(README, updated_readme)
    return 0 if successes else 1


if __name__ == "__main__":
    raise SystemExit(main())
