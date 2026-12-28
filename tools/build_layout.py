#!/usr/bin/env python3
"""Rebuild the story areas of the home page and the section pages.

Usage (from the site root, before tools/update_seo.py):

    python3 tools/build_layout.py
    python3 tools/build_layout.py --date 2026-12-14   # picks date override
    PICKS_DATE=2026-12-14 python3 tools/build_layout.py

The home page (index.html) uses a front-page layout: a lead story with two
stacked stories beside it, an Editor's Picks row of four, a house ad, then a
strip of three stories for each section with a "More" link. Editor's Picks
rotates once per America/New_York date (see select_rendered_picks). The same
date rebuilds to the same picks unless the leftover pool changes, which is
what a 7/8/9 AM ET publish does when it pulls different stories into the lead,
sides, or section strips. Section pages use a lead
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

import hashlib
import html
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from itertools import permutations
from pathlib import Path
from zoneinfo import ZoneInfo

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
# Editor's Picks. The Eastern calendar date is the rotation seed. Prefer a
# 30-day leftover pool, then 45, and only then widen. At most two stories from
# one visible section when the pool can fill the row that way.
ET = ZoneInfo("America/New_York")
PICKS_SECTION_CAP = 2
PICKS_WINDOW_DAYS = (30, 45, 60, 90, 120, 180, 365)
# Stories that Editor's Picks must never show (Bram, Dec 16, 2026: keep the
# Epstein bill opinion story out for good). The stories themselves stay published.
PICKS_EXCLUDED = frozenset({"politics-epstein-bill-veto-odds"})
# Stories held in Editor's Picks for a range of Eastern dates, inclusive:
# slug -> (first day, last day). Bram, Dec 16, 2026: keep CEO pay up through
# Sunday, Dec 20, starting Dec 17. Before the first day and after the last day
# the story rotates normally again. A pin applies only while the story is eligible
# (not shown elsewhere on the homepage, not sports, not retired).
PICKS_PINNED = {
    "business-ceo-pay": (date(2026, 12, 17), date(2026, 12, 20)),
    # Bram, Dec 28, 2026: hold these stories through Sunday, Jan 3, 2027.
    "leisure-clint-eastwood-tribute": (date(2026, 12, 28), date(2027, 1, 3)),
    "politics-trump-ukraine-talk-is-cheap": (date(2026, 12, 28), date(2027, 1, 3)),
    "us-heating-bill": (date(2026, 12, 28), date(2027, 1, 3)),
}
# Bram, Dec 28, 2026: only these stories, and only while their PICKS_PINNED
# range is active, may appear in both Editor's Picks and a section strip.
# The lead and side stories are never duplicated.
PICKS_STRIP_DUPLICATES = frozenset({
    "leisure-clint-eastwood-tribute",
    "politics-trump-ukraine-talk-is-cheap",
})
# Homepage lead held for a range of Eastern dates, inclusive: slug -> (first
# day, last day). Normally the newest story leads. The pin applies only once the
# story is published; after the last day the newest story leads again.
# Bram, Dec 17, 2026 (standing rule): every newly published article must take
# over the main lead spot on the homepage; never leave an older story pinned
# ahead of a newer one. The Dec 17 pin on the 7 AM Epstein files veto story was
# removed the same afternoon so the 3 PM Senate override story leads. Keep this
# empty unless Bram asks for a pin.
HOME_LEAD_PINNED: dict[str, tuple[date, date]] = {}
# Editor's Picks rotates once per Eastern date. index.html records the Eastern
# date its picks row was built for in this marker. A rebuild for the same date
# keeps the row already on the page while that row is still valid, so a late or
# repeated run on the same date never overwrites it (including a manual swap).
PICKS_DATE_RE = re.compile(r"<!-- editors-picks-date: (\d{4}-\d{2}-\d{2}) -->")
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
    """Homepage card byline: 'By <author>'. Bram's byline ("Bram B.") links to his
    author page; "PN News Staff" (and anyone else) is plain text, never linked to
    Bram's personal page."""
    if not c.author:
        return ""
    name = html.escape(c.author, quote=False)
    if seo.is_bram(c.author):
        name = f'<a href="{AUTHOR_PAGE}">{name}</a>'
    return f'<span class="lx-byline">By {name}</span>'


