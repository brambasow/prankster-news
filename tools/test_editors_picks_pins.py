#!/usr/bin/env python3
# Tests for the Dec 28, 2026 through Jan 3, 2027 Editor's Picks pins.
from __future__ import annotations

import contextlib
import copy
import io
import json
import re
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import build_layout as bl  # noqa: E402
import check_editors_picks as check  # noqa: E402
import update_seo as seo  # noqa: E402

EASTWOOD = "leisure-clint-eastwood-tribute"
UKRAINE = "politics-trump-ukraine-talk-is-cheap"
HEATING = "us-heating-bill"
MILITARY = "politics-officials-military-bases"
PINS = (EASTWOOD, UKRAINE, HEATING)
FIRST = date(2026, 12, 28)
LAST = date(2027, 1, 3)
ACTIVE = [FIRST + timedelta(days=i) for i in range((LAST - FIRST).days + 1)]


def slugs(cards):
    return [c.slug for c in cards]


def strip_html(doc):
    return re.findall(r'<section class="lx-strip">.*?</section>', doc, re.S)


class PinnedEditorsPicksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stories = [s for s in seo.load_stories() if not s.noindex]
        cls.cards = [bl.Card(s) for s in cls.stories]
        cls.by = {c.slug: c for c in cls.cards}
        cls.doc = (ROOT / "index.html").read_text(encoding="utf-8")

    def page(self, picks, day):
        body, shown = bl.render_home(self.cards, day)
        doc = bl.replace_between(self.doc, bl.START, bl.END, body, "index.html")
        doc = bl.set_home_itemlist(doc, shown)
        doc = bl.set_picks_marker(doc, day)
        if picks is not None:
            row = "".join(
                bl.pick_html(self.by[s], byline=True, tag=bl.HOME_CARD_TAG) for s in picks
            )
            doc = re.sub(
                r'(<section class="lx-picks">.*?<div class="lx-picks-row[^"]*">).*?(</div></section>)',
                lambda m: m.group(1) + row + m.group(2),
                doc,
                count=1,
                flags=re.S,
            )
            cards = [self.by[s] for _k, s in check.CARD_RE.findall(
                doc[doc.find(bl.START):doc.find(bl.END)]
            )]
            doc = bl.set_home_itemlist(doc, cards)
        return doc

    def rebuild(self, doc, day):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text(doc, encoding="utf-8")
            with mock.patch.object(bl, "ROOT", root), mock.patch.object(
                seo, "load_stories", return_value=self.stories
            ), contextlib.redirect_stdout(io.StringIO()):
                bl.main(["--home-only", "--date", day.isoformat()])
            return (root / "index.html").read_text(encoding="utf-8")

    def test_configured_dates_are_inclusive(self):
        for slug in PINS:
            self.assertEqual(bl.PICKS_PINNED[slug], (FIRST, LAST))
            self.assertFalse(bl.is_pinned(slug, FIRST - timedelta(days=1)))
            for day in ACTIVE:
                self.assertTrue(bl.is_pinned(slug, day))
            self.assertFalse(bl.is_pinned(slug, LAST + timedelta(days=1)))
        self.assertEqual(bl.PICKS_STRIP_DUPLICATES, frozenset({EASTWOOD, UKRAINE}))

    def test_first_day_row(self):
        marker = bl.picks_marker_date(self.doc)
        if marker != FIRST:
            self.skipTest("committed homepage has moved past Dec 28, 2026")
        self.assertEqual(
            bl.current_pick_slugs(self.doc),
            [EASTWOOD, UKRAINE, MILITARY, HEATING],
        )
        self.assertEqual(self.rebuild(self.doc, FIRST), self.doc)

    def test_pins_hold_every_day_and_last_slot_rotates(self):
        previous = None
        for day in ACTIVE:
            with self.subTest(day=day):
                picks = bl.select_rendered_picks(self.cards, day)
                got = slugs(picks)
                self.assertEqual(len(got), 4)
                self.assertEqual(len(set(got)), 4)
                for slug in PINS:
                    self.assertIn(slug, got)
                    self.assertIn(slug, check.eligible_slugs(self.cards, day))
                self.assertEqual(
                    got,
                    slugs(sorted(picks, key=lambda c: (c.story.published, c.slug), reverse=True)),
                )
                rotating = set(got) - set(PINS)
                self.assertEqual(len(rotating), 1)
                if previous is not None:
                    self.assertFalse(rotating & previous)
                previous = rotating
                body, _shown = bl.render_home(self.cards, day)
                doc = bl.replace_between(self.doc, bl.START, bl.END, body, "index.html")
                self.assertEqual(check.duplicate_problems(doc, day), [])

    def test_only_allowed_active_pins_repeat_in_strips(self):
        for day in ACTIVE:
            with self.subTest(day=day):
                ordered = bl.home_order(self.cards, day)
                lead, sides, strips = bl.assign_front(ordered)
                body, shown = bl.render_home(self.cards, day)
                doc = bl.replace_between(self.doc, bl.START, bl.END, body, "index.html")
                expected_strips = []
                for name, href, row in strips:
                    expected_strips.append(
                        '<section class="lx-strip">'
                        + bl.sec_head(name, href, f"More {name} →", tag=bl.HOME_SECTION_TAG)
                        + '<div class="lx-strip-row">'
                        + "".join(bl.card_html(c, byline=True, tag=bl.HOME_CARD_TAG) for c in row)
                        + "</div></section>"
                    )
                self.assertEqual(strip_html(doc), expected_strips)
                for strip in strips:
                    for c in strip[2]:
                        blocked = bl.picks_blocked_slugs(lead, sides, strips, day)
                        self.assertEqual(c.slug not in blocked, c.slug in (EASTWOOD, UKRAINE))

    def test_exception_ends_before_and_after_pin_window(self):
        for day in (FIRST - timedelta(days=1), LAST + timedelta(days=1), LAST + timedelta(days=2)):
            with self.subTest(day=day):
                ordered = bl.home_order(self.cards, day)
                lead, sides, strips = bl.assign_front(ordered)
                used = bl.used_slugs(lead, sides, strips)
                self.assertEqual(bl.picks_blocked_slugs(lead, sides, strips, day), used)
                picks = bl.select_rendered_picks(self.cards, day)
                self.assertFalse(set(slugs(picks)) & used)
                with mock.patch.dict(bl.PICKS_PINNED, {}, clear=True):
                    normal = bl.select_rendered_picks(self.cards, day)
                if day < FIRST:
                    self.assertEqual(slugs(picks), slugs(normal))
                else:
                    history = bl.historical_picks(ordered, day - timedelta(days=1))
                    avoid = set(slugs(history.get(day - timedelta(days=1), [])))
                    expected = bl.choose_picks(
                        bl.picks_pool(bl.front_leftover(ordered), day, avoid), day, avoid
                    )
                    self.assertEqual(slugs(picks), slugs(expected))

    def test_after_expiry_expired_pins_rotate_like_other_stories(self):
        day = LAST + timedelta(days=1)
        leftover = bl.front_leftover(bl.home_order(self.cards, day), day)
        pool = [self.by[s] for s in PINS] + [c for c in leftover if c.slug not in PINS]
        chosen = slugs(bl.choose_picks(pool, day, set(PINS)))
        self.assertEqual(len(chosen), 4)
        self.assertFalse(set(chosen) & set(PINS))
        # With no other candidates they can still be chosen normally.
        small = [self.by[s] for s in PINS]
        self.assertEqual(set(slugs(bl.choose_picks(small, day, set()))), set(PINS))

    def test_expired_duplicate_row_is_not_kept(self):
        row = [EASTWOOD, UKRAINE, MILITARY, HEATING]
        for day in (FIRST - timedelta(days=1), LAST + timedelta(days=1)):
            with self.subTest(day=day):
                doc = self.page(row, day)
                problem = bl.picks_row_problem(doc, self.cards, day)
                self.assertIsNotNone(problem)
                self.assertIn("shown elsewhere", problem)
                self.assertIsNone(bl.kept_same_day_picks(doc, self.cards, day))
                self.assertTrue(check.duplicate_problems(doc, day))
                rebuilt = self.rebuild(doc, day)
                self.assertEqual(check.duplicate_problems(rebuilt, day), [])
                self.assertEqual(check.itemlist_problems(rebuilt), [])

    def test_other_pinned_strip_story_gets_no_exception(self):
        day = FIRST
        ordered = bl.home_order(self.cards, day)
        lead, sides, strips = bl.assign_front(ordered)
        other = next(
            c.slug for _n, _h, row in strips for c in row
            if c.slug not in PINS and not bl.is_sports_card(c) and c.slug not in bl.PICKS_EXCLUDED
        )
        with mock.patch.dict(bl.PICKS_PINNED, {other: (FIRST, LAST)}):
            self.assertIn(other, bl.picks_blocked_slugs(lead, sides, strips, day))
            self.assertNotIn(other, slugs(bl.select_rendered_picks(self.cards, day)))
            doc = self.page([EASTWOOD, UKRAINE, other, HEATING], day)
            self.assertIn(other, bl.picks_row_problem(doc, self.cards, day) or "")
            self.assertTrue(any(other in p for p in check.duplicate_problems(doc, day)))

    def test_heating_pin_gets_no_strip_exception(self):
        day = FIRST
        # Put the heating story into a strip to confirm its pin alone does not
        # grant the duplicate exception.
        lead, sides, strips = bl.assign_front(bl.home_order(self.cards, day))
        changed = [(n, h, list(r)) for n, h, r in strips]
        changed[-1][2][0] = self.by[HEATING]
        blocked = bl.picks_blocked_slugs(lead, sides, changed, day)
        self.assertIn(HEATING, blocked)

    def test_lead_and_side_stories_are_never_duplicated(self):
        day = FIRST
        lead, sides, strips = bl.assign_front(bl.home_order(self.cards, day))
        for top_lead, top_sides in (
            (self.by[EASTWOOD], sides),
            (lead, [self.by[EASTWOOD], *sides[1:]]),
        ):
            blocked = bl.picks_blocked_slugs(top_lead, top_sides, strips, day)
            self.assertIn(EASTWOOD, blocked)
        for kind in ("lx-lead", "lx-side"):
            doc = (
                bl.START
                + f'<article class="{kind}"><a href="/stories/{EASTWOOD}"></article>'
                + bl.pick_html(self.by[EASTWOOD])
                + bl.END
            )
            self.assertTrue(check.duplicate_problems(doc, day))

    def test_same_day_rebuild_keeps_valid_pinned_row(self):
        for day in ACTIVE:
            with self.subTest(day=day):
                doc = self.page([EASTWOOD, UKRAINE, MILITARY, HEATING], day)
                self.assertIsNone(bl.picks_row_problem(doc, self.cards, day))
                rebuilt = self.rebuild(doc, day)
                self.assertEqual(
                    bl.current_pick_slugs(rebuilt),
                    [EASTWOOD, UKRAINE, MILITARY, HEATING],
                )
                self.assertEqual(bl.picks_marker_date(rebuilt), day)

    def test_same_day_rebuild_replaces_row_missing_any_active_pin(self):
        for day in (FIRST, LAST):
            replacement = next(
                c.slug for c in bl.front_leftover(bl.home_order(self.cards, day), day)
                if c.slug not in PINS and c.slug != MILITARY and c.slug not in bl.PICKS_EXCLUDED
            )
            for missing in PINS:
                with self.subTest(day=day, missing=missing):
                    row = [replacement if s == missing else s for s in
                           [EASTWOOD, UKRAINE, MILITARY, HEATING]]
                    doc = self.page(row, day)
                    self.assertEqual(bl.current_pick_slugs(doc), row)
                    self.assertIn(missing, bl.picks_row_problem(doc, self.cards, day) or "")
                    self.assertIsNone(bl.kept_same_day_picks(doc, self.cards, day))
                    rebuilt = self.rebuild(doc, day)
                    got = bl.current_pick_slugs(rebuilt)
                    for slug in PINS:
                        self.assertIn(slug, got)
                    self.assertEqual(bl.picks_marker_date(rebuilt), day)
                    self.assertEqual(check.itemlist_problems(rebuilt), [])
                    body, _ = bl.render_home(self.cards, day, [self.by[s] for s in row])
                    self.assertEqual(
                        bl.current_pick_slugs(bl.START + body + bl.END),
                        got,
                    )

    def test_next_day_rotates_and_expiry_rebuilds(self):
        doc = self.page([EASTWOOD, UKRAINE, MILITARY, HEATING], FIRST)
        next_doc = self.rebuild(doc, FIRST + timedelta(days=1))
        got = bl.current_pick_slugs(next_doc)
        self.assertTrue(set(PINS) <= set(got))
        self.assertEqual(got, slugs(bl.select_rendered_picks(self.cards, FIRST + timedelta(days=1))))
        last_doc = self.page([EASTWOOD, UKRAINE, MILITARY, HEATING], LAST)
        expired = self.rebuild(last_doc, LAST + timedelta(days=1))
        self.assertEqual(bl.picks_marker_date(expired), LAST + timedelta(days=1))
        self.assertEqual(check.duplicate_problems(expired, LAST + timedelta(days=1)), [])
        self.assertEqual(
            bl.current_pick_slugs(expired),
            slugs(bl.select_rendered_picks(self.cards, LAST + timedelta(days=1))),
        )

    def test_older_heating_pin_is_kept_despite_rotation_window(self):
        day = FIRST
        self.assertLess(bl.published_on(self.by[HEATING]), day - timedelta(days=45))
        pool = bl.picks_pool(bl.front_leftover(self.cards, day), day, set())
        self.assertIn(HEATING, slugs(pool))

    def test_ineligible_pins_remain_excluded(self):
        day = FIRST
        with mock.patch.object(bl, "PICKS_EXCLUDED", bl.PICKS_EXCLUDED | {EASTWOOD}):
            self.assertNotIn(EASTWOOD, slugs(bl.select_rendered_picks(self.cards, day)))
        cards = [copy.copy(c) for c in self.cards]
        for c in cards:
            if c.slug == UKRAINE:
                c.story = copy.copy(c.story)
                c.story.noindex = True
        self.assertNotIn(UKRAINE, slugs(bl.select_rendered_picks(cards, day)))

    def test_checker_reports_missing_pins(self):
        day = FIRST
        replacement = next(
            c.slug for c in bl.front_leftover(bl.home_order(self.cards, day), day)
            if c.slug not in PINS and c.slug != MILITARY and c.slug not in bl.PICKS_EXCLUDED
        )
        doc = self.page([replacement, UKRAINE, MILITARY, HEATING], day)
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "index.html").write_text(doc, encoding="utf-8")
            with mock.patch.object(bl, "ROOT", root), mock.patch.object(
                seo, "load_stories", return_value=self.stories
            ), mock.patch.object(check, "same_day_rebuild_problems", return_value=[]), \
                    mock.patch.object(check, "CHECK_DAYS_AHEAD", 0), \
                    contextlib.redirect_stdout(out):
                rc = check.main(["--date", day.isoformat()])
        self.assertEqual(rc, 1)
        self.assertIn(f"missing pinned story {EASTWOOD}", out.getvalue())

    def test_json_ld_matches_every_rendered_card(self):
        doc = self.page([EASTWOOD, UKRAINE, MILITARY, HEATING], FIRST)
        self.assertEqual(check.itemlist_problems(doc), [])
        a, b = doc.find(bl.ILSTART), doc.find(bl.ILEND)
        data = json.loads(re.search(r'<script type="application/ld\+json">(.*?)<\/script>', doc[a:b], re.S).group(1))
        urls = [i["url"] for i in data["mainEntity"]["itemListElement"]]
        block = doc[doc.find(bl.START):doc.find(bl.END)]
        cards = check.CARD_RE.findall(block)
        self.assertEqual(urls, [f"{seo.SITE}/stories/{s}" for _k, s in cards])
        for slug in (EASTWOOD, UKRAINE):
            count = sum(1 for _k, s in cards if s == slug)
            self.assertEqual(urls.count(f"{seo.SITE}/stories/{slug}"), count)
        bad = bl.set_home_itemlist(doc, [self.by[s] for _k, s in cards[:-1]])
        self.assertTrue(check.itemlist_problems(bad))


if __name__ == "__main__":
    unittest.main()
