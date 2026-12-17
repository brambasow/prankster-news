#!/usr/bin/env python3
"""Story section labels: the top-nav highlight and the kicker above the headline.

Story pages are built by copying an existing story page as a template
(build_story.py in the staging folders). The template's top-nav highlight
(class="active" on a <nav> link) and its kicker (<span class="category"> in
.featured-content) came along unchanged, so news stories built from the
opinion story politics-trump-ukraine-talk-is-cheap highlighted "Opinion" and,
where the builder did not set the kicker itself, could show the wrong label.

apply_story_section(html, slug) sets both to the story's own section, which is
the same label the site uses everywhere else (update_seo.section_label:
Opinion when the kicker says Opinion, a per-story override, otherwise the
filename prefix). build_story.py calls it just before writing the page:

    from story_sections import apply_story_section
    h = apply_story_section(h, SLUG)

tools/check_story_sections.py verifies every story page against the same rules.
"""
from __future__ import annotations

import html as html_lib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_seo as seo  # noqa: E402

# Section label -> href of its top-nav link.
NAV_HREF = {
    "World": "/world",
    "U.S.": "/us",
    "Politics": "/politics",
    "Business": "/business",
    "Technology": "/tech",
    "Sports": "/sports",
    "Life & Leisure": "/leisure",
    "Opinion": "/opinion",
}

NAV_RE = re.compile(r"<nav>.*?</nav>", re.S)
A_RE = re.compile(r"<a\b[^>]*>")
KICKER_RE = re.compile(r'(<div class="featured-content">\s*<span class="category">)(.*?)(</span>)', re.S)


def _attr(tag: str, name: str) -> str | None:
    m = re.search(r'\s%s="([^"]*)"' % re.escape(name), tag)
    return m.group(1) if m else None


def _classes(tag: str) -> list[str]:
    return (_attr(tag, "class") or "").split()


def highlighted_nav(document: str) -> list[tuple[str, str]]:
    """Every highlighted top-nav link as (href, link text)."""
    nav = NAV_RE.search(document)
    if not nav:
        return []
    out = []
    for m in A_RE.finditer(nav.group(0)):
        tag = m.group(0)
        if "active" in _classes(tag) or _attr(tag, "aria-current"):
            end = nav.group(0).find("</a>", m.end())
            text = re.sub(r"<[^>]+>", "", nav.group(0)[m.end():end])
            out.append((_attr(tag, "href") or "", html_lib.unescape(text).strip()))
    return out


def story_kicker(document: str) -> str | None:
    m = KICKER_RE.search(document)
    return html_lib.unescape(m.group(2)).strip() if m else None


def expected_section(slug: str, document: str) -> str:
    """The section a story belongs to, by the site's own labelling rules."""
    kicker = story_kicker(document)
    if kicker == "Opinion" or slug == "tech-trump-veto":
        return "Opinion"
    if slug in seo.STORY_LABELS:
        return seo.STORY_LABELS[slug]
    prefix = slug.split("-", 1)[0]
    label = seo.SECTION_LABELS.get(prefix)
    if not label:
        raise ValueError(f"{slug}: no section label for filename prefix {prefix!r}")
    return label


def _strip_highlight(tag: str) -> str:
    cls = _attr(tag, "class")
    if cls is not None:
        rest = [c for c in cls.split() if c != "active"]
        if rest:
            tag = re.sub(r'\sclass="[^"]*"', ' class="%s"' % " ".join(rest), tag, count=1)
        else:
            tag = re.sub(r'\sclass="[^"]*"', "", tag, count=1)
    tag = re.sub(r'\saria-current="[^"]*"', "", tag)
    return tag


def _add_highlight(tag: str) -> str:
    tag = _strip_highlight(tag)
    cls = _attr(tag, "class")
    if cls is not None:
        return re.sub(r'\sclass="[^"]*"', ' class="%s active"' % cls, tag, count=1)
    return tag[:-1].rstrip() + ' class="active">'


def set_nav_highlight(document: str, section: str) -> str:
    href = NAV_HREF[section]
    nav = NAV_RE.search(document)
    if not nav:
        raise ValueError("page has no <nav>")
    block = nav.group(0)
    hits = 0

    def fix(m: re.Match) -> str:
        nonlocal hits
        tag = _strip_highlight(m.group(0))
        if _attr(tag, "href") == href:
            hits += 1
            # Business/Technology live in the dropdown; highlight the visible
            # dropdown label, the way business.html and tech.html do.
            if section in ("Business", "Technology") and hits > 1:
                return tag
            tag = _add_highlight(tag)
        return tag

    block = A_RE.sub(fix, block)
    if hits == 0:
        raise ValueError(f"nav has no link to {href}")
    return document[: nav.start()] + block + document[nav.end():]


def set_kicker(document: str, section: str) -> str:
    label = html_lib.escape(section, quote=False)
    return KICKER_RE.sub(lambda m: m.group(1) + label + m.group(3), document, count=1)


def apply_story_section(document: str, slug: str, section: str | None = None) -> str:
    """Return the page with its nav highlight and kicker set to its section."""
    section = section or expected_section(slug, document)
    document = set_nav_highlight(document, section)
    if story_kicker(document) is not None:
        document = set_kicker(document, section)
    return document
