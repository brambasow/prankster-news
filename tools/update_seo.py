#!/usr/bin/env python3
"""Regenerate Point North News sitemaps, the RSS feed, and page SEO tags.

Usage (from the site root):

    python3 tools/update_seo.py

Reads stories/*.html for headlines, descriptions, images, and the visible
byline timestamp. Rewrites canonical, social, and NewsArticle JSON-LD tags
in each page <head>, rewrites the archive list as every indexable story, newest first
listing, and writes:

    sitemap.xml        every public page, clean URLs, lastmod from the story date
    sitemap-news.xml   Google News sitemap of stories published in the last 48 hours
    feed.xml           RSS 2.0 of the 30 newest stories
    llms.txt           plain-text site summary for AI assistants (llmstxt.org)
    <key>.txt          IndexNow ownership key (see tools/indexnow.py)

404.html is not a
sitemap, news-sitemap, or feed entry. A story whose <head> carries
<meta name="robots" content="noindex"> keeps its page but is left out of
the sitemaps, feed, archive and 404 lists. 404.html stays noindex and does
not gain a canonical URL. The four newest stories inside its
latest-stories markers are rewritten from the same story list as the feed.
Rerun this after adding a story under stories/.
"""

from __future__ import annotations

import html
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urlparse
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent.parent
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_config import (  # noqa: E402
    EMAIL,
    FORMER_DOMAINS,
    FORMER_EMAILS,
    FORMER_NAMES,
    FORMER_TWITTER_HANDLES,
    INDEXNOW_KEY,
    SAME_AS,
    SITE,
    SITE_DOMAIN,
    SITE_NAME,
    TWITTER_SITE,
    TWITTER_URL,
)

OG_IMAGE = f"{SITE}/og.jpg"
OG_ALT = SITE_NAME
PUBLISHER_LOGO = f"{SITE}/apple-touch-icon.png"
PUBLISHER_LOGO_WIDTH = 180
PUBLISHER_LOGO_HEIGHT = 180
FEED_PATH = f"{SITE}/feed.xml"
# Bylines (Bram, Dec 13, 2026): pieces Bram gives us to write carry "Bram B." and
# link to his author page; every other story is "PN News Staff" with no link.
BRAM_BYLINE = "Bram B."
STAFF_BYLINE = "PN News Staff"
AUTHOR_DEFAULT = STAFF_BYLINE
BRAM_NAMES = {BRAM_BYLINE, "Bram Basow"}


def is_bram(name: str) -> bool:
    return name in BRAM_NAMES


AUTHOR_PATH = "/author/bram-basow"
AUTHOR_PAGE = f"{SITE}{AUTHOR_PATH}"
FOUNDER_NAME = "Bram Basow"
FOUNDER_URL = (
    "https://www.linkedin.com/in/bram-basowfinancialaccountingmanagerial"
    "accountingbusinessadministrationsustainabilitypassion"
)
EST = timezone(timedelta(hours=-5))
NEWS_WINDOW = timedelta(days=2)
RSS_LIMIT = 30

MONTHS = {
    "January": 1,
    "February": 2,
    "March": 3,
    "April": 4,
    "May": 5,
    "June": 6,
    "July": 7,
    "August": 8,
    "September": 9,
    "October": 10,
    "November": 11,
    "December": 12,
}
MONTH_RE = "|".join(MONTHS)
STAMP_RE = re.compile(
    rf"(?:(?P<hour>\d{{1,2}}):(?P<minute>\d{{2}})\s*(?P<ampm>AM|PM)\s+"
    rf"(?:EST|EDT|ET)\s+)?"
    rf"(?P<month>{MONTH_RE})\s+(?P<day>\d{{1,2}}),\s*(?P<year>\d{{4}})",
    re.I,
)

# Public pages that are not stories. kind "section" takes lastmod from the
# newest story linked in <main> (or anywhere on the page if <main> has none).
# kind "static" keeps a fixed lastmod because the page has no story date.
PUBLIC_PAGES = [
    ("index.html", "daily", "1.0", "section"),
    ("world.html", "daily", "0.8", "section"),
    ("us.html", "daily", "0.9", "section"),
    ("politics.html", "weekly", "0.8", "section"),
    ("business.html", "weekly", "0.8", "section"),
    ("tech.html", "weekly", "0.8", "section"),
    ("sports.html", "weekly", "0.8", "section"),
    ("leisure.html", "weekly", "0.8", "section"),
    ("opinion.html", "weekly", "0.8", "section"),
    ("archive.html", "daily", "0.8", "section"),
    ("nfl-2026-weekly-previews.html", "weekly", "0.6", "section"),
    ("author/bram-basow.html", "weekly", "0.5", "section"),
    ("games.html", "weekly", "0.8", "static"),
    ("about.html", "yearly", "0.4", "static"),
    ("advertise.html", "yearly", "0.4", "static"),
    ("contact.html", "yearly", "0.4", "static"),
    ("privacy.html", "yearly", "0.4", "static"),
    ("terms.html", "yearly", "0.4", "static"),
]
# Update the date here whenever the page itself changes.
STATIC_LASTMOD = {
    "games.html": "2026-12-01",
    "about.html": "2026-12-05",
    "advertise.html": "2026-12-05",
    "contact.html": "2026-12-05",
    "privacy.html": "2026-12-01",
    "terms.html": "2026-12-05",
}
# Technology is a standalone section page at tech.html (/tech).
# science.html and weather.html were removed; _redirects sends both to /opinion.
# crossword.html, dog-of-the-month.html and image-choices.html were removed;
# _redirects sends them to /games?game=crossword, /leisure and /.
# author.html was removed; _redirects sends /author and /author.html to the
# author page at author/bram-basow.html (/author/bram-basow).
# 404.html is the not-found page (noindex, no canonical) and must not be listed.
SITEMAP_SKIP = {"404.html"}
# Homepage category labels, keyed by the story filename prefix.
SECTION_LABELS = {
    "world": "World",
    "us": "U.S.",
    "politics": "Politics",
    "business": "Business",
    "tech": "Technology",
    "sports": "Sports",
    "leisure": "Life & Leisure",
}
# Filename prefix is the section, except these stories.
STORY_LABELS = {
    "us-heating-bill": "Life & Leisure",
}
NOT_FOUND_LATEST = 4
NOT_FOUND_START = "<!-- latest-stories:start -->"
NOT_FOUND_END = "<!-- latest-stories:end -->"
MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def strip_tags(fragment: str) -> str:
    text = re.sub(r"<[^>]+>", "", fragment)
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def attr_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
    )


def xml_text(value: str) -> str:
    return xml_escape(value)


def xml_attr(value: str) -> str:
    return xml_escape(value, {'"': "&quot;"})