# Sports page lead videos, independent of the article content: slug -> (iframe_html, caption_inner_html).
SPORTS_VIDEO_LEAD_STORIES = {
    "sports-broncos-disputed-fumble-afc-top-seed": (
        "<iframe width=\"550\" height=\"309\" src=\"https://www.youtube.com/embed/dmfTnfHs5A4?feature=oembed\" frameborder=\"0\" allow=\"accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share\" referrerpolicy=\"strict-origin-when-cross-origin\" allowfullscreen title=\"TD, PB13 🧊 #broncos #nfl #touchdown #highlight #christmas\"></iframe>",
        "Video: <a href=\"https://www.youtube.com/watch?v=dmfTnfHs5A4\" target=\"_blank\" rel=\"noopener\">Denver Broncos on YouTube</a>",
    ),
}


def lead_html(c: Card, tag: str, byline: bool = False, video_lead: bool = False) -> str:
    if video_lead and c.slug in SPORTS_VIDEO_LEAD_STORIES:
        iframe, caption = SPORTS_VIDEO_LEAD_STORIES[c.slug]
        cap_html = f'<figcaption class="lx-lead-video-caption">{caption}</figcaption>' if caption else ""
        media = (
            '<figure class="lx-lead-video">'
            f'<div class="lx-lead-video-player">{iframe}</div>'
            f'{cap_html}</figure>'
        )
        return (
            f'<article class="lx-lead lx-video-lead">{media}'
            f'<a href="{c.href}">{c.kicker()}'
            f'<{tag} class="lx-lead-title">{c.title}</{tag}>'
            f'<p class="lx-deck">{c.deck}</p>{c.meta()}</a>{byline_html(c) if byline else ""}</article>'
        )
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


def published_on(c: Card) -> date:
    """Calendar date printed on the byline. Stamps are parsed as that date."""
    return c.story.published.date()


def is_sports_card(c: Card) -> bool:
    """Sports never appears in Editor's Picks (PR #82), including an opinion
    column filed under sports-."""
    if c.slug.startswith("sports-") or c.page == "sports" or home_bucket(c) == "sports":
        return True
    return c.label.strip().lower() == "sports"


def is_retired(c: Card) -> bool:
    """Noindex is how a stale story is retired: the page stays up, and the
    story is left out of the homepage, sitemaps, feed, and archive."""
    return bool(c.story.noindex)


def picks_section(c: Card) -> str:
    """Visible kicker (Opinion, World, Technology, ...), not the strip bucket."""
    return c.label.strip().lower()


def home_order(cards: list[Card], day: date) -> list[Card]:
    """Cards in homepage order for the Eastern date day: newest first, except
    that a story in HOME_LEAD_PINNED for that day (and already published) is
    moved to the front so it is the lead. Applying it twice gives the same order."""
    pinned = [
        c
        for c in cards
        if c.slug in HOME_LEAD_PINNED
        and HOME_LEAD_PINNED[c.slug][0] <= day <= HOME_LEAD_PINNED[c.slug][1]
        and published_on(c) <= day
    ]
    if not pinned:
        return list(cards)
    lead = max(pinned, key=lambda c: (c.story.published, c.slug))
    return [lead] + [c for c in cards if c is not lead]


def assign_front(
    cards: list[Card],
) -> tuple[Card | None, list[Card], list[tuple[str, str, list[Card]]]]:
    """Lead, two sides, then one strip per section. Newest stories win.

    Editor's Picks is not assigned here. Strips consume stories before picks,
    which is what keeps a story from appearing twice on the homepage.
    """
    if not cards:
        return None, [], []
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
    return lead, sides, strips


