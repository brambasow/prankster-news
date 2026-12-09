#!/usr/bin/env python3
"""Rebuild the story areas of the home page and the section pages.

Usage (from the site root, before tools/update_seo.py):

    python3 tools/build_layout.py

The home page (index.html) uses a front-page layout: a lead story with two
stacked stories beside it, an Editor's Picks row of four, a house ad, then a
strip of three stories for each section with a "More" link. Section pages use a lead
story with a "Latest" / "More in ..." rail and a row of three.
Stories come from stories/*.html (newest first). The block between
<!-- layout:start --> and <!-- layout:end --> in index.html, world.html, us.html,
politics.html, business.html, tech.html, sports.html, leisure.html and
opinion.html is rewritten. Visible section titles are replaced with a visually
hidden h1 so they stay off the page on rebuilds. Nothing else on those pages is touched.

A labeled Marrow & Meadows house ad is part of that block so a rebuild keeps it:
on the home page it sits just under Editor's Picks (before the section strips),
and on the U.S. page it sits between the lead and the row of three.
Styles live in /layout.css.

Section membership
  * a story belongs to the section named by its file prefix
    (world-, us-, politics-, business-, tech-, sports-, leisure-);
  * a story whose byline kicker is "Opinion" is also in Opinion;
  * SECTION_OVERRIDE / EXTRA_SECTIONS below handle the few exceptions.
"""
from __future__ import annotations

import html
import json
import re
import sys
from itertools import permutations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import update_seo as seo  # noqa: E402

ROOT = seo.ROOT
START, END = "<!-- layout:start -->", "<!-- layout:end -->"
ASTART, AEND = "<!-- layout-also:start -->", "<!-- layout-also:end -->"
NSTART, NEND = "<!-- layout-subnav:start -->", "<!-- layout-subnav:end -->"
SSTART, SEND = "<!-- layout-sub:start -->", "<!-- layout-sub:end -->"

# page file -> (heading label, file prefix)
SECTIONS = {
    "world": ("World", "world"),
    "us": ("U.S.", "us"),
    "politics": ("Politics", "politics"),
    "business": ("Business", "business"),
    "tech": ("Technology", "tech"),
    "sports": ("Sports", "sports"),
    "leisure": ("Life & Leisure", "leisure"),
}
# Technology is its own section page (tech.html), built from tech- stories.
# story slug -> page it belongs to instead of its file prefix
SECTION_OVERRIDE = {"us-heating-bill": "leisure"}
# story slug -> extra pages it also appears on
EXTRA_SECTIONS = {"tech-trump-veto": ["opinion"]}
# story slug -> label shown above its headline.
# us-heating-bill's Life & Leisure label also lives in update_seo.STORY_LABELS
# so the author page, 404 list and JSON-LD agree with these cards.
LABEL_OVERRIDE = {"tech-trump-veto": "Opinion", **seo.STORY_LABELS}

RAIL_MAX = 5
ROW = 3
HOME_SIDES = 2
HOME_PICKS = 4
HOME_STRIP = 3
# Front-page section strips, in display order. Each story is assigned to
# exactly one strip (opinion-kicker stories go to Opinion only; tech- stories
# go to Business). A strip is shown only when it still has HOME_STRIP unused stories.
HOME_SECTIONS = (
    ("Politics", "/politics", "politics"),
    ("Opinion", "/opinion", "opinion"),
    ("U.S.", "/us", "us"),
    ("World", "/world", "world"),
    ("Business", "/business", "business"),
    ("Sports", "/sports", "sports"),
    ("Life & Leisure", "/leisure", "leisure"),
)
HOUSE_AD_HREF = (
    "https://marrowandmeadows.com/shop/peanut-butter-biscuits"
    "?code=WELCOME20&utm_source=pointnorthnews&utm_medium=display&utm_campaign=welcome20"
)
HOUSE_AD_IMG = "/marrow-meadows-peanut-butter.jpg"

# Homepage heading outline: h1 (hidden site name) > h2 lead headline > h3 the
# two side stories and the section labels (Editor's Picks, Politics, ...) > h4
# the story headlines inside those sections. The lead is no longer a peer of
# the section labels.
HOME_SECTION_TAG = "h3"
HOME_CARD_TAG = "h4"

