#!/usr/bin/env python3
"""Tests for the dated homepage lead pin (tools/build_layout.HOME_LEAD_PINNED,
build_layout.home_order).

Added Dec 17, 2026: Bram asked to lead the homepage with the Epstein files veto
story (7 AM ET) and keep it there after the prisoner swap story publishes at
9 AM ET. Normally the newest story leads, so without the pin the 9 AM rebuild
would move the veto story out of the lead.

Run: python3 -m unittest discover -s tools -p 'test_*.py'
"""
from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import build_layout as bl  # noqa: E402

EST = timezone(timedelta(hours=-5))


def card(slug: str, when: datetime, page: str = "us"):
    story = SimpleNamespace(published=when, noindex=False, kicker="", slug=slug)
    return SimpleNamespace(slug=slug, story=story, page=page, opinion=False, label="U.S.")


class HomeLeadPinTests(unittest.TestCase):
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
            self.assertTrue((TOOLS.parent / "stories" / f"{slug}.html").exists(), f"pinned lead {slug} has no story page")


if __name__ == "__main__":
    unittest.main()