def used_slugs(
    lead: Card | None,
    sides: list[Card],
    strips: list[tuple[str, str, list[Card]]],
) -> set[str]:
    used: set[str] = set()
    if lead is not None:
        used.add(lead.slug)
    used.update(c.slug for c in sides)
    for _name, _href, row in strips:
        used.update(c.slug for c in row)
    return used


def is_pinned(slug: str, day: date) -> bool:
    span = PICKS_PINNED.get(slug)
    return span is not None and span[0] <= day <= span[1]


def picks_blocked_slugs(
    lead: Card | None,
    sides: list[Card],
    strips: list[tuple[str, str, list[Card]]],
    day: date | None = None,
) -> set[str]:
    """Stories Editor's Picks may not repeat on day. Only an explicitly allowed
    story that is pinned that day may also remain in its section strip."""
    used = used_slugs(lead, sides, strips)
    if day is None or lead is None:
        return used
    top = {lead.slug, *[c.slug for c in sides]}
    for _name, _href, row in strips:
        for c in row:
            if c.slug in PICKS_STRIP_DUPLICATES and is_pinned(c.slug, day) and c.slug not in top:
                used.discard(c.slug)
    return used


def front_leftover(cards: list[Card], day: date | None = None) -> list[Card]:
    """Non-sports, non-retired stories not already placed on the front page,
    plus any active pin allowed to appear in both picks and a section strip."""
    lead, sides, strips = assign_front(cards)
    if lead is None:
        return []
    used = picks_blocked_slugs(lead, sides, strips, day)
    return [
        c
        for c in cards
        if c.slug not in used and not is_sports_card(c) and not is_retired(c)
    ]


def rotation_key(day: date, slug: str) -> str:
    """Stable rank for one story on one Eastern date. Independent of pool order,
    so a morning publish that adds one leftover does not reshuffle the rest."""
    return hashlib.sha256(f"{day.isoformat()}:{slug}".encode()).hexdigest()


def ranked(cards: list[Card], day: date) -> list[Card]:
    return sorted(cards, key=lambda c: (rotation_key(day, c.slug), c.slug))


def take_picks(
    candidates: list[Card],
    already: list[Card],
    cap: int | None,
    limit: int,
) -> list[Card]:
    chosen = list(already)
    counts: dict[str, int] = {}
    seen = {c.slug for c in chosen}
    for c in chosen:
        sec = picks_section(c)
        counts[sec] = counts.get(sec, 0) + 1
    for c in candidates:
        if len(chosen) >= limit:
            break
        if c.slug in seen or is_sports_card(c) or is_retired(c):
            continue
        sec = picks_section(c)
        if cap is not None and counts.get(sec, 0) >= cap:
            continue
        chosen.append(c)
        seen.add(c.slug)
        counts[sec] = counts.get(sec, 0) + 1
    return chosen


def pool_can_rotate(pool: list[Card], avoid: set[str]) -> bool:
    """True when the pool can fill the row without yesterday's stories and
    with at most PICKS_SECTION_CAP from each visible section."""
    fresh = [c for c in pool if c.slug not in avoid]
    return len(take_picks(fresh, [], PICKS_SECTION_CAP, HOME_PICKS)) >= HOME_PICKS


def picks_pool(leftover: list[Card], day: date, avoid: set[str]) -> list[Card]:
    """Prefer the last 30 days, then 45. Widen only when that pool is too small
    to rotate (fill the row, skip yesterday, mix sections)."""
    eligible = [
        c
        for c in leftover
        if published_on(c) <= day
        and not is_sports_card(c)
        and not is_retired(c)
        and c.slug not in PICKS_EXCLUDED
    ]
    best = eligible
    windows: tuple[int | None, ...] = (*PICKS_WINDOW_DAYS, None)
    for days in windows:
        if days is None:
            pool = eligible
        else:
            cutoff = day - timedelta(days=days)
            pool = [c for c in eligible if published_on(c) >= cutoff]
        best = pool
        if pool_can_rotate(pool, avoid):
            break
    # An active, eligible pin stays in the pool even when it is older than the
    # preferred window.
    in_best = {c.slug for c in best}
    missing = [c for c in eligible if is_pinned(c.slug, day) and c.slug not in in_best]
    if missing:
        return best + missing
    return best