def split_head(document: str) -> tuple[str, str]:
    match = re.search(r"</head>", document, re.I)
    if not match:
        raise SystemExit("page is missing </head>")
    return document[: match.start()], document[match.start() :]


def clean_url(relpath: str) -> str:
    """Public clean URL for a site-relative HTML path."""
    if relpath == "index.html":
        return f"{SITE}/"
    if relpath.endswith(".html"):
        relpath = relpath[: -len(".html")]
    return f"{SITE}/{relpath}"


def absolutize(url: str) -> str:
    url = html.unescape(url).strip()
    if url.startswith("http://") or url.startswith("https://"):
        for old in FORMER_DOMAINS:
            if old == SITE_DOMAIN:
                continue
            for prefix in (f"https://{old}", f"https://www.{old}"):
                if url == prefix or url.startswith(prefix + "/"):
                    return SITE + url[len(prefix):]
        return url
    while url.startswith("../"):
        url = url[3:]
    if url.startswith("./"):
        url = url[2:]
    return f"{SITE}/{url.lstrip('/')}"


RASTER_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif"}


def url_suffix(url: str) -> str:
    path = html.unescape(url).split("?", 1)[0].split("#", 1)[0]
    return Path(path).suffix.lower()


def is_raster_url(url: str) -> bool:
    return url_suffix(url) in RASTER_SUFFIXES


def social_image_is_fallback(url: str | None) -> bool:
    """True when a social image cannot be the story's own preview.

    Social crawlers do not accept SVG. A JPEG, PNG, WebP, or GIF hero replaces
    the site-wide og.jpg. An SVG hero uses a sibling <name>-og.jpg when that
    share image exists, and otherwise stays on og.jpg.
    """
    if not url:
        return True
    absolute = absolutize(url)
    if absolute == OG_IMAGE:
        return True
    return not is_raster_url(absolute)


def site_relative(url: str) -> str:
    path = html.unescape(url).split("?", 1)[0].split("#", 1)[0].strip()
    while path.startswith("../"):
        path = path[3:]
    if path.startswith("./"):
        path = path[2:]
    return path.lstrip("/")


def og_companion(hero: str) -> str | None:
    """Share JPEG for an SVG hero: gaza-map.svg -> gaza-map-og.jpg."""
    if url_suffix(hero) != ".svg":
        return None
    companion = Path(site_relative(hero)).with_name(Path(site_relative(hero)).stem + "-og.jpg")
    if not (ROOT / companion).is_file():
        return None
    return companion.as_posix()


def article_hero(document: str) -> str | None:
    match = re.search(
        r'<article\b[^>]*>.*?<img\s+[^>]*src="([^"]+)"',
        document,
        re.S,
    )
    return match.group(1) if match else None


def meta_pattern(attr: str, key: str) -> re.Pattern[str]:
    return re.compile(
        rf"<meta\s+{attr}\s*=\s*[\"']{re.escape(key)}[\"']\s+"
        rf"content\s*=\s*([\"'])(.*?)\1\s*/?>",
        re.I | re.S,
    )


def get_meta(head: str, attr: str, key: str) -> str | None:
    match = meta_pattern(attr, key).search(head)
    if not match:
        return None
    return html.unescape(match.group(2)).strip()


def set_meta(head: str, attr: str, key: str, value: str) -> str:
    """Update a meta tag's content, or insert the tag if it is missing."""
    pattern = meta_pattern(attr, key)
    match = pattern.search(head)
    escaped = attr_escape(value)
    tag = f'<meta {attr}="{key}" content="{escaped}">'
    if match:
        if html.unescape(match.group(2)).strip() == value:
            return head
        return head[: match.start()] + tag + head[match.end() :]
    return insert_line_before_anchor(head, tag)


def insert_line_after(head: str, pattern: re.Pattern[str], line: str) -> str:
    match = pattern.search(head)
    if not match:
        return insert_line_before_anchor(head, line)
    line_end = head.find("\n", match.end())
    if line_end == -1:
        line_end = len(head)
        prefix = head + "\n"
        line_end = len(prefix) - 1
        head = prefix
    line_start = head.rfind("\n", 0, match.start()) + 1
    indent = re.match(r"[ \t]*", head[line_start:]).group(0)
    return head[:line_end] + "\n" + indent + line + head[line_end:]


def insert_line_before_match(head: str, pattern: re.Pattern[str], line: str) -> str | None:
    match = pattern.search(head)
    if not match:
        return None
    line_start = head.rfind("\n", 0, match.start()) + 1
    indent = re.match(r"[ \t]*", head[line_start:]).group(0)
    return head[:line_start] + indent + line + "\n" + head[line_start:]


def insert_line_before_anchor(head: str, line: str) -> str:
    for pattern in (
        re.compile(r"<link\s+[^>]*rel\s*=\s*[\"'](?:icon|apple-touch-icon)[\"']", re.I),
        re.compile(r"<style\b", re.I),
        re.compile(r"</head>", re.I),
    ):
        inserted = insert_line_before_match(head, pattern, line)
        if inserted is not None:
            return inserted
    if not head.endswith("\n"):
        head += "\n"
    return head + "  " + line + "\n"


def ensure_meta(head: str, attr: str, key: str, value: str, *, after: re.Pattern[str] | None = None, before: re.Pattern[str] | None = None) -> str:
    if get_meta(head, attr, key) is not None:
        return set_meta(head, attr, key, value)
    tag = f'<meta {attr}="{key}" content="{attr_escape(value)}">'
    if before is not None:
        inserted = insert_line_before_match(head, before, tag)
        if inserted is not None:
            return inserted
    if after is not None and after.search(head):
        return insert_line_after(head, after, tag)
    return insert_line_before_anchor(head, tag)


ROBOTS_META_RE = re.compile(r"<meta\s+name\s*=\s*[\"']robots[\"'][^>]*>", re.I)
IMAGE_PREVIEW = "max-image-preview:large"


def ensure_image_preview(head: str) -> str:
    """Give the page one robots meta tag that allows large image previews.

    Existing directives (for example noindex,follow on retired stories) are
    kept; any earlier max-image-preview value is replaced by :large. Extra
    robots meta tags are merged into the first one so no page has two.
    """
    tags = list(ROBOTS_META_RE.finditer(head))
    directives: list[str] = []
    for tag in tags:
        content = re.search(r"content\s*=\s*([\"'])(.*?)\1", tag.group(0), re.I | re.S)
        for part in (content.group(2) if content else "").split(","):
            part = part.strip()
            if part and not part.lower().startswith("max-image-preview:") and part not in directives:
                directives.append(part)
    directives.append(IMAGE_PREVIEW)
    new_tag = f'<meta name="robots" content="{",".join(directives)}">'
    if not tags:
        return insert_line_after(
            head, re.compile(r"<meta\s+name\s*=\s*[\"']viewport[\"'][^>]*>", re.I), new_tag
        )
    # Drop later robots tags first (from the end) so offsets stay valid.
    for tag in reversed(tags[1:]):
        start = tag.start()
        line_start = head.rfind("\n", 0, start) + 1
        if head[line_start:start].strip() == "":
            start = line_start
        end = tag.end()
        if head[end : end + 1] == "\n" and start == line_start:
            end += 1
        head = head[:start] + head[end:]
    first = ROBOTS_META_RE.search(head)
    return head[: first.start()] + new_tag + head[first.end() :]


