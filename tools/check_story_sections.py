#!/usr/bin/env python3
"""Check that every story page's top-nav highlight and kicker match its section.

Fails (exit 1) when a page in stories/ has:
  * a highlighted top-nav item (class="active" or aria-current on a <nav> link)
    that is not the story's own section, e.g. a Politics news story that
    highlights "Opinion" because it was copied from an opinion template;
  * more than one highlighted top-nav item;
  * a kicker (<span class="category"> above the headline) that is not the
    story's own section, e.g. "News" on a site that has no News section.

The story's section is tools/story_sections.expected_section, the same label
the homepage and section pages use. Older stories with no nav highlight or no
kicker are left alone; only a highlight or kicker that is present and wrong
fails. tools/story_sections.apply_story_section fixes a page.

Run from the site root:

    python3 tools/check_story_sections.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import story_sections as ss  # noqa: E402


def main() -> int:
    fails: list[str] = []
    pages = sorted((ROOT / "stories").glob("*.html"))
    for path in pages:
        slug = path.stem
        doc = path.read_text(encoding="utf-8")
        try:
            section = ss.expected_section(slug, doc)
        except ValueError as e:
            fails.append(str(e))
            continue
        want = ss.NAV_HREF[section]
        nav = ss.highlighted_nav(doc)
        if len(nav) > 1:
            fails.append(f"{path.relative_to(ROOT)}: {len(nav)} top-nav items highlighted {nav}")
        for href, text in nav:
            if href != want:
                fails.append(
                    f"{path.relative_to(ROOT)}: top nav highlights {text!r} ({href}) "
                    f"but the story's section is {section} ({want})"
                )
        kicker = ss.story_kicker(doc)
        if kicker is not None and kicker != section:
            fails.append(
                f"{path.relative_to(ROOT)}: kicker says {kicker!r} but the story's section is {section!r}"
            )
    for f in fails:
        print("FAIL " + f)
    if fails:
        print(f"\nRESULT: {len(fails)} FAILED across {len(pages)} story pages")
        return 1
    print(f"RESULT: ALL PASS ({len(pages)} story pages: nav highlight and kicker match the section)")
    return 0




# ---------------------------------------------------------------------------
# Body subheadings.
#
# Added 2026-12-16 after the Pretti/Ochoa story (published Dec. 16, 7:00 AM ET)
# went live with no subheadings in its body, so it read as one long block.
# Its draft had no section headings and the page was built straight from it.
# Every story page must have at least one subheading in its body: an <h2>
# (the style used by stories since Dec. 8) or a bold subhead line written as
# <p><strong>...</strong></p> (the style used by older stories). Stories that
# were already on the site without subheadings on Dec. 16, 2026 are listed in
# NO_SUBHEADINGS_ALLOWED and are left alone; any other story page without a
# body subheading fails.
# ---------------------------------------------------------------------------

import html as html_lib  # noqa: E402
import re  # noqa: E402

NO_SUBHEADINGS_ALLOWED = {
    "politics-world-liberty",
    "sports-brewers-champions",
    "sports-value-world-series",
    "tech-anthropic-ipo",
    "us-election-day",
    "us-midterms",
    "us-senate-control",
    "world-france-turmoil",
    "world-lula",
    "world-musk",
    "world-war-at-pump",
}

_ARTICLE_RE = re.compile(r'<article class="featured">(.*?)</article>', re.S)
_H_RE = re.compile(r"<h([2-4])\b([^>]*)>(.*?)</h\1>", re.S)
_P_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S)
_BOLD_ONLY_RE = re.compile(r"\s*<(strong|b)\b[^>]*>(.*?)</\1>\s*", re.S)


def story_body(document: str) -> str | None:
    """The story text after the key-facts box (or the byline if there is none)."""
    m = _ARTICLE_RE.search(document)
    if not m:
        return None
    art = m.group(1)
    end = art.find("</aside>", art.find('class="key-facts"'))
    if 'class="key-facts"' in art and end != -1:
        return art[end + len("</aside>"):]
    meta = re.search(r'<div class="meta">.*?</div>', art, re.S)
    return art[meta.end():] if meta else art


def body_subheadings(document: str) -> list[str]:
    body = story_body(document)
    if body is None:
        return []
    out = []
    for m in _H_RE.finditer(body):
        if "kf-title" in m.group(2):
            continue
        text = html_lib.unescape(re.sub(r"<[^>]+>", "", m.group(3))).strip()
        if text:
            out.append(text)
    for m in _P_RE.finditer(body):
        b = _BOLD_ONLY_RE.fullmatch(m.group(1))
        if b:
            text = html_lib.unescape(re.sub(r"<[^>]+>", "", b.group(2))).strip()
            if text:
                out.append(text)
    return out


def check_subheadings() -> int:
    fails: list[str] = []
    pages = sorted((ROOT / "stories").glob("*.html"))
    allowed_seen = 0
    for path in pages:
        slug = path.stem
        doc = path.read_text(encoding="utf-8")
        heads = body_subheadings(doc)
        if heads:
            continue
        if slug in NO_SUBHEADINGS_ALLOWED:
            allowed_seen += 1
            continue
        fails.append(
            f"{path.relative_to(ROOT)}: the story body has no subheadings "
            "(add section headings, as <h2> lines, at the natural breaks in the body)"
        )
    for f in fails:
        print("FAIL " + f)
    if fails:
        print(f"\nRESULT: {len(fails)} FAILED: story body without subheadings")
        return 1
    print(
        f"RESULT: ALL PASS ({len(pages)} story pages have body subheadings, "
        f"or are older stories listed as exceptions: {allowed_seen})"
    )
    return 0


if __name__ == "__main__":
    rc = main()
    rc_sub = check_subheadings()
    sys.exit(rc or rc_sub)