def choose_picks(pool: list[Card], day: date, avoid: set[str]) -> list[Card]:
    """Deterministic row for `day`. Skip `avoid` (yesterday) and cap sections
    while the pool allows; relax those constraints only to fill the row.
    Fewer than three stories hides the row, matching the previous layout."""
    pool = [c for c in pool if c.slug not in PICKS_EXCLUDED]
    # Pinned stories take their slots first, even if they were in yesterday's
    # row, and count toward the section cap. The other slots rotate as usual.
    pinned = sorted(
        (
            c
            for c in pool
            if c.slug in PICKS_PINNED
            and PICKS_PINNED[c.slug][0] <= day <= PICKS_PINNED[c.slug][1]
            and not is_sports_card(c)
            and not is_retired(c)
        ),
        key=lambda c: (c.story.published, c.slug),
        reverse=True,
    )[:HOME_PICKS]
    pinned_slugs = {c.slug for c in pinned}
    fresh = ranked([c for c in pool if c.slug not in avoid and c.slug not in pinned_slugs], day)
    held = ranked([c for c in pool if c.slug in avoid and c.slug not in pinned_slugs], day)
    chosen = take_picks(fresh, pinned, PICKS_SECTION_CAP, HOME_PICKS)
    if len(chosen) < HOME_PICKS:
        chosen = take_picks(fresh, chosen, None, HOME_PICKS)
    if len(chosen) < HOME_PICKS:
        chosen = take_picks(held, chosen, PICKS_SECTION_CAP, HOME_PICKS)
    if len(chosen) < HOME_PICKS:
        chosen = take_picks(held, chosen, None, HOME_PICKS)
    if len(chosen) < 3:
        return []
    return sorted(chosen[:HOME_PICKS], key=lambda c: (c.story.published, c.slug), reverse=True)


def historical_picks(cards: list[Card], end: date) -> dict[date, list[Card]]:
    """Picks the algorithm would have published on each date through `end`.

    Each day sees only stories whose byline date is on or before that day, so
    a story published at 9 AM ET is not part of yesterday's row. The chain is
    how today's row avoids yesterday's set.
    """
    dated = [c for c in cards if not is_retired(c)]
    if not dated:
        return {}
    earliest = min(published_on(c) for c in dated)
    out: dict[date, list[Card]] = {}
    prior: list[Card] = []
    day = earliest
    while day <= end:
        corpus = home_order([c for c in dated if published_on(c) <= day], day)
        avoid = {c.slug for c in prior}
        chosen = choose_picks(picks_pool(front_leftover(corpus, day), day, avoid), day, avoid)
        out[day] = chosen
        prior = chosen
        day += timedelta(days=1)
    return out


def select_rendered_picks(cards: list[Card], picks_date: date) -> list[Card]:
    """Picks for the homepage actually being written.

    Same `picks_date` and the same leftover pool always return the same row.
    A past override whose historical row is now sitting in the lead or a strip
    is rechosen from stories that are still off the rest of this page, so a
    test date cannot duplicate a card that is already shown.
    """
    cards = home_order(cards, picks_date)
    lead, sides, strips = assign_front(cards)
    if lead is None:
        return []
    used = picks_blocked_slugs(lead, sides, strips, picks_date)
    page_left = [
        c
        for c in cards
        if c.slug not in used
        and published_on(c) <= picks_date
        and not is_sports_card(c)
        and not is_retired(c)
        and c.slug not in PICKS_EXCLUDED
    ]
    history = historical_picks(cards, picks_date)
    chosen = history.get(picks_date, [])
    page_slugs = {c.slug for c in page_left}
    required = {c.slug for c in page_left if is_pinned(c.slug, picks_date)}
    chosen_slugs = {c.slug for c in chosen}
    if (
        len(chosen) >= 3
        and all(c.slug in page_slugs for c in chosen)
        and required <= chosen_slugs
    ):
        return chosen
    prior = history.get(picks_date - timedelta(days=1), [])
    avoid = {c.slug for c in prior}
    return choose_picks(picks_pool(page_left, picks_date, avoid), picks_date, avoid)


