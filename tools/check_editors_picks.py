#!/usr/bin/env python3
"""Check the homepage Editor's Picks against the exclude list, dated pins,
and the once-per-day rule.

Fails (exit 1) when:
  * the picks row in index.html shows a story listed in
    build_layout.PICKS_EXCLUDED;
  * the picks row is missing a story pinned on the Eastern date the row was
    built for (today, or --date / PICKS_DATE), unless that story is no longer
    eligible (shown elsewhere on the homepage, sports, retired or not yet
    published);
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
    return sorted(
        s for s, (first, last) in bl.PICKS_PINNED.items() if first <= day <= last
    )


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

    shown = rendered_picks(seo.read_text(bl.ROOT / "index.html"))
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
        picked = {c.slug for c in bl.select_rendered_picks(cards, day)}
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
