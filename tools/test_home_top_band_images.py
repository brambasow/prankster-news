#!/usr/bin/env python3
"""Tests that no two stories in the homepage top band share the same photo.

Added Dec 17, 2026: the Senate override story (3 PM ET) was published as the
homepage lead with the same U.S. Capitol west front photo as the morning veto
story (7 AM ET) sitting beside it, so the same picture appeared twice in the
top band.

Standing rule (Bram, Dec 17, 2026): never reuse the same photo on two Point
North News stories appearing together on the homepage; every new story gets its
own distinct photo. These checks fail if two stories in the committed homepage
top band (the lead plus the side stories) use the same image file, or different
files with identical bytes, and if the layout builder would produce such a top
band from the story pages.

Run: python3 -m unittest discover -s tools -p 'test_*.py'
"""
from __future__ import annotations

import hashlib
import re
import sys
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import build_layout as bl  # noqa: E402
import update_seo as seo  # noqa: E402

CARD_RE = re.compile(
    r'<article class="(lx-lead|lx-side)"><a href="/stories/([^"]+)"><img src="([^"]+)"'
)


def top_band(doc: str) -> list[tuple[str, str]]:
    """(slug, image path) for the lead and side stories of the homepage top band."""
    start = doc.find('<section class="lx-front">')
    if start < 0:
        return []
    end = doc.find("</section>", start)
    band = doc[start:end]
    return [(slug, src.removeprefix("../").lstrip("/")) for _cls, slug, src in CARD_RE.findall(band)]


def image_key(src: str) -> str:
    """Content hash of the image file, so copies under different names still clash."""
    path = ROOT / src
    if not path.exists():
        return "missing:" + src
    return hashlib.sha256(path.read_bytes()).hexdigest()


def duplicates(entries: list[tuple[str, str]]) -> list[str]:
    problems = []
    for i in range(len(entries)):
        for j in range(i + 1, len(entries)):
            (slug_a, src_a), (slug_b, src_b) = entries[i], entries[j]
            if src_a == src_b or image_key(src_a) == image_key(src_b):
                problems.append(f"{slug_a} and {slug_b} both use {src_a}" + ("" if src_a == src_b else f" / {src_b}"))
    return problems


class HomepageTopBandImageTests(unittest.TestCase):
    def test_committed_homepage_top_band_has_distinct_photos(self):
        doc = (ROOT / "index.html").read_text(encoding="utf-8")
        entries = top_band(doc)
        self.assertGreaterEqual(len(entries), 2, "homepage top band not found in index.html")
        for slug, src in entries:
            self.assertTrue((ROOT / src).exists(), f"{slug}: image {src} does not exist")
        self.assertEqual(
            duplicates(entries),
            [],
            "Two stories in the homepage top band share the same photo. Standing rule "
            "(Bram, Dec 17, 2026): every story shown together on the homepage gets its own "
            "distinct photo.",
        )

    def test_layout_builder_top_band_has_distinct_photos(self):
        doc = (ROOT / "index.html").read_text(encoding="utf-8")
        marker = bl.picks_marker_date(doc)
        cards = [bl.Card(s) for s in seo.load_stories() if not s.noindex]
        published = [c for c in cards if bl.published_on(c) <= marker]
        order = bl.home_order(published, marker)
        lead, sides, _strips = bl.assign_front(order)
        entries = [(c.slug, c.src.removeprefix("../").lstrip("/")) for c in [lead, *sides] if c is not None]
        self.assertGreaterEqual(len(entries), 2)
        self.assertEqual(duplicates(entries), [], "the layout builder's homepage top band repeats a photo")

    def test_duplicate_detector_catches_a_repeated_photo(self):
        entries = [("a", "us-capitol-west-front.jpg"), ("b", "russia-ukraine-prisoner-swap.jpg"), ("c", "us-capitol-west-front.jpg")]
        self.assertEqual(len(duplicates(entries)), 1)


if __name__ == "__main__":
    unittest.main()