# Homepage story-list JSON-LD (CollectionPage + ItemList), rewritten on every
# build from the story cards actually shown, in page order.
ILSTART, ILEND = "<!-- home-itemlist:start -->", "<!-- home-itemlist:end -->"


class Card:
    def __init__(self, story: seo.Story) -> None:
        doc = seo.read_text(story.path)
        self.story = story
        self.slug = story.slug
        self.title = html.escape(story.headline, quote=False)
        m = re.search(r'<p class="deck">(.*?)</p>', doc, re.S)
        self.deck = m.group(1).strip() if m else html.escape(story.description, quote=False)
        m = re.search(r'<article\b[^>]*>.*?<img\s+([^>]*?)>', doc, re.S)
        attrs = m.group(1) if m else ""
        src = re.search(r'src="([^"]+)"', attrs)
        alt = re.search(r'alt="([^"]*)"', attrs)
        self.src = (src.group(1) if src else "og.jpg").removeprefix("../")
        self.alt = alt.group(1) if alt else ""
        self.label = LABEL_OVERRIDE.get(story.slug) or seo.section_label(story)
        self.when = html.escape(re.sub(r"^(?:Opinion|Analysis)\s*·\s*", "", story.display_date), quote=False)
        self.page = SECTION_OVERRIDE.get(story.slug, story.slug.split("-", 1)[0])
        self.opinion = story.kicker == "Opinion" or "opinion" in EXTRA_SECTIONS.get(story.slug, [])
        self.author = (story.author or "").strip()
        self.author_href = byline_author_href(doc)

    @property
    def href(self) -> str:
        return f"/stories/{self.slug}"

    def img(self, eager: bool) -> str:
        load = 'fetchpriority="high"' if eager else 'loading="lazy"'
        return f'<img src="{self.src}" alt="{self.alt}" width="1280" height="720" decoding="async" {load}>'

    def meta(self) -> str:
        return f'<span class="lx-when">{self.when}</span>'

    def kicker(self) -> str:
        return f'<span class="lx-kicker">{html.escape(self.label, quote=False)}</span>'


AUTHOR_PAGE = "/author/bram-basow"


def byline_author_href(doc: str) -> str:
    """Link on the author name in the story's own byline ('' when it has none)."""
    for m in re.finditer(r'<div class="meta">(.*?)</div>', doc, re.S):
        if re.search(r"\d+\s+min read", m.group(1), re.I):
            a = re.search(r'By\s+<a\b[^>]*href="([^"]+)"', m.group(1), re.S)
            return a.group(1) if a else ""
    return ""


def byline_html(c: Card) -> str:
    """Homepage card byline: 'By <author>'. Linked only when the story's own
    byline links that author to their author page; never linked to someone else's."""
    if not c.author:
        return ""
    name = html.escape(c.author, quote=False)
    # Bram's byline always links to his author page, even on stories whose own
    # byline still points to /about#editor.
    href = AUTHOR_PAGE if c.author == "Bram Basow" else c.author_href
    if href == AUTHOR_PAGE and c.author != "Bram Basow":
        href = ""
    if href:
        name = f'<a href="{html.escape(href, quote=True)}">{name}</a>'
    return f'<span class="lx-byline">By {name}</span>'


def lead_html(c: Card, tag: str, byline: bool = False) -> str:
    return (
        f'<article class="lx-lead"><a href="{c.href}">{c.img(True)}{c.kicker()}'
        f'<{tag} class="lx-lead-title">{c.title}</{tag}>'
        f'<p class="lx-deck">{c.deck}</p>{c.meta()}</a>{byline_html(c) if byline else ""}</article>'
    )


def rail_html(cards: list[Card], title: str) -> str:
    items = "".join(
        f'<a class="lx-rail-item" href="{c.href}">{c.kicker()}<h4>{c.title}</h4>{c.meta()}</a>'
        for c in cards
    )
    return f'<aside class="lx-rail" aria-label="{html.escape(title)}"><h3 class="lx-rail-title">{html.escape(title)}</h3>{items}</aside>'


def card_html(c: Card, eager: bool = False, byline: bool = False, tag: str = "h3") -> str:
    return (
        f'<article class="lx-card"><a href="{c.href}">{c.img(eager)}{c.kicker()}'
        f'<{tag}>{c.title}</{tag}><p class="lx-deck lx-clamp">{c.deck}</p>{c.meta()}</a>'
        f'{byline_html(c) if byline else ""}</article>'
    )