def ensure_canonical(head: str, url: str) -> str:
    pattern = re.compile(
        r"<link\b[^>]*\brel\s*=\s*[\"']canonical[\"'][^>]*>",
        re.I,
    )
    match = pattern.search(head)
    tag = f'<link rel="canonical" href="{attr_escape(url)}">'
    if match:
        return head[: match.start()] + tag + head[match.end() :]
    anchor = re.compile(r"<meta\s+name\s*=\s*[\"']description[\"'][^>]*>", re.I)
    if anchor.search(head):
        return insert_line_after(head, anchor, tag)
    title = re.compile(r"<title\b[^>]*>.*?</title>", re.I | re.S)
    if title.search(head):
        return insert_line_after(head, title, tag)
    return insert_line_before_anchor(head, tag)


def ensure_rss_safe(head: str) -> str:
    pattern = re.compile(
        r"<link\b(?:(?!>).)*application/rss\+xml(?:(?!>).)*>",
        re.I | re.S,
    )
    tag = (
        '<link rel="alternate" type="application/rss+xml" '
        f'title="{SITE_NAME}" href="{FEED_PATH}">'
    )
    match = pattern.search(head)
    if match:
        return head[: match.start()] + tag + head[match.end() :]
    canonical = re.compile(r"<link\b[^>]*\brel\s*=\s*[\"']canonical[\"'][^>]*>", re.I)
    if canonical.search(head):
        return insert_line_after(head, canonical, tag)
    description = re.compile(r"<meta\s+name\s*=\s*[\"']description[\"'][^>]*>", re.I)
    if description.search(head):
        return insert_line_after(head, description, tag)
    title = re.compile(r"<title\b[^>]*>.*?</title>", re.I | re.S)
    if title.search(head):
        return insert_line_after(head, title, tag)
    return insert_line_before_anchor(head, tag)


def get_title(head: str) -> str:
    match = re.search(r"<title\b[^>]*>(.*?)</title>", head, re.I | re.S)
    if not match:
        return SITE_NAME
    return strip_tags(match.group(1))


def to_24_hour(hour: int, ampm: str) -> int:
    ampm = ampm.upper()
    if ampm == "AM":
        return 0 if hour == 12 else hour
    return hour if hour == 12 else hour + 12


def parse_stamp(match: re.Match[str]) -> tuple[datetime, str]:
    year = int(match.group("year"))
    month = MONTHS[match.group("month").title()]
    day = int(match.group("day"))
    if match.group("hour"):
        hour = to_24_hour(int(match.group("hour")), match.group("ampm"))
        minute = int(match.group("minute"))
        published = datetime(year, month, day, hour, minute, tzinfo=EST)
        iso = published.strftime("%Y-%m-%dT%H:%M:%S-05:00")
    else:
        published = datetime(year, month, day, tzinfo=EST)
        iso = published.strftime("%Y-%m-%d")
    return published, iso


class Story:
    def __init__(self, path: Path, document: str) -> None:
        self.path = path
        self.slug = path.stem
        self.relpath = f"stories/{path.name}"
        self.url = clean_url(self.relpath)
        head, _tail = split_head(document)
        self.headline = self._headline(document, head)
        kicker = re.search(r'<div class="featured-content">\s*<span class="category">(.*?)</span>', document, re.S)
        self.kicker = strip_tags(kicker.group(1)) if kicker else ""
        description = get_meta(head, "name", "description")
        if not description:
            raise SystemExit(f"{self.relpath} is missing a meta description")
        self.description = description
        og_image = get_meta(head, "property", "og:image")
        hero = article_hero(document)
        companion = og_companion(hero) if hero else None
        # Prefer the article's own JPEG, or a -og.jpg rendered from an SVG hero.
        # og.jpg is only the stand-in when neither exists.
        if companion and social_image_is_fallback(og_image):
            image = companion
        elif hero and is_raster_url(hero) and social_image_is_fallback(og_image):
            image = hero
        elif og_image:
            image = og_image
        elif hero:
            image = hero
        else:
            raise SystemExit(f"{self.relpath} is missing an image")
        self.image = absolutize(image)
        byline_html = self._byline_html(document)
        byline_text = strip_tags(byline_html)
        stamp = STAMP_RE.search(byline_text)
        if not stamp:
            raise SystemExit(f"{self.relpath} byline has no publication date: {byline_text!r}")
        self.published, self.iso = parse_stamp(stamp)
        # "Updated <stamp>" in the byline sets dateModified and the sitemap lastmod.
        self.modified, self.modified_iso = self.published, self.iso
        updated = re.search(r"Updated\s+(.*)", byline_text, re.S)
        if updated:
            ustamp = STAMP_RE.search(updated.group(1))
            if ustamp:
                self.modified, self.modified_iso = parse_stamp(ustamp)
        self.display_date = re.sub(
            r"\s*·\s*\d+\s+min read\b.*",
            "",
            byline_text,
            count=1,
            flags=re.I,
        ).strip()
        author = re.search(r'<a\b[^>]*href="[^"]+"[^>]*>(.*?)</a>', byline_html, re.S)
        if author:
            self.author = strip_tags(author.group(1))
        else:
            plain = re.search(r"\bBy\s+([^<]+?)\s*$", byline_text)
            self.author = plain.group(1).strip() if plain else AUTHOR_DEFAULT
        robots = get_meta(head, "name", "robots") or ""
        self.noindex = "noindex" in robots.lower()
        if not self.author:
            self.author = AUTHOR_DEFAULT

    @staticmethod
    def _headline(document: str, head: str) -> str:
        h1 = re.search(r"<h1\b[^>]*>(.*?)</h1>", document, re.S)
        if h1:
            return strip_tags(h1.group(1))
        title = get_title(head)
        suffix = f" – {SITE_NAME}"
        if title.endswith(suffix):
            return title[: -len(suffix)].strip()
        return title

    @staticmethod
    def _byline_html(document: str) -> str:
        for match in re.finditer(r'<div class="meta">(.*?)</div>', document, re.S):
            if re.search(r"\d+\s+min read", match.group(1), re.I):
                return match.group(1)
        raise SystemExit("story is missing a byline")