def picks_marker_date(doc: str) -> date | None:
    """Eastern date recorded for the picks row in index.html, if any."""
    m = PICKS_DATE_RE.search(doc)
    if not m:
        return None
    try:
        return date.fromisoformat(m.group(1))
    except ValueError:
        return None


def set_picks_marker(doc: str, day: date) -> str:
    marker = f"<!-- editors-picks-date: {day.isoformat()} -->"
    if PICKS_DATE_RE.search(doc):
        return PICKS_DATE_RE.sub(marker, doc, count=1)
    at = doc.find(START)
    if at == -1:
        raise SystemExit(f"index.html: missing {START}")
    line_start = doc.rfind("\n", 0, at) + 1
    indent = doc[line_start:at]
    return doc[:line_start] + indent + marker + "\n" + doc[line_start:]


def current_pick_slugs(doc: str) -> list[str]:
    start, end = doc.find(START), doc.find(END)
    block = doc[start:end] if start != -1 and end != -1 else ""
    return re.findall(r'<article class="lx-pick"><a href="/stories/([^"]+)">', block)


def picks_row_problem(doc: str, cards: list[Card], picks_date: date) -> str | None:
    """None when the picks row on index.html is still valid for `picks_date`,
    otherwise a short reason.

    Valid means three or four different stories that are all still eligible:
    not shown elsewhere on the homepage (except an active pin explicitly allowed
    to remain in its section strip), not sports, not retired, not excluded
    and already published, and the row contains every eligible active pin. A row that breaks one of those may be rebuilt, for
    example when a publish moves a pick into the lead or a section strip.
    """
    slugs = current_pick_slugs(doc)
    if not 3 <= len(slugs) <= HOME_PICKS:
        return f"row has {len(slugs)} picks"
    if len(set(slugs)) != len(slugs):
        return "row repeats a story"
    cards = home_order(cards, picks_date)
    lead, sides, strips = assign_front(cards)
    if lead is None:
        return "homepage has no lead story"
    used = picks_blocked_slugs(lead, sides, strips, picks_date)
    by_slug = {c.slug: c for c in cards}
    for slug in slugs:
        c = by_slug.get(slug)
        if c is None:
            return f"{slug} is not a published story"
        if slug in used:
            return f"{slug} is shown elsewhere on the homepage"
        if slug in PICKS_EXCLUDED:
            return f"{slug} is excluded from Editor's Picks"
        if is_sports_card(c):
            return f"{slug} is a sports story"
        if is_retired(c):
            return f"{slug} is retired"
        if published_on(c) > picks_date:
            return f"{slug} is not yet published on {picks_date.isoformat()}"
    for c in cards:
        if (
            is_pinned(c.slug, picks_date)
            and c.slug not in slugs
            and c.slug not in used
            and c.slug not in PICKS_EXCLUDED
            and not is_sports_card(c)
            and not is_retired(c)
            and published_on(c) <= picks_date
        ):
            return f"row is missing pinned story {c.slug}"
    return None


def kept_same_day_picks(
    doc: str, cards: list[Card], picks_date: date
) -> list[Card] | None:
    """The picks row already on index.html when it was built for `picks_date`
    and is still valid; otherwise None (the row is rotated as usual)."""
    if picks_marker_date(doc) != picks_date:
        return None
    if picks_row_problem(doc, cards, picks_date) is not None:
        return None
    by_slug = {c.slug: c for c in cards}
    return [by_slug[slug] for slug in current_pick_slugs(doc)]


