#!/usr/bin/env python3
"""Tests that the newest story leads the homepage (tools/build_layout.home_order,
HOME_LEAD_PINNED), and that the committed index.html shows it.

Added Dec 17, 2026: Bram asked to lead the homepage with the Epstein files veto
story (7 AM ET) and keep it there after the prisoner swap story published at
9 AM ET, so a dated lead pin was added. That afternoon the Senate override story
(3 PM ET) published and sat beside the pinned morning story instead of leading.

Standing rule (Bram, Dec 17, 2026): every newly published article must take over
the main lead spot on the homepage; never leave an older story pinned ahead of a
newer one. These checks fail if a pin would put an older story ahead of a newer
published one, or if the committed homepage lead is not the newest story.

Run: python3 -m unittest discover -s tools -p 'test_*.py'
"""
from __future__ import annotations

import re
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import build_layout as bl  # noqa: E402
import update_seo as seo  # noqa: E402

EST = timezone(timedelta(hours=-5))


def card(slug: str, when: datetime, page: str = "us"):
    story = SimpleNamespace(published=when, noindex=False, kicker="", slug=slug)
    return SimpleNamespace(slug=slug, story=story, page=page, opinion=False, label="U.S.")


def real_cards():
    return [bl.Card(s) for s in seo.load_stories() if not s.noindex]  # newest first


def lead_slug(doc: str) -> str | None:
    m = re.search(r'<article class="lx-lead"><a href="/stories/([^"]+)"', doc)
    return m.group(1) if m else None


class HomeLeadPinMechanismTests(unittest.TestCase):
    """The pin mechanism itself, exercised with synthetic pins."""

    def setUp(self):
        self._saved = dict(bl.HOME_LEAD_PINNED)
        bl.HOME_LEAD_PINNED.clear()
        bl.HOME_LEAD_PINNED["us-pinned"] = (date(2026, 12, 17), date(2026, 12, 17))
        self.pinned = card("us-pinned", datetime(2026, 12, 17, 7, 0, tzinfo=EST))
        self.newer = card("world-newer", datetime(2026, 12, 17, 9, 0, tzinfo=EST), page="world")
        self.older = card("politics-older", datetime(2026, 12, 16, 7, 0, tzinfo=EST), page="politics")
        self.cards = [self.newer, self.pinned, self.older]  # newest first

    def tearDown(self):
        bl.HOME_LEAD_PINNED.clear()
        bl.HOME_LEAD_PINNED.update(self._saved)

    def test_pinned_story_leads_on_its_day_even_when_a_newer_story_exists(self):
        order = bl.home_order(self.cards, date(2026, 12, 17))
        self.assertEqual([c.slug for c in order], ["us-pinned", "world-newer", "politics-older"])
        lead, sides, _strips = bl.assign_front(order)
        self.assertEqual(lead.slug, "us-pinned")

    def test_newest_story_leads_after_the_pin_ends(self):
        order = bl.home_order(self.cards, date(2026, 12, 18))
        self.assertEqual([c.slug for c in order], ["world-newer", "us-pinned", "politics-older"])

    def test_pin_ignored_before_the_story_is_published(self):
        bl.HOME_LEAD_PINNED.clear()
        bl.HOME_LEAD_PINNED["us-later"] = (date(2026, 12, 17), date(2026, 12, 18))
        later = card("us-later", datetime(2026, 12, 18, 7, 0, tzinfo=EST))
        newest = card("world-newest", datetime(2026, 12, 18, 9, 0, tzinfo=EST), page="world")
        cards = [newest, later, self.older]
        # Dec 17: the pinned story's byline date is Dec 18, so the pin does not apply yet.
        self.assertEqual([c.slug for c in bl.home_order(cards, date(2026, 12, 17))], ["world-newest", "us-later", "politics-older"])
        # Dec 18: published, so it leads.
        self.assertEqual([c.slug for c in bl.home_order(cards, date(2026, 12, 18))], ["us-later", "world-newest", "politics-older"])

    def test_home_order_is_idempotent_and_keeps_every_card(self):
        day = date(2026, 12, 17)
        once = bl.home_order(self.cards, day)
        twice = bl.home_order(once, day)
        self.assertEqual([c.slug for c in once], [c.slug for c in twice])
        self.assertEqual(sorted(c.slug for c in once), sorted(c.slug for c in self.cards))

    def test_no_pin_keeps_newest_first(self):
        bl.HOME_LEAD_PINNED.clear()
        self.assertEqual(bl.home_order(self.cards, date(2026, 12, 17)), self.cards)

    def test_pins_reference_real_story_pages(self):
        for slug, (first, last) in self._saved.items():
            self.assertLessEqual(first, last, slug)
            self.assertTrue((ROOT / "stories" / f"{slug}.html").exists(), f"pinned lead {slug} has no story page")


class NewestStoryLeadsTests(unittest.TestCase):
    """Standing rule: the newest published story is always the homepage lead."""

    def test_no_configured_pin_puts_an_older_story_ahead_of_a_newer_one(self):
        cards = real_cards()
        for slug, (first, last) in bl.HOME_LEAD_PINNED.items():
            day = first
            while day <= last:
                published = [c for c in cards if bl.published_on(c) <= day]
                order = bl.home_order(published, day)
                if published and order:
                    newest = max(published, key=lambda c: c.story.published)
                    self.assertEqual(
                        order[0].slug,
                        newest.slug,
                        f"HOME_LEAD_PINNED holds {order[0].slug} as lead on {day}, but "
                        f"{newest.slug} is newer. Standing rule (Bram, Dec 17, 2026): every newly "
                        "published article takes the main lead spot.",
                    )
                day += timedelta(days=1)

    def test_committed_homepage_lead_is_the_newest_story(self):
        doc = (ROOT / "index.html").read_text(encoding="utf-8")
        marker = bl.picks_marker_date(doc)
        self.assertIsNotNone(marker, "index.html has no editors-picks-date marker")
        cards = real_cards()
        published = [c for c in cards if bl.published_on(c) <= marker]
        self.assertTrue(published)
        newest = max(published, key=lambda c: c.story.published)
        order = bl.home_order(published, marker)
        expected = order[0].slug
        self.assertEqual(
            lead_slug(doc),
            expected,
            f"index.html lead is {lead_slug(doc)}, expected {expected} "
            f"(newest story as of {marker}: {newest.slug}). Rebuild with tools/build_layout.py.",
        )
        self.assertEqual(expected, newest.slug, "the homepage lead order does not start with the newest story")


if __name__ == "__main__":
    unittest.main()