def side_html(c: Card, byline: bool = False) -> str:
    return (
        f'<article class="lx-side"><a href="{c.href}">{c.img(False)}{c.kicker()}'
        f'<h3>{c.title}</h3>{c.meta()}</a>{byline_html(c) if byline else ""}</article>'
    )


def pick_html(c: Card, byline: bool = False, tag: str = "h3") -> str:
    return (
        f'<article class="lx-pick"><a href="{c.href}">{c.img(False)}{c.kicker()}'
        f'<{tag}>{c.title}</{tag}>{c.meta()}</a>{byline_html(c) if byline else ""}</article>'
    )


def house_ad_html() -> str:
    """Compact, labeled house ad. Markup is rebuilt with the layout block."""
    href = html.escape(HOUSE_AD_HREF, quote=True)
    return (
        '<aside class="lx-house" aria-label="Advertisement">'
        '<p class="lx-house-label">Advertisement</p>'
        '<div class="lx-house-card">'
        f'<a class="lx-house-photo" href="{href}" target="_blank" rel="sponsored noopener">'
        f'<img src="{HOUSE_AD_IMG}" alt="Marrow &amp; Meadows peanut butter recipe dog biscuits" '
        'width="600" height="600" decoding="async" loading="lazy">'
        "</a>"
        '<div class="lx-house-copy">'
        '<p class="lx-house-brand">Marrow &amp; Meadows</p>'
        '<p class="lx-house-text">Ohio-baked peanut butter dog biscuits. '
        '20% off your first order with code <strong class="lx-house-code">WELCOME20</strong>.</p>'
        f'<a class="lx-house-cta" href="{href}" target="_blank" rel="sponsored noopener">Shop now</a>'
        "</div></div></aside>"
    )


def sec_head(
    name: str,
    more_href: str | None = None,
    more_label: str | None = None,
    centered: bool = False,
    tag: str = "h2",
) -> str:
    cls = "lx-sec-head lx-centered" if centered else "lx-sec-head"
    more = (
        f'<a class="lx-more" href="{html.escape(more_href, quote=True)}">{html.escape(more_label, quote=False)}</a>'
        if more_href and more_label
        else ""
    )
    label = html.escape(name, quote=False)
    return f'<div class="{cls}"><{tag}>{label}</{tag}><span class="lx-sec-rule"></span>{more}</div>'


def home_bucket(c: Card) -> str:
    """Primary home-page strip for a story. Opinion pieces are Opinion-only."""
    if c.opinion:
        return "opinion"
    if c.page == "tech":
        return "business"
    return c.page


def image_family(src: str) -> str:
    """Group near-identical art so a strip can avoid placing two side by side."""
    name = src.rsplit("/", 1)[-1].lower()
    if name.startswith("nfl-") or name == "football-field.jpg":
        return "nfl-art"
    return name


def choose_varied_row(candidates: list[Card], n: int) -> list[Card]:
    """Pick n stories, preferring the newest, without adjacent similar images."""
    if len(candidates) < n:
        return []

    def clashes(row: list[Card]) -> bool:
        return any(image_family(row[i].src) == image_family(row[i + 1].src) for i in range(len(row) - 1))

    def first_smooth(pool: list[Card]) -> list[Card] | None:
        for perm in permutations(pool):
            if not clashes(list(perm)):
                return list(perm)
        return None

    newest = candidates[:n]
    smooth = first_smooth(newest)
    if smooth:
        return smooth
    # Swap in an older story from the same section to break a clash.
    for extra in candidates[n:]:
        for i in range(n):
            trial = newest[:i] + [extra] + newest[i + 1 :]
            smooth = first_smooth(trial)
            if smooth:
                return smooth
    return newest