def load_stories() -> list[Story]:
    stories = []
    for path in sorted((ROOT / "stories").glob("*.html")):
        stories.append(Story(path, read_text(path)))
    stories.sort(key=lambda story: (story.published, story.slug), reverse=True)
    return stories


# Internal story links are root-absolute clean URLs (/stories/<slug>); older
# relative stories/<slug>.html links are still recognized.
STORY_LINK_RE = r"stories/([a-z0-9-]+)(?:\.html)?(?=[\"'?#<\s])"


def story_slugs(fragment: str) -> list[str]:
    return re.findall(STORY_LINK_RE, fragment)


def section_lastmod(document: str, by_slug: dict[str, Story]) -> str | None:
    main = re.search(r"<main\b[^>]*>(.*?)</main>", document, re.S | re.I)
    slugs = story_slugs(main.group(1)) if main else []
    if not slugs:
        slugs = story_slugs(document)
    dates = [by_slug[slug].modified for slug in slugs if slug in by_slug]
    if not dates:
        return None
    return max(dates).strftime("%Y-%m-%d")


def ld_script(payload: dict) -> str:
    raw = json.dumps(payload, ensure_ascii=False, indent=2)
    raw = raw.replace("<", "\\u003c")
    indented = "\n".join("  " + line for line in raw.split("\n"))
    return (
        '  <script type="application/ld+json">\n'
        f"{indented}\n"
        "  </script>\n"
    )


def site_json_ld() -> str:
    """WebSite and NewsMediaOrganization JSON-LD for the homepage.

    Google uses this to confirm the site name in search results and to
    connect the official social profiles listed in the site footer.
    """
    organization_id = f"{SITE}/#organization"
    person_id = f"{SITE}/#bram-basow"
    payload = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": f"{SITE}/#website",
                "name": SITE_NAME,
                "alternateName": [SITE_NAME.replace(" ", ""), *FORMER_NAMES, SITE_DOMAIN],
                "url": f"{SITE}/",
                "publisher": {"@id": organization_id},
                "inLanguage": "en-US",
            },
            {
                "@type": "NewsMediaOrganization",
                "@id": organization_id,
                "name": SITE_NAME,
                "url": f"{SITE}/",
                "logo": {
                    "@type": "ImageObject",
                    "url": PUBLISHER_LOGO,
                    "width": PUBLISHER_LOGO_WIDTH,
                    "height": PUBLISHER_LOGO_HEIGHT,
                },
                "founder": {"@id": person_id},
                "address": {
                    "@type": "PostalAddress",
                    "addressLocality": "Bowling Green",
                    "addressRegion": "OH",
                    "addressCountry": "US",
                },
                "sameAs": SAME_AS,
                "publishingPrinciples": f"{SITE}/about",
                "contactPoint": {
                    "@type": "ContactPoint",
                    "url": f"{SITE}/contact",
                    "email": EMAIL,
                    "contactType": "editorial",
                },
            },
            {
                "@type": "Person",
                "@id": person_id,
                "name": FOUNDER_NAME,
                "url": FOUNDER_URL,
            },
        ],
    }
    return ld_script(payload)


def strip_site_ld(head: str) -> str:
    """Remove a previously generated homepage WebSite/Organization block."""
    pattern = re.compile(
        r"[ \t]*<script\s+type=\"application/ld\+json\">.*?</script>[ \t]*\n?",
        re.S | re.I,
    )

    def replace(match: re.Match[str]) -> str:
        block = match.group(0)
        if any(
            token in block
            for token in (
                "WebSite",
                "NewsMediaOrganization",
                '"#website"',
                '"#organization"',
            )
        ):
            return ""
        return block

    return pattern.sub(replace, head)


def update_homepage_json_ld(head: str) -> str:
    head = strip_site_ld(head)
    if not head.endswith("\n"):
        head += "\n"
    return head + site_json_ld()


def author_json_ld(story: Story) -> dict:
    if is_bram(story.author):
        return {"@type": "Person", "name": story.author, "url": AUTHOR_PAGE}
    return {"@type": "Organization", "name": story.author}


def json_ld(story: Story) -> str:
    payload = {
        "@context": "https://schema.org",
        "@type": "NewsArticle",
        "headline": story.headline,
        "description": story.description,
        "articleSection": article_section(story),
        "image": story.image,
        "datePublished": story.iso,
        "dateModified": story.modified_iso,
        "author": author_json_ld(story),
        "publisher": {
            "@type": "Organization",
            "name": SITE_NAME,
            "logo": {
                "@type": "ImageObject",
                "url": PUBLISHER_LOGO,
                "width": PUBLISHER_LOGO_WIDTH,
                "height": PUBLISHER_LOGO_HEIGHT,
            },
        },
        "mainEntityOfPage": {"@type": "WebPage", "@id": story.url},
    }
    raw = json.dumps(payload, ensure_ascii=False, indent=2)
    raw = raw.replace("<", "\\u003c")
    indented = "\n".join("  " + line for line in raw.split("\n"))
    return (
        '  <script type="application/ld+json">\n'
        f"{indented}\n"
        "  </script>\n"
    )


def strip_newsarticle_ld(head: str) -> str:
    pattern = re.compile(
        r"[ \t]*<script\s+type=\"application/ld\+json\">.*?</script>[ \t]*\n?",
        re.S | re.I,
    )

    def replace(match: re.Match[str]) -> str:
        if "NewsArticle" in match.group(0):
            return ""
        return match.group(0)

    return pattern.sub(replace, head)


def update_story_head(head: str, story: Story) -> str:
    head = strip_newsarticle_ld(head)
    head = ensure_image_preview(head)
    head = ensure_canonical(head, story.url)
    head = ensure_rss_safe(head)
    head = ensure_meta(
        head,
        "property",
        "og:site_name",
        SITE_NAME,
        before=re.compile(r"<meta\s+property\s*=\s*[\"']og:title[\"']", re.I),
    )
    image = get_meta(head, "property", "og:image")
    if social_image_is_fallback(image):
        head = ensure_meta(head, "property", "og:image", story.image)
    elif image:
        head = set_meta(head, "property", "og:image", absolutize(image))
    twitter_image = get_meta(head, "name", "twitter:image")
    if twitter_image and social_image_is_fallback(twitter_image) and story.image != OG_IMAGE:
        head = set_meta(head, "name", "twitter:image", story.image)
    elif twitter_image:
        head = set_meta(head, "name", "twitter:image", absolutize(twitter_image))
    elif story.image != OG_IMAGE and social_image_is_fallback(image):
        head = ensure_meta(
            head,
            "name",
            "twitter:image",
            story.image,
            after=re.compile(r"<meta\s+name\s*=\s*[\"']twitter:site[\"']", re.I),
        )
    head = ensure_meta(head, "property", "og:url", story.url)
    head = ensure_meta(
        head,
        "property",
        "og:type",
        "article",
        after=re.compile(r"<meta\s+property\s*=\s*[\"']og:url[\"']", re.I),
    )
    head = ensure_meta(
        head,
        "property",
        "article:published_time",
        story.iso,
        after=re.compile(r"<meta\s+property\s*=\s*[\"']og:type[\"']", re.I),
    )
    head = ensure_meta(head, "name", "twitter:card", "summary_large_image")
    head = ensure_meta(
        head,
        "name",
        "twitter:site",
        TWITTER_SITE,
        after=re.compile(r"<meta\s+name\s*=\s*[\"']twitter:card[\"']", re.I),
    )
    if not head.endswith("\n"):
        head += "\n"
    return head + json_ld(story)