def render_home(
    cards: list[Card],
    picks_date: date | None = None,
    keep_picks: list[Card] | None = None,
) -> tuple[str, list[Card]]:
    """Front page: lead + two sides, Editor's Picks, house ad, then section strips.

    Each story URL appears once, except an active pin in PICKS_STRIP_DUPLICATES,
    which may appear in Editor's Picks and its section strip. Assignment order
    is the top band, then one strip per section, then Editor's Picks. Visual order
    stays lead, picks, house ad, strips. Picks are seeded by the America/New_York
    date (`picks_date`, or today in that zone).
    """
    if picks_date is None:
        picks_date = datetime.now(ET).date()
    if not cards:
        return "", []
    cards = home_order(cards, picks_date)
    lead, sides, strips = assign_front(cards)
    if lead is None:
        return "", []
    picks = list(keep_picks) if keep_picks is not None else select_rendered_picks(cards, picks_date)
    if keep_picks is not None:
        kept_doc = START + "".join(pick_html(c) for c in picks) + END
        if picks_row_problem(kept_doc, cards, picks_date) is not None:
            picks = select_rendered_picks(cards, picks_date)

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


def render_block(cards: list[Card], lead_tag: str, rail_title: str, house_ad: bool = False, video_lead: bool = False) -> tuple[str, list[Card]]:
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
    out = f'<section class="{top_cls}">{lead_html(lead, lead_tag, video_lead=video_lead)}'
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


def parse_args(argv: list[str] | None = None) -> tuple[date, bool]:
    """Return (picks date, home_only).

    `--date` / `--picks-date` and the PICKS_DATE environment variable override
    the America/New_York date used to seed Editor's Picks. The flag wins when
    both are set. `--home-only` rewrites index.html and leaves section pages.
    """
    if argv is None:
        argv = sys.argv[1:]
    chosen: str | None = None
    home_only = False
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--home-only":
            home_only = True
        elif arg in ("--date", "--picks-date"):
            i += 1
            if i >= len(argv):
                raise SystemExit(f"{arg} needs a YYYY-MM-DD value")
            chosen = argv[i]
        elif arg.startswith("--date=") or arg.startswith("--picks-date="):
            chosen = arg.split("=", 1)[1]
        else:
            raise SystemExit(f"unknown argument: {arg}")
        i += 1
    if chosen is None:
        env = os.environ.get("PICKS_DATE", "").strip()
        chosen = env or None
    if not chosen:
        return datetime.now(ET).date(), home_only
    try:
        return date.fromisoformat(chosen), home_only
    except ValueError:
        raise SystemExit(f"invalid picks date: {chosen!r} (expected YYYY-MM-DD)") from None


def main(argv: list[str] | None = None) -> None:
    picks_date, home_only = parse_args(argv)
    stories = [s for s in seo.load_stories() if not s.noindex]
    cards = [Card(s) for s in stories]  # newest first
    pages: dict[str, list[Card]] = {"index": cards}
    if not home_only:
        for page, (_label, _prefix) in SECTIONS.items():
            pages[page] = [c for c in cards if c.page == page]
        pages["opinion"] = [c for c in cards if c.opinion]

    for page, members in pages.items():
        path = ROOT / f"{page}.html"
        doc = seo.read_text(path)
        if page == "index":
            keep = kept_same_day_picks(doc, members, picks_date)
            body, shown = render_home(members, picks_date, keep)
            new = replace_between(doc, START, END, body, path.name)
            new = set_home_itemlist(new, shown)
            new = set_picks_marker(new, picks_date)
            picked = re.findall(
                r'<article class="lx-pick"><a href="/stories/([^"]+)">.*?<span class="lx-kicker">([^<]*)</span>',
                body,
            )
            summary = ", ".join(f"{slug} [{label}]" for slug, label in picked) or "(none)"
            if keep is not None:
                summary += " (kept: row already built for this date)"
            print(f"{path.name}: {len(shown)} stories; editor's picks ({picks_date.isoformat()} ET): {summary}")
        else:
            label = SECTIONS[page][0] if page in SECTIONS else "Opinion"
            body, shown = render_block(members, "h3", f"More in {label}", house_ad=(page == "us"), video_lead=(page == "sports"))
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
        if page != "index":
            print(f"{path.name}: {len(shown)} stories")


if __name__ == "__main__":
    main()