def render_home(cards: list[Card]) -> tuple[str, list[Card]]:
    """Front page: lead + two sides, Editor's Picks, house ad, then section strips.

    Each story URL appears once. Assignment order is the top band, then one
    strip per section, then Editor's Picks from whatever remains. Visual order
    stays lead, picks, house ad, strips.
    """
    if not cards:
        return "", []
    lead = cards[0]
    sides = cards[1 : 1 + HOME_SIDES]
    if len(sides) < HOME_SIDES:
        sides = []
    used = {lead.slug, *[c.slug for c in sides]}

    strips: list[tuple[str, str, list[Card]]] = []
    for name, href, bucket in HOME_SECTIONS:
        unused = [c for c in cards if home_bucket(c) == bucket and c.slug not in used]
        row = choose_varied_row(unused, HOME_STRIP)
        if not row:
            continue
        strips.append((name, href, row))
        used.update(c.slug for c in row)

    # Editor's Picks never shows sports stories (Bram, Dec 9, 2026): after a
    # sports story's first homepage run it lives only in the Sports section.
    leftover = [c for c in cards if c.slug not in used and home_bucket(c) != "sports"]
    if len(leftover) >= HOME_PICKS:
        picks = leftover[:HOME_PICKS]
    elif len(leftover) >= 3:
        picks = leftover[:3]
    else:
        picks = []

    shown: list[Card] = [lead] + sides + picks
    out = ['<section class="lx-front">', lead_html(lead, "h2", byline=True)]
    if sides:
        out.append(f'<div class="lx-sides">{"".join(side_html(c, byline=True) for c in sides)}</div>')
        out.append("</section>")
    if picks:
        row_cls = "lx-picks-row" + (" lx-picks-3" if len(picks) == 3 else "")
        out.append('<section class="lx-picks">')
        out.append(sec_head("Editor’s Picks", centered=True, tag=HOME_SECTION_TAG))
        out.append(
            f'<div class="{row_cls}">'
            + "".join(pick_html(c, byline=True, tag=HOME_CARD_TAG) for c in picks)
            + "</div>"
        )
        out.append("</section>")
    out.append(house_ad_html())
    for name, href, row in strips:
        out.append(
            '<section class="lx-strip">'
            + sec_head(name, href, f"More {name} →", tag=HOME_SECTION_TAG)
            + '<div class="lx-strip-row">'
            + "".join(card_html(c, byline=True, tag=HOME_CARD_TAG) for c in row)
            + "</div>"
            + "</section>"
        )
        shown.extend(row)
    return "".join(out), shown


def home_itemlist_html(shown: list[Card]) -> str:
    """CollectionPage + ItemList JSON-LD for the homepage story cards, in page order."""
    site = seo.SITE
    items = [
        {
            "@type": "ListItem",
            "position": i,
            "url": f"{site}{c.href}",
            "name": c.story.headline,
        }
        for i, c in enumerate(shown, start=1)
    ]
    payload = {
        "@context": "https://schema.org",
        "@type": "CollectionPage",
        "@id": f"{site}/#homepage",
        "url": f"{site}/",
        "name": seo.SITE_NAME,
        "mainEntity": {
            "@type": "ItemList",
            "numberOfItems": len(items),
            "itemListElement": items,
        },
    }
    raw = json.dumps(payload, ensure_ascii=False, indent=2).replace("<", "\\u003c")
    return '  <script type="application/ld+json">\n' + raw + "\n  </script>"


def set_home_itemlist(doc: str, shown: list[Card]) -> str:
    block = home_itemlist_html(shown)
    if ILSTART in doc and ILEND in doc:
        return replace_between(doc, ILSTART, ILEND, block, "index.html")
    head_end = doc.lower().find("</head>")
    if head_end == -1:
        raise SystemExit("index.html: missing </head>")
    line_start = doc.rfind("\n", 0, head_end) + 1
    insert = f"{ILSTART}\n{block}\n{ILEND}\n"
    return doc[:line_start] + insert + doc[line_start:]


def split_counts(n: int) -> tuple[int, int]:
    """Return (rail size, row size) for n stories after the lead, keeping the row at 0 or 3."""
    if n <= RAIL_MAX:
        return n, 0
    for rail in (3, 4, 5):
        if n - rail >= ROW and (n - rail) % ROW == 0:
            return rail, ROW
    return RAIL_MAX, ROW


