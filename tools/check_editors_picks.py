#!/usr/bin/env python3
"""Check the homepage Editor's Picks against the exclude list, dated pins,
and the once-per-day rule.

Fails (exit 1) when:
  * the picks row in index.html shows a story listed in
    build_layout.PICKS_EXCLUDED;
  * the picks row is missing a story pinned on the Eastern date the row was
    built for (today, or --date / PICKS_DATE), unless that story is no longer
    eligible (shown elsewhere on the homepage, sports, retired or not yet
    published), except that the two stories Bram pinned from Dec 28, 2026
    through Jan 3, 2027 may also appear in a section strip while pinned;
  * the picks row repeats a story already shown elsewhere on the homepage,
    other than those allowed pinned strip duplicates;
  * the homepage JSON-LD story list does not match the rendered story cards;
  * the rotation itself would pick an excluded story, or drop an eligible
    pinned story, on the build date or any of the next CHECK_DAYS_AHEAD days;
  * index.html has no editors-picks-date marker, so a same-day rebuild could
    not tell that the row was already built for that date;
  * a same-day rebuild (tools/build_layout.py --home-only for the marker date,
    run on a temporary copy) changes a picks row that is still valid, which
    would let a late or repeated run overwrite that day's row, including a
    manual swap;
  * a rebuild for the next Eastern date does not record that new date, which
    would mean the daily rotation stopped.

Run from the site root after tools/build_layout.py:

    python3 tools/check_editors_picks.py
    python3 tools/check_editors_picks.py --date 2026-12-18
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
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
    cards = bl.home_order(cards, day)
    lead, sides, strips = bl.assign_front(cards)
    used = bl.picks_blocked_slugs(lead, sides, strips, day)
    return {
        c.slug
        for c in cards
        if c.slug not in used
        and bl.published_on(c) <= day
        and not bl.is_sports_card(c)
        and not bl.is_retired(c)
    }


def pinned_on(day: date) -> list[str]:
    return sorted(
        s for s, (first, last) in bl.PICKS_PINNED.items() if first <= day <= last
    )


CARD_RE = re.compile(r'<article class="(lx-(?:lead|side|pick|card))"><a href="/stories/([^"]+)">')


def duplicate_problems(doc: str, day: date) -> list[str]:
    """Check the actual rendered homepage. Only the two stories Bram selected,
    and only on days they are pinned, may appear in both picks and a strip."""
    start, end = doc.find(bl.START), doc.find(bl.END)
    block = doc[start:end] if start != -1 and end != -1 else doc
    places: dict[str, list[str]] = {}
    for kind, slug in CARD_RE.findall(block):
        places.setdefault(slug, []).append(kind)
    problems: list[str] = []
    for slug, kinds in places.items():
        if len(kinds) < 2:
            continue
        span = bl.PICKS_PINNED.get(slug)
        allowed = (
            slug in bl.PICKS_STRIP_DUPLICATES
            and span is not None
            and span[0] <= day <= span[1]
            and sorted(kinds) == ["lx-card", "lx-pick"]
        )
        if not allowed:
            problems.append(
                f"homepage for {day.isoformat()} repeats {slug} "
                f"({', '.join(kinds)}); only an active pin allowed in a section strip may repeat"
            )
    return problems


def itemlist_problems(doc: str) -> list[str]:
    start, end = doc.find(bl.START), doc.find(bl.END)
    block = doc[start:end] if start != -1 and end != -1 else doc
    cards = [slug for _kind, slug in CARD_RE.findall(block)]
    a, b = doc.find(bl.ILSTART), doc.find(bl.ILEND)
    if a == -1 or b == -1 or b < a:
        return ["index.html has no homepage story-list JSON-LD"]
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', doc[a:b], re.S)
    if not m:
        return ["index.html homepage story-list JSON-LD has no script"]
    try:
        listing = json.loads(m.group(1))["mainEntity"]
        items = listing["itemListElement"]
        urls = [item["url"] for item in items]
        positions = [item["position"] for item in items]
    except (ValueError, KeyError, TypeError) as e:
        return [f"index.html homepage story-list JSON-LD is invalid: {e}"]
    expected = [f"{seo.SITE}/stories/{slug}" for slug in cards]
    if (
        urls != expected
        or listing.get("numberOfItems") != len(cards)
        or positions != list(range(1, len(cards) + 1))
    ):
        return ["index.html homepage story-list JSON-LD does not match the rendered story cards"]
    return []


def same_day_rebuild_problems(cards: list[bl.Card]) -> list[str]:
    """Rebuild a temporary copy for the marker date and confirm a valid row stays."""
    root = Path(bl.ROOT)
    doc = seo.read_text(root / "index.html")
    marker = bl.picks_marker_date(doc)
    if marker is None:
        return [
            "index.html has no editors-picks-date marker, so a rebuild on the "
            "same Eastern date could overwrite the current picks row"
        ]
    # Validity is judged independently of the keep logic, so a broken keep
    # cannot make this check skip itself.
    if bl.picks_row_problem(doc, cards, marker) is not None:
        # The row is no longer valid for its date; a rebuild is allowed to fix it.
        return []
    before = rendered_picks(doc)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "site"
        shutil.copytree(root, copy, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        run = subprocess.run(
            [sys.executable, "tools/build_layout.py", "--home-only", "--date", marker.isoformat()],
            cwd=copy,
            capture_output=True,
            text=True,
        )
        if run.returncode != 0:
            return [f"same-day rebuild for {marker.isoformat()} failed: {run.stderr.strip()}"]
        after_doc = (copy / "index.html").read_text(encoding="utf-8")
    after = rendered_picks(after_doc)
    problems = []
    if after != before:
        problems.append(
            f"same-day rebuild for {marker.isoformat()} changed the picks row "
            f"from {', '.join(before)} to {', '.join(after)}"
        )
    if bl.picks_marker_date(after_doc) != marker:
        problems.append(f"same-day rebuild for {marker.isoformat()} lost the picks date marker")
    problems.extend(duplicate_problems(after_doc, marker))
    problems.extend(itemlist_problems(after_doc))
    # The next Eastern date must rotate: its rebuild records the new date.
    next_day = marker + timedelta(days=1)
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "site"
        shutil.copytree(root, copy, ignore=shutil.ignore_patterns(".git", "__pycache__"))
        run = subprocess.run(
            [sys.executable, "tools/build_layout.py", "--home-only", "--date", next_day.isoformat()],
            cwd=copy,
            capture_output=True,
            text=True,
        )
        if run.returncode != 0:
            problems.append(f"next-day rebuild for {next_day.isoformat()} failed: {run.stderr.strip()}")
        else:
            next_doc = (copy / "index.html").read_text(encoding="utf-8")
            expected = [c.slug for c in bl.select_rendered_picks(cards, next_day)]
            got = rendered_picks(next_doc)
            if bl.picks_marker_date(next_doc) != next_day:
                problems.append(
                    f"rebuild for {next_day.isoformat()} did not record the new date"
                )
            problems.extend(duplicate_problems(next_doc, next_day))
            problems.extend(itemlist_problems(next_doc))
            next_eligible = eligible_slugs(cards, next_day)
            for slug in pinned_on(next_day):
                if slug in next_eligible and slug not in got:
                    problems.append(
                        f"rebuild for {next_day.isoformat()} dropped pinned story {slug}"
                    )
            if got != expected:
                problems.append(
                    f"rebuild for {next_day.isoformat()} did not rotate to that date's "
                    f"picks: got {', '.join(got)}, expected {', '.join(expected)}"
                )
    return problems


def main(argv: list[str] | None = None) -> int:
    picks_date, _home_only = bl.parse_args(argv)
    cards = [bl.Card(s) for s in seo.load_stories() if not s.noindex]
    problems: list[str] = []

    doc = seo.read_text(bl.ROOT / "index.html")
    shown = rendered_picks(doc)
    # Judge the existing page by the date it was built for, so the short gap
    # after midnight before the daily rotation does not fail an otherwise valid page.
    page_day = bl.picks_marker_date(doc) or picks_date
    problems.extend(duplicate_problems(doc, page_day))
    problems.extend(itemlist_problems(doc))
    for slug in shown:
        if slug in bl.PICKS_EXCLUDED:
            problems.append(f"index.html Editor's Picks shows excluded story {slug}")
    eligible_today = eligible_slugs(cards, picks_date)
    for slug in pinned_on(picks_date):
        if slug in eligible_today and slug not in shown:
            problems.append(
                f"index.html Editor's Picks is missing pinned story {slug} "
                f"(pinned {bl.PICKS_PINNED[slug][0].isoformat()} through "
                f"{bl.PICKS_PINNED[slug][1].isoformat()})"
            )

    for i in range(CHECK_DAYS_AHEAD + 1):
        day = picks_date + timedelta(days=i)
        picked_list = [c.slug for c in bl.select_rendered_picks(cards, day)]
        picked = set(picked_list)
        if len(picked) != len(picked_list):
            problems.append(f"rotation for {day.isoformat()} would repeat a story within Editor's Picks")
        lead, sides, strips = bl.assign_front(bl.home_order(cards, day))
        blocked = bl.picks_blocked_slugs(lead, sides, strips, day)
        for slug in sorted(picked & blocked):
            problems.append(
                f"rotation for {day.isoformat()} would repeat {slug}, which is shown elsewhere on the homepage"
            )
        for slug in sorted(picked & bl.PICKS_EXCLUDED):
            problems.append(f"rotation for {day.isoformat()} would pick excluded story {slug}")
        eligible = eligible_slugs(cards, day)
        for slug in pinned_on(day):
            if slug in eligible and slug not in picked:
                problems.append(f"rotation for {day.isoformat()} would drop pinned story {slug}")

    problems.extend(same_day_rebuild_problems(cards))

    if problems:
        for p in problems:
            print(f"FAIL: {p}")
        return 1
    pins = ", ".join(
        f"{s} {first.isoformat()} through {last.isoformat()}"
        for s, (first, last) in sorted(bl.PICKS_PINNED.items())
    ) or "none"
    marker = bl.picks_marker_date(seo.read_text(bl.ROOT / "index.html"))
    print(
        f"Editor's Picks check passed for {picks_date.isoformat()} ET: "
        f"row = {', '.join(shown) or '(none)'}; "
        f"excluded = {', '.join(sorted(bl.PICKS_EXCLUDED)) or 'none'}; pins = {pins}; "
        f"row built for {marker.isoformat() if marker else 'unknown'}, same-day rebuild keeps it"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