def sync_social_copy(head: str) -> str:
    """Point social title and description at the page's own title and description.

    Section templates were copied between pages, so a few social titles still
    name a different section. Visible page text is left as it is.
    """
    title = get_title(head)
    description = get_meta(head, "name", "description")
    if title and get_meta(head, "property", "og:title") not in (None, title):
        head = set_meta(head, "property", "og:title", title)
    if title and get_meta(head, "name", "twitter:title") not in (None, title):
        head = set_meta(head, "name", "twitter:title", title)
    if description and get_meta(head, "property", "og:description") not in (None, description):
        head = set_meta(head, "property", "og:description", description)
    if description and get_meta(head, "name", "twitter:description") not in (None, description):
        head = set_meta(head, "name", "twitter:description", description)
    return head


def update_page_head(head: str, url: str, *, social: bool) -> str:
    head = ensure_canonical(head, url)
    head = ensure_image_preview(head)
    head = ensure_rss_safe(head)
    if not social:
        return head
    head = sync_social_copy(head)
    title = get_title(head)
    description = get_meta(head, "name", "description")
    head = ensure_meta(
        head,
        "property",
        "og:site_name",
        SITE_NAME,
        before=re.compile(r"<meta\s+property\s*=\s*[\"']og:title[\"']", re.I),
    )
    if get_meta(head, "property", "og:title") is None and title:
        head = ensure_meta(head, "property", "og:title", title)
    if description and get_meta(head, "property", "og:description") is None:
        head = ensure_meta(
            head,
            "property",
            "og:description",
            description,
            after=re.compile(r"<meta\s+property\s*=\s*[\"']og:title[\"']", re.I),
        )
    head = ensure_meta(head, "property", "og:image", OG_IMAGE)
    head = ensure_meta(
        head,
        "property",
        "og:image:width",
        "1200",
        after=re.compile(r"<meta\s+property\s*=\s*[\"']og:image[\"']", re.I),
    )
    head = ensure_meta(
        head,
        "property",
        "og:image:height",
        "630",
        after=re.compile(r"<meta\s+property\s*=\s*[\"']og:image:width[\"']", re.I),
    )
    head = ensure_meta(
        head,
        "property",
        "og:image:alt",
        OG_ALT,
        after=re.compile(r"<meta\s+property\s*=\s*[\"']og:image:height[\"']", re.I),
    )
    head = ensure_meta(
        head,
        "property",
        "og:url",
        url,
        after=re.compile(r"<meta\s+property\s*=\s*[\"']og:image:alt[\"']", re.I),
    )
    head = ensure_meta(
        head,
        "property",
        "og:type",
        "website",
        after=re.compile(r"<meta\s+property\s*=\s*[\"']og:url[\"']", re.I),
    )
    head = ensure_meta(head, "name", "twitter:card", "summary_large_image")
    head = ensure_meta(
        head,
        "name",
        "twitter:site",
        TWITTER_SITE,
        after=re.compile(r"<meta\s+name\s*=\s*[\"']twitter:card[\"']", re.I),
    )
    if get_meta(head, "name", "twitter:title") is None and title:
        head = ensure_meta(
            head,
            "name",
            "twitter:title",
            title,
            after=re.compile(r"<meta\s+name\s*=\s*[\"']twitter:site[\"']", re.I),
        )
    if description and get_meta(head, "name", "twitter:description") is None:
        head = ensure_meta(
            head,
            "name",
            "twitter:description",
            description,
            after=re.compile(r"<meta\s+name\s*=\s*[\"']twitter:title[\"']", re.I),
        )
    head = ensure_meta(head, "name", "twitter:image", OG_IMAGE)
    return head


def ensure_archive_listing(document: str, stories: list[Story]) -> str:
    """Rewrite the archive list as every indexable story, newest first.

    Older versions only inserted missing stories, so a story later marked
    noindex stayed on the archive page and Google kept finding it.
    """
    match = re.search(r'(<ul class="archive-list">)(.*?)(</ul>)', document, re.S)
    if not match:
        raise SystemExit("archive.html is missing ul.archive-list")
    items = []
    for story in stories:
        items.append(
            "        <li>\n"
            f'          <a href="/stories/{story.slug}">{html.escape(story.headline, quote=False)}</a>\n'
            f'          <div class="meta">{html.escape(story.display_date, quote=False)}</div>\n'
            "        </li>"
        )
    inner = "\n" + "\n".join(items) + "\n      "
    return document[: match.start()] + match.group(1) + inner + match.group(3) + document[match.end() :]


def render_url(loc: str, lastmod: str, changefreq: str, priority: str) -> str:
    return (
        "  <url>\n"
        f"    <loc>{xml_text(loc)}</loc>\n"
        f"    <lastmod>{lastmod}</lastmod>\n"
        f"    <changefreq>{changefreq}</changefreq>\n"
        f"    <priority>{priority}</priority>\n"
        "  </url>"
    )


def write_sitemap(stories: list[Story], pages: dict[str, str]) -> None:
    by_slug = {story.slug: story for story in stories}
    chunks = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for relpath, changefreq, priority, kind in PUBLIC_PAGES:
        if relpath in SITEMAP_SKIP:
            continue
        document = pages[relpath]
        if kind == "section":
            lastmod = section_lastmod(document, by_slug)
            if not lastmod:
                raise SystemExit(f"{relpath} has no story to date the section")
        else:
            lastmod = STATIC_LASTMOD[relpath]
        chunks.append(render_url(clean_url(relpath), lastmod, changefreq, priority))
    for story in stories:
        chunks.append(
            render_url(story.url, story.modified.strftime("%Y-%m-%d"), "monthly", "0.6")
        )
    chunks.append("</urlset>\n")
    write_text(ROOT / "sitemap.xml", "\n".join(chunks))