def render_block(cards: list[Card], lead_tag: str, rail_title: str, house_ad: bool = False) -> tuple[str, list[Card]]:
    """Return the markup and the stories actually shown.

    house_ad places the house ad after the lead (and rail), before the row of three.
    """
    cards = cards[: 1 + RAIL_MAX + ROW]
    if not cards:
        return house_ad_html() if house_ad else "", []
    lead, rest = cards[0], cards[1:]
    rail_n, row_n = split_counts(len(rest))
    rail, row = rest[:rail_n], rest[rail_n : rail_n + row_n]
    shown = [lead] + rail + row
    top_cls = "lx-top" + ("" if rail else " lx-solo")
    out = f'<section class="{top_cls}">{lead_html(lead, lead_tag)}'
    if rail:
        out += rail_html(rail, rail_title)
    out += "</section>"
    if house_ad:
        out += house_ad_html()
    if row:
        out += '<section class="lx-row">' + "".join(card_html(c) for c in row) + "</section>"
    return out, shown


def also_html(cards: list[Card]) -> str:
    return (
        f'<section class="lx-also"><div class="lx-also-head"><h2>Also on {html.escape(seo.SITE_NAME)}</h2></div>'
        '<div class="lx-also-row">' + "".join(card_html(c) for c in cards) + "</div></section>"
    )


def subnav_html(page: str, page_label: str, anchor: str, label: str) -> str:
    """Plain text sub-nav under the page title: the page itself, then each subsection."""
    return (
        '<nav class="lx-subnav" aria-label="' + html.escape(page_label) + ' sections">'
        f'<a href="#{page}-news">{html.escape(page_label)}</a>'
        f'<a href="#{anchor}">{html.escape(label)}</a></nav>'
    )


def sub_html(anchor: str, label: str, block: str) -> str:
    if not block:
        return ""
    return (
        f'<section class="lx-sub" id="{anchor}"><div class="lx-sub-head"><h2>{html.escape(label)}</h2></div>'
        f"{block}</section>"
    )



def hide_section_title(doc: str, label: str) -> str:
    """Replace the visible section heading with a visually hidden h1."""
    def repl(m: re.Match[str]) -> str:
        attrs = m.group(1)
        attrs = re.sub(r'\s+id="[^"]*"', "", attrs)
        if "lx-sr" not in attrs:
            attrs = re.sub(r'class="([^"]*)"', r'class="\1 lx-sr"', attrs, count=1)
        return f"<h1{attrs}>{html.escape(label, quote=False)}</h1>"

    new, n = re.subn(
        r'<h[12](\s+[^>]*\bclass="[^"]*\bsection-title\b[^"]*"[^>]*)>[^<]*</h[12]>',
        repl,
        doc,
        count=1,
        flags=re.I,
    )
    if n:
        return new
    return re.sub(
        r"(<main\b[^>]*>)",
        r"\1\n      <h1 class=\"section-title lx-sr\">" + html.escape(label, quote=False) + r"</h1>",
        doc,
        count=1,
        flags=re.I,
    )


def replace_between(doc: str, start: str, end: str, body: str, where: str) -> str:
    a, b = doc.find(start), doc.find(end)
    if a == -1 or b == -1 or b < a:
        raise SystemExit(f"{where}: missing {start} / {end}")
    return doc[: a + len(start)] + "\n" + body + "\n" + doc[b:]


def main() -> None:
    stories = [s for s in seo.load_stories() if not s.noindex]
    cards = [Card(s) for s in stories]  # newest first
    pages: dict[str, list[Card]] = {"index": cards}
    for page, (_label, _prefix) in SECTIONS.items():
        pages[page] = [c for c in cards if c.page == page]
    pages["opinion"] = [c for c in cards if c.opinion]

    for page, members in pages.items():
        path = ROOT / f"{page}.html"
        doc = seo.read_text(path)
        if page == "index":
            body, shown = render_home(members)
            new = replace_between(doc, START, END, body, path.name)
            new = set_home_itemlist(new, shown)
        else:
            label = SECTIONS[page][0] if page in SECTIONS else "Opinion"
            body, shown = render_block(members, "h3", f"More in {label}", house_ad=(page == "us"))
            new = replace_between(doc, START, END, body, path.name)
            new = hide_section_title(new, label)
            if ASTART in new:
                if len(shown) <= 1 + RAIL_MAX:  # no row of three of its own
                    others = [c for c in cards if c not in members][:ROW]
                    also = also_html(others) if len(others) == ROW else ""
                else:
                    also = ""
                new = replace_between(new, ASTART, AEND, also, path.name)
        seo.write_text(path, new)
        print(f"{path.name}: {len(shown)} stories")


if __name__ == "__main__":
    main()
