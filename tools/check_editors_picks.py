#!/usr/bin/env python3
"""Check the homepage Editor's Picks against the exclude list and dated pins.

Fails (exit 1) when:
  * the picks row in index.html shows a story listed in
    build_layout.PICKS_EXCLUDED;
  * the picks row is missing a story pinned through a date on or after the
    Eastern date the row was built for (today, or --date / PICKS_DATE), unless
    that story is no longer eligible (shown elsewhere on the homepage, sports,
    retired or not yet published);
  * the rotation itself would pick an excluded story, or drop an eligible
    pinned story, on the build date or any of the next CHECK_DAYS_AHEAD days.

Run from the site root after tools/build_layout.py:

    python3 tools/check_editors_picks.py
    python3 tools/check_editors_picks.py --date 2026-12-18
"""
from __future__ import annotations

import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_layout as bl  # noqa: E402
import update_seo as seo  # noqa: E402

CHECK_DAYS_AHEAD = 14
PICK_RE = re.compile(r'<article class="lx-pick"><a href="/stories/([^"]+)">')


def rendered_picks(doc: str) -> list[str]:
    start = doc.find(bl.START)
    end = doc.find(bl.END)
    block = doc[start:end] if start != -1 and end != -1 else doc
    return PICK_RE.findall(block)


def eligible_slugs(cards: list[bl.Card], day: date) -> set[str]:
    lead, sides, strips = bl.assign_front(cards)
    used = bl.used_slugs(lead, sides, strips)
    return {
        c.slug
        for c in cards
        if c.slug not in used
        and bl.published_on(c) <= day
        and not bl.is_sports_card(c)
        and not bl.is_retired(c)
    }


def pinned_on(day: date) -> list[str]:
    return sorted(s for s, until in bl.PICKS_PINNED_THROUGH.items() if day <= until)


def main(argv: list[str] | None = None) -> int:
    picks_date, _home_only = bl.parse_args(argv)
    cards = [bl.Card(s) for s in seo.load_stories() if not s.noindex]
    problems: list[str] = []

    shown = rendered_picks(seo.read_text(bl.ROOT / "index.html"))
    for slug in shown:
        if slug in bl.PICKS_EXCLUDED:
            problems.append(f"index.html Editor's Picks shows excluded story {slug}")
    eligible_today = eligible_slugs(cards, picks_date)
    for slug in pinned_on(picks_date):
        if slug in eligible_today and slug not in shown:
            problems.append(
                f"index.html Editor's Picks is missing pinned story {slug} "
                f"(pinned through {bl.PICKS_PINNED_THROUGH[slug].isoformat()})"
            )

    for i in range(CHECK_DAYS_AHEAD + 1):
        day = picks_date + timedelta(days=i)
        picked = {c.slug for c in bl.select_rendered_picks(cards, day)}
        for slug in sorted(picked & bl.PICKS_EXCLUDED):
            problems.append(f"rotation for {day.isoformat()} would pick excluded story {slug}")
        eligible = eligible_slugs(cards, day)
        for slug in pinned_on(day):
            if slug in eligible and slug not in picked:
                problems.append(f"rotation for {day.isoformat()} would drop pinned story {slug}")

    if problems:
        for p in problems:
            print(f"FAIL: {p}")
        return 1
    pins = ", ".join(
        f"{s} through {u.isoformat()}" for s, u in sorted(bl.PICKS_PINNED_THROUGH.items())
    ) or "none"
    print(
        f"Editor's Picks check passed for {picks_date.isoformat()} ET: "
        f"row = {', '.join(shown) or '(none)'}; "
        f"excluded = {', '.join(sorted(bl.PICKS_EXCLUDED)) or 'none'}; pins = {pins}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
