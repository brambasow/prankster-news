#!/usr/bin/env python3
"""Tests for the story nav-highlight / kicker rules (tools/story_sections.py,
tools/check_story_sections.py). Run: python3 -m unittest discover -s tools -p 'test_*.py'
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import story_sections as ss  # noqa: E402

TEMPLATE = ROOT / "stories" / "politics-trump-ukraine-talk-is-cheap.html"


class StorySectionTests(unittest.TestCase):
    def test_opinion_template_copied_for_politics_news_story(self):
        page = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(ss.highlighted_nav(page), [("/opinion", "Opinion")])
        # Simulate a builder that copies the opinion template and swaps the
        # JSON-LD section but leaves the nav and writes a "News" kicker.
        page = page.replace('"articleSection": "Opinion"', '"articleSection": "Politics"')
        page = ss.KICKER_RE.sub(lambda m: m.group(1) + "News" + m.group(3), page, count=1)
        fixed = ss.apply_story_section(page, "politics-example-news")
        self.assertEqual(ss.highlighted_nav(fixed), [("/politics", "Politics")])
        self.assertEqual(ss.story_kicker(fixed), "Politics")

    def test_sports_story_copied_from_politics_news_story(self):
        page = (ROOT / "stories" / "politics-pretti-ochoa-charges.html").read_text(encoding="utf-8")
        fixed = ss.apply_story_section(page, "sports-example")
        self.assertEqual(ss.highlighted_nav(fixed), [("/sports", "Sports")])
        self.assertEqual(ss.story_kicker(fixed), "Sports")

    def test_opinion_story_keeps_opinion(self):
        page = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(ss.apply_story_section(page, TEMPLATE.stem), page)

    def test_only_nav_and_kicker_change(self):
        page = (ROOT / "stories" / "politics-pretti-ochoa-charges.html").read_text(encoding="utf-8")
        fixed = ss.apply_story_section(page, "politics-pretti-ochoa-charges")
        a, b = page.splitlines(), fixed.splitlines()
        self.assertEqual(len(a), len(b))
        for x, y in zip(a, b):
            if x != y:
                self.assertTrue("<nav" in x or 'href="/' in x or 'class="category"' in x, x)

    def test_life_and_leisure_entity(self):
        page = (ROOT / "stories" / "leisure-glucosamine-dementia.html").read_text(encoding="utf-8")
        self.assertEqual(ss.story_kicker(page), "Life & Leisure")
        self.assertEqual(ss.apply_story_section(page, "leisure-glucosamine-dementia"), page)

    def test_business_and_technology_highlight_dropdown_label(self):
        page = TEMPLATE.read_text(encoding="utf-8")
        for slug, section, href in [("business-example", "Business", "/business"), ("tech-example", "Technology", "/tech")]:
            fixed = ss.apply_story_section(page, slug, section)
            self.assertEqual([h for h, _ in ss.highlighted_nav(fixed)], [href])

    def _run_check(self, root: Path) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(root / "tools" / "check_story_sections.py")],
                              capture_output=True, text=True)

    def test_check_passes_on_site_and_fails_on_wrong_nav_or_kicker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "site"
            shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns(".git", "shots", "__pycache__"))
            ok = self._run_check(root)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
            target = root / "stories" / "politics-pretti-ochoa-charges.html"
            good = target.read_text(encoding="utf-8")

            wrong_nav = good.replace('<a href="/politics" class="active">Politics</a>', '<a href="/politics">Politics</a>')
            wrong_nav = wrong_nav.replace('<a href="/opinion">Opinion</a>', '<a href="/opinion" class="active">Opinion</a>', 1)
            self.assertNotEqual(wrong_nav, good)
            target.write_text(wrong_nav, encoding="utf-8")
            bad = self._run_check(root)
            self.assertEqual(bad.returncode, 1, bad.stdout)
            self.assertIn("top nav highlights 'Opinion'", bad.stdout)

            wrong_kicker = good.replace('<span class="category">Politics</span>', '<span class="category">News</span>', 1)
            self.assertNotEqual(wrong_kicker, good)
            target.write_text(wrong_kicker, encoding="utf-8")
            bad = self._run_check(root)
            self.assertEqual(bad.returncode, 1, bad.stdout)
            self.assertIn("kicker says 'News'", bad.stdout)


class StorySubheadingTests(unittest.TestCase):
    """Body subheading rule (added Dec. 16, 2026 after the Pretti story went live without any)."""

    PRETTI = ROOT / "stories" / "politics-pretti-ochoa-charges.html"

    def _run_check(self, root: Path) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(root / "tools" / "check_story_sections.py")],
                              capture_output=True, text=True)

    def test_pretti_story_has_body_subheadings(self):
        import check_story_sections as css
        heads = css.body_subheadings(self.PRETTI.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(heads), 1, heads)

    def test_bold_subhead_lines_count_and_key_facts_does_not(self):
        import check_story_sections as css
        bold = (ROOT / "stories" / "politics-scotus-term-limits.html").read_text(encoding="utf-8")
        self.assertGreaterEqual(len(css.body_subheadings(bold)), 1)
        none = (ROOT / "stories" / "us-midterms.html").read_text(encoding="utf-8")
        self.assertEqual(css.body_subheadings(none), [])

    def test_check_fails_when_a_story_loses_its_subheadings_or_a_new_one_has_none(self):
        import re
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "site"
            shutil.copytree(ROOT, root, ignore=shutil.ignore_patterns(".git", "shots", "__pycache__"))
            ok = self._run_check(root)
            self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)

            target = root / "stories" / "politics-pretti-ochoa-charges.html"
            good = target.read_text(encoding="utf-8")
            stripped = re.sub(r"\n\s*<h2>[^<]*</h2>", "", good)
            self.assertNotEqual(stripped, good)
            target.write_text(stripped, encoding="utf-8")
            bad = self._run_check(root)
            self.assertEqual(bad.returncode, 1, bad.stdout)
            self.assertIn("politics-pretti-ochoa-charges.html: the story body has no subheadings", bad.stdout)
            target.write_text(good, encoding="utf-8")

            new = root / "stories" / "politics-new-story-example.html"
            new.write_text(stripped.replace("politics-pretti-ochoa-charges", "politics-new-story-example"),
                           encoding="utf-8")
            bad = self._run_check(root)
            self.assertEqual(bad.returncode, 1, bad.stdout)
            self.assertIn("politics-new-story-example.html: the story body has no subheadings", bad.stdout)


if __name__ == "__main__":
    unittest.main()