def write_news_sitemap(stories: list[Story]) -> list[Story]:
    cutoff = datetime.now(timezone.utc) - NEWS_WINDOW
    recent = [story for story in stories if story.published >= cutoff]
    chunks = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"',
        '        xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">',
    ]
    for story in recent:
        published = story.iso
        if "T" not in published:
            published = story.published.strftime("%Y-%m-%dT%H:%M:%S-05:00")
        chunks.append(
            "  <url>\n"
            f"    <loc>{xml_text(story.url)}</loc>\n"
            "    <news:news>\n"
            "      <news:publication>\n"
            f"        <news:name>{xml_text(SITE_NAME)}</news:name>\n"
            "        <news:language>en</news:language>\n"
            "      </news:publication>\n"
            f"      <news:publication_date>{xml_text(published)}</news:publication_date>\n"
            f"      <news:title>{xml_text(story.headline)}</news:title>\n"
            "    </news:news>\n"
            "  </url>"
        )
    chunks.append("</urlset>\n")
    write_text(ROOT / "sitemap-news.xml", "\n".join(chunks))
    return recent


def local_image(url: str) -> tuple[int, str] | None:
    prefix = f"{SITE}/"
    if not url.startswith(prefix):
        return None
    rel = url[len(prefix) :].split("?", 1)[0].split("#", 1)[0]
    path = ROOT / rel
    if not path.is_file():
        return None
    return path.stat().st_size, MIME.get(path.suffix.lower(), "application/octet-stream")


def write_feed(stories: list[Story]) -> None:
    newest = stories[:RSS_LIMIT]
    build = format_datetime(newest[0].published) if newest else format_datetime(datetime.now(EST))
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:media="http://search.yahoo.com/mrss/">',
        "  <channel>",
        f"    <title>{xml_text(SITE_NAME)}</title>",
        f"    <link>{SITE}/</link>",
        f"    <description>{xml_text(SITE_NAME)} covers world, U.S., politics, business, technology, sports, life and leisure, and opinion.</description>",
        "    <language>en</language>",
        f"    <lastBuildDate>{xml_text(build)}</lastBuildDate>",
        f'    <atom:link href="{FEED_PATH}" rel="self" type="application/rss+xml"/>',
    ]
    for story in newest:
        lines.append("    <item>")
        lines.append(f"      <title>{xml_text(story.headline)}</title>")
        lines.append(f"      <link>{xml_text(story.url)}</link>")
        lines.append(f'      <guid isPermaLink="true">{xml_text(story.url)}</guid>')
        lines.append(f"      <pubDate>{xml_text(format_datetime(story.published))}</pubDate>")
        lines.append(f"      <description>{xml_text(story.description)}</description>")
        image_info = local_image(story.image)
        if image_info:
            length, mime = image_info
            lines.append(
                f'      <enclosure url="{xml_attr(story.image)}" length="{length}" type="{mime}"/>'
            )
            lines.append(
                f'      <media:content url="{xml_attr(story.image)}" medium="image" type="{mime}"/>'
            )
        else:
            ext = Path(story.image.split("?", 1)[0]).suffix.lower()
            mime = MIME.get(ext, "image/jpeg")
            lines.append(
                f'      <media:content url="{xml_attr(story.image)}" medium="image" type="{mime}"/>'
            )
        lines.append("    </item>")
    lines.append("  </channel>")
    lines.append("</rss>\n")
    write_text(ROOT / "feed.xml", "\n".join(lines))


# Homepage story layout, including Editor's Picks, is written only by
# tools/build_layout.py. This script rewrites heads, sitemaps, and the feed.
LAYOUT_START = "<!-- layout:start -->"
LAYOUT_END = "<!-- layout:end -->"
ITEMLIST_START = "<!-- home-itemlist:start -->"
ITEMLIST_END = "<!-- home-itemlist:end -->"


def marked_region(document: str, start: str, end: str) -> str | None:
    a, b = document.find(start), document.find(end)
    if a == -1 or b == -1 or b < a:
        return None
    return document[a : b + len(end)]


def update_documents(stories: list[Story]) -> dict[str, str]:
    by_path = {story.relpath: story for story in stories}
    pages: dict[str, str] = {}
    html_paths = (
        sorted(ROOT.glob("*.html"))
        + sorted((ROOT / "author").glob("*.html"))
        + sorted((ROOT / "stories").glob("*.html"))
    )
    for path in html_paths:
        relpath = path.relative_to(ROOT).as_posix()
        # Do not rewrite the not-found <head>. A canonical URL would undo
        # noindex. The latest-stories list is filled in separately.
        if relpath == "404.html":
            continue
        document = read_text(path)
        # build_layout.py owns these blocks. A head rewrite must not reshuffle
        # Editor's Picks or the homepage story list that mirrors them.
        layout_before = itemlist_before = None
        if relpath == "index.html":
            layout_before = marked_region(document, LAYOUT_START, LAYOUT_END)
            itemlist_before = marked_region(document, ITEMLIST_START, ITEMLIST_END)
        head, tail = split_head(document)
        if relpath.startswith("stories/"):
            head = update_story_head(head, by_path[relpath])
        else:
            head = update_page_head(head, clean_url(relpath), social=True)
            if relpath == "index.html":
                head = update_homepage_json_ld(head)
        document = head + tail
        if relpath == "index.html":
            if marked_region(document, LAYOUT_START, LAYOUT_END) != layout_before:
                raise SystemExit(
                    "update_seo.py must not change the homepage layout block, including Editor's Picks"
                )
            if marked_region(document, ITEMLIST_START, ITEMLIST_END) != itemlist_before:
                raise SystemExit(
                    "update_seo.py must not change the homepage story-list JSON-LD"
                )
        if relpath == "archive.html":
            document = ensure_archive_listing(document, [s for s in stories if not s.noindex])
        if relpath.startswith("author/"):
            document = update_author_listing(document, [s for s in stories if not s.noindex])
        write_text(path, document)
        pages[relpath] = document
    return pages


AUTHOR_START = "<!-- author-stories:start -->"
AUTHOR_END = "<!-- author-stories:end -->"


def update_author_listing(document: str, stories: list[Story]) -> str:
    """Rewrite the author page's story list: every indexable story, newest first."""
    start_at = document.find(AUTHOR_START)
    end_at = document.find(AUTHOR_END)
    if start_at == -1 or end_at == -1 or end_at < start_at:
        raise SystemExit("author page is missing author-stories markers")
    items = []
    for story in stories:
        if not is_bram(story.author):
            continue
        items.append(
            "        <li>\n"
            f'          <a href="/stories/{story.slug}">{html.escape(story.headline, quote=False)}</a>\n'
            f'          <div class="meta"><span class="category">{html.escape(section_label(story), quote=False)}</span>'
            f" · {html.escape(story.display_date, quote=False)}</div>\n"
            "        </li>"
        )
    block = "\n" + "\n".join(items) + "\n        "
    document = document[: start_at + len(AUTHOR_START)] + block + document[end_at:]
    return re.sub(
        r'(<span class="author-count">)\d+(</span>)',
        lambda m: f"{m.group(1)}{len(items)}{m.group(2)}",
        document,
    )


REDIRECT_START = "# clean-urls:start (written by tools/update_seo.py)"
REDIRECT_END = "# clean-urls:end"


def write_clean_url_redirects() -> None:
    """Send every /page.html address to its clean URL with a permanent 301."""
    path = ROOT / "_redirects"
    document = read_text(path)
    rules = ["/index.html / 301"]
    html_paths = (
        sorted(ROOT.glob("*.html"))
        + sorted((ROOT / "author").glob("*.html"))
        + sorted((ROOT / "stories").glob("*.html"))
    )
    for html_path in html_paths:
        relpath = html_path.relative_to(ROOT).as_posix()
        if relpath in ("index.html", "404.html"):
            continue
        clean = "/" + relpath[: -len(".html")]
        rules.append(f"/{relpath} {clean} 301")
    block = REDIRECT_START + "\n" + "\n".join(rules) + "\n" + REDIRECT_END
    start_at = document.find(REDIRECT_START)
    end_at = document.find(REDIRECT_END)
    if start_at == -1 or end_at == -1:
        raise SystemExit("_redirects is missing clean-urls markers")
    document = document[:start_at] + block + document[end_at + len(REDIRECT_END) :]
    write_text(path, document)


REDIRECT_MAX_DYNAMIC = 90  # Cloudflare allows 100 dynamic rules per _redirects file.
REDIRECT_MAX_STATIC = 1900  # Cloudflare allows 2,000 static rules.


def check_redirect_limits() -> None:
    """Fail loudly if _redirects would break the Cloudflare deploy.

    Cloudflare counts every rule that follows the first dynamic rule (one with
    a * splat or a :placeholder) as dynamic, and only 100 dynamic rules are
    allowed. A single dynamic rule near the top therefore turned every
    per-story rule into a dynamic one and broke the deploy at rule 101.
    Keep all static rules first and the dynamic rules last.
    """
    rules = []
    for number, raw in enumerate(read_text(ROOT / "_redirects").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        source = line.split()[0]
        rules.append((number, source, bool(re.search(r"\*|:[A-Za-z]", source))))
    first_dynamic = next((i for i, rule in enumerate(rules) if rule[2]), len(rules))
    static_count = sum(1 for rule in rules if not rule[2])
    counted_dynamic = len(rules) - first_dynamic
    if counted_dynamic > REDIRECT_MAX_DYNAMIC:
        raise SystemExit(
            f"_redirects has {counted_dynamic} rules at or after the first dynamic rule "
            f"(line {rules[first_dynamic][0]}); Cloudflare counts them all as dynamic and "
            f"allows 100 (this check stops at {REDIRECT_MAX_DYNAMIC}). Move dynamic "
            "(* or :placeholder) rules to the end of the file."
        )
    if static_count > REDIRECT_MAX_STATIC:
        raise SystemExit(f"_redirects has {static_count} static rules; the limit is 2,000.")
    print(f"_redirects: {static_count} static, {len(rules) - static_count} dynamic, "
          f"{counted_dynamic} counted as dynamic (limit 100)")


def article_section(story: Story) -> str:
    """Section named in NewsArticle JSON-LD.

    Card labels win when a story is filed in two sections. The Trump veto
    column lives under Technology and Opinion; its kicker is Opinion.
    """
    if story.slug == "tech-trump-veto":
        return "Opinion"
    return section_label(story)


def section_label(story: Story) -> str:
    if story.kicker == "Opinion":
        return "Opinion"
    if story.slug in STORY_LABELS:
        return STORY_LABELS[story.slug]
    prefix = story.slug.split("-", 1)[0]
    label = SECTION_LABELS.get(prefix)
    if not label:
        raise SystemExit(f"{story.relpath} has no homepage section label")
    return label


def render_not_found_stories(stories: list[Story]) -> str:
    """Four newest stories, in the homepage lead order, with its section and time."""
    items = []
    for story in stories[:NOT_FOUND_LATEST]:
        items.append(
            "        <li>\n"
            f'          <a href="/stories/{story.slug}">{html.escape(story.headline, quote=False)}</a>\n'
            f'          <div class="meta"><span class="category">{html.escape(section_label(story), quote=False)}</span>'
            f" · {html.escape(story.display_date, quote=False)}</div>\n"
            "        </li>"
        )
    return "\n".join(items)


def update_not_found_page(stories: list[Story]) -> None:
    path = ROOT / "404.html"
    document = read_text(path)
    start_at = document.find(NOT_FOUND_START)
    end_at = document.find(NOT_FOUND_END)
    if start_at == -1 or end_at == -1 or end_at < start_at:
        raise SystemExit("404.html is missing latest-stories markers")
    block = "\n" + render_not_found_stories(stories) + "\n        "
    updated = document[: start_at + len(NOT_FOUND_START)] + block + document[end_at:]
    head, tail = split_head(updated)
    updated = ensure_image_preview(head) + tail
    if "rel=\"canonical\"" in updated.split("</head>", 1)[0]:
        raise SystemExit("404.html gained a canonical URL")
    write_text(path, updated)


def rewrite_former_twitter() -> None:
    """Move old X/Twitter profile URLs and @handles to the configured account.

    Updates footer social links, twitter:site (and twitter:creator, if present),
    and any other hand-written profile URLs. No-op when a former handle already
    matches TWITTER_SITE. Leaves Bluesky and LinkedIn links alone.
    """
    current_handle = TWITTER_SITE.lstrip("@")
    handle_at = TWITTER_SITE if TWITTER_SITE.startswith("@") else f"@{current_handle}"
    for path in sorted(ROOT.rglob("*.html")):
        if ".git" in path.parts:
            continue
        text = read_text(path)
        new = text
        for old in FORMER_TWITTER_HANDLES:
            if old.lower() == current_handle.lower():
                continue
            new = re.sub(
                rf"https://(?:www\.)?(?:x|twitter)\.com/{re.escape(old)}\b",
                TWITTER_URL,
                new,
                flags=re.I,
            )
            new = re.sub(
                rf"(?<![\w])@{re.escape(old)}\b",
                handle_at,
                new,
                flags=re.I,
            )
        if new != text:
            path.write_text(new, encoding="utf-8")


def rewrite_former_domain() -> None:
    """Move hand-written mentions of an old domain/mailbox to the configured ones.

    No-op while site_config.SITE_DOMAIN and EMAIL still match the old values.
    """
    for path in sorted(ROOT.rglob("*.html")):
        if ".git" in path.parts:
            continue
        text = read_text(path)
        new = text
        for old in FORMER_EMAILS:
            if old != EMAIL:
                new = new.replace(old, EMAIL)
        for old in FORMER_DOMAINS:
            if old == SITE_DOMAIN:
                continue
            new = new.replace(f"https://www.{old}", SITE).replace(f"https://{old}", SITE)
            new = re.sub(rf"(?<![\w@./-]){re.escape(old)}(?![\w-])", SITE_DOMAIN, new)
        if new != text:
            path.write_text(new, encoding="utf-8")


def write_robots() -> None:
    """Keep the Sitemap lines in robots.txt on the configured domain."""
    path = ROOT / "robots.txt"
    if not path.exists():
        return
    text = read_text(path)
    new = re.sub(
        r"^Sitemap:[ \t]*\S+?/(sitemap(?:-news)?\.xml)[ \t]*$",
        lambda m: f"Sitemap: {SITE}/{m.group(1)}",
        text,
        flags=re.M,
    )
    if new != text:
        path.write_text(new, encoding="utf-8")


LLMS_LATEST = 12
LLMS_SECTIONS = [
    ("world.html", "World"),
    ("us.html", "U.S."),
    ("politics.html", "Politics"),
    ("business.html", "Business"),
    ("tech.html", "Technology"),
    ("sports.html", "Sports"),
    ("leisure.html", "Life & Leisure"),
    ("opinion.html", "Opinion"),
]


def llms_blurb(text: str, limit: int = 220) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "…"


def write_llms_txt(stories: list[Story]) -> None:
    """Write llms.txt (llmstxt.org format) so AI assistants get a plain summary of the site."""
    lines = [
        f"# {SITE_NAME}",
        "",
        f"> {SITE_NAME} is an independent digital news site based in Bowling Green, Ohio, "
        "covering world, U.S., politics, business, sports, and life & leisure. "
        "We believe in truth in our reporting, and keeping the reader informed and empowered.",
        "",
        "Our news stories are straight news: what happened, why it matters, and where the facts come from. "
        "Key facts are confirmed with at least two independent news outlets or official records, "
        "stories are written in our own words, and each news story ends with links to its sources. "
        "Commentary is labeled Opinion and kept in its own section. "
        'AI-generated images are labeled "AI-generated illustration".',
        "",
        "## Sections",
        "",
    ]
    for relpath, label in LLMS_SECTIONS:
        desc = get_meta(split_head(read_text(ROOT / relpath))[0], "name", "description") or ""
        lines.append(f"- [{label}]({clean_url(relpath)}): {html.unescape(desc)}".rstrip(": "))
    lines += [
        f"- [Games]({clean_url('games.html')}): A few daily games",
        f"- [Archive]({clean_url('archive.html')}): Every story published, newest first",
        "",
        "## Latest stories",
        "",
    ]
    opinion_slugs = set(story_slugs(read_text(ROOT / "opinion.html")))
    for story in stories[:LLMS_LATEST]:
        tag = "Opinion. " if story.slug in opinion_slugs else ""
        lines.append(f"- [{story.headline}]({story.url}): {tag}{llms_blurb(story.description)}")
    lines += [
        "",
        "## About and policies",
        "",
        f"- [About {SITE_NAME}]({SITE}/about): Who we are, editorial standards, how we use AI, corrections policy",
        f"- [Editorial standards]({SITE}/about#editorial): Two-source verification, our own words, sources listed, news and opinion kept separate",
        f"- [How we use AI]({SITE}/about#ai): Where AI tools are used and where people check the facts",
        f"- [Corrections]({SITE}/about#corrections): How to report an error and how we correct it",
        f"- [Founder and editor]({AUTHOR_PAGE}): Bram Basow, founder and editor",
        f"- [Contact]({clean_url('contact.html')}): News tips, corrections and general questions ({EMAIL})",
        f"- [Advertise with us]({clean_url('advertise.html')}): Sponsorships for local businesses",
        "",
        "## Feeds and sitemaps",
        "",
        f"- [RSS feed]({FEED_PATH}): The {RSS_LIMIT} newest stories",
        f"- [Sitemap]({SITE}/sitemap.xml): Every public page and story",
        f"- [News sitemap]({SITE}/sitemap-news.xml): Stories from the last 48 hours",
        "",
        "## Optional",
        "",
        f"- [Privacy policy]({clean_url('privacy.html')})",
        f"- [Terms of use]({clean_url('terms.html')})",
    ]
    lines.append("- [Newsletter](https://pointnorthnews.beehiiv.com/subscribe): Subscribe by email")
    for url in SAME_AS:
        host = urlparse(url).netloc.removeprefix("www.")
        name = {"bsky.app": "Bluesky", "linkedin.com": "LinkedIn", "x.com": "X"}.get(host, host)
        lines.append(f"- [{name}]({url}): Our {name} profile")
    write_text(ROOT / "llms.txt", "\n".join(lines) + "\n")


def write_indexnow_key() -> None:
    """Serve the IndexNow ownership key at /<key>.txt."""
    for old in ROOT.glob("[0-9a-f]" * 32 + ".txt"):
        if old.stem != INDEXNOW_KEY:
            old.unlink()
    write_text(ROOT / f"{INDEXNOW_KEY}.txt", INDEXNOW_KEY + "\n")


def main() -> None:
    rewrite_former_twitter()
    rewrite_former_domain()
    all_stories = load_stories()
    pages = update_documents(all_stories)
    # noindex stories keep their page but are not listed anywhere.
    stories = [story for story in all_stories if not story.noindex]
    hidden = [story.slug for story in all_stories if story.noindex]
    update_not_found_page(stories)
    write_clean_url_redirects()
    check_redirect_limits()
    write_robots()
    # Section lastmod must see the archive listing after the missing story is added.
    pages["archive.html"] = read_text(ROOT / "archive.html")
    write_sitemap(stories, pages)
    recent = write_news_sitemap(stories)
    write_feed(stories)
    write_llms_txt(stories)
    write_indexnow_key()
    print(f"stories: {len(stories)}")
    if hidden:
        print("noindex (unlisted):", ", ".join(hidden))
    print(f"news sitemap: {len(recent)}")
    for story in recent:
        print(f"  {story.iso} {story.slug}")
    print(f"feed: {min(RSS_LIMIT, len(stories))}")
    missing_archive = [
        story.slug
        for story in stories
        if story.slug not in story_slugs(pages["archive.html"])
    ]
    if missing_archive:
        print("still missing from archive:", ", ".join(missing_archive))


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        sys.exit(0)
