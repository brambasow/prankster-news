#!/usr/bin/env python3
"""Tests for Sports section lead YouTube embed rendering in tools/build_layout.py.

For the stories whose YouTube video is configured in SPORTS_VIDEO_LEAD_STORIES,
sports.html shows that video centered above the headline while the story leads
the Sports page. The Broncos article itself contains no video. The iframe must not be nested inside an <a> tag, the headline
must still link to the story, the homepage and all other section pages must keep
using the lead image, and once a newer Sports story takes the lead, the older
story's smaller card uses its image (never an iframe).

Run: python3 -m unittest discover -s tools -p 'test_*.py'
"""
from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from bs4 import BeautifulSoup

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))
import build_layout as bl  # noqa: E402
import update_seo as seo  # noqa: E402

EST = timezone(timedelta(hours=-5))

BRONCOS = "sports-broncos-disputed-fumble-afc-top-seed"

SAMPLE_IFRAME = "<iframe width=\"550\" height=\"309\" src=\"https://www.youtube.com/embed/dmfTnfHs5A4?feature=oembed\" frameborder=\"0\" allow=\"accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share\" referrerpolicy=\"strict-origin-when-cross-origin\" allowfullscreen title=\"TD, PB13 🧊 #broncos #nfl #touchdown #highlight #christmas\"></iframe>"
SAMPLE_CAPTION = "Video: <a href=\"https://www.youtube.com/watch?v=dmfTnfHs5A4\" target=\"_blank\" rel=\"noopener\">Denver Broncos on YouTube</a>"


def make_card(
    slug: str,
    when: datetime,
    *,
    page: str = "sports",
    src: str = "denver-broncos-logo.jpg",
    alt: str = "Denver Broncos logo centered on a white background",
):
    story = SimpleNamespace(
        published=when,
        noindex=False,
        kicker="",
        slug=slug,
        headline=f"Headline for {slug}",
        description=f"Deck for {slug}.",
    )
    c = SimpleNamespace(
        story=story,
        slug=slug,
        title=story.headline,
        deck=story.description,
        src=src,
        alt=alt,
        label="Sports" if page == "sports" else "U.S.",
        when="9:00 AM EST December 28, 2026",
        page=page,
        opinion=False,
        author="Bram B.",
        author_href="/author/bram-basow",
        href=f"/stories/{slug}",
    )
    c.img = lambda eager: (
        f'<img src="{c.src}" alt="{c.alt}" width="1280" height="720" '
        f'decoding="async" {"fetchpriority=\"high\"" if eager else "loading=\"lazy\""}>'
    )
    c.meta = lambda: f'<span class="lx-when">{c.when}</span>'
    c.kicker = lambda: f'<span class="lx-kicker">{c.label}</span>'
    return c


class SportsLeadEmbedTests(unittest.TestCase):
    def test_video_configuration_is_limited_to_broncos(self):
        self.assertEqual(bl.SPORTS_VIDEO_LEAD_STORIES, {BRONCOS: (SAMPLE_IFRAME, SAMPLE_CAPTION)})
        self.assertFalse(hasattr(bl, "extract_youtube_embed"))

    def test_sports_lead_renders_playable_video_outside_link(self):
        broncos = make_card(
            "sports-broncos-disputed-fumble-afc-top-seed",
            datetime(2026, 12, 28, 9, 0, tzinfo=EST),
        )
        older = [
            make_card(f"sports-older-{i}", datetime(2026, 12, 27 - i, 9, 0, tzinfo=EST), src=f"img-{i}.jpg")
            for i in range(6)
        ]
        html_out, shown = bl.render_block([broncos] + older, "h3", "More in Sports", video_lead=True)
        self.assertEqual(shown[0].slug, broncos.slug)

        soup = BeautifulSoup(html_out, "html.parser")
        lead = soup.select_one("article.lx-lead")
        self.assertIsNotNone(lead)
        self.assertIn("lx-video-lead", lead.get("class", []))

        iframe = lead.find("iframe")
        self.assertIsNotNone(iframe)
        self.assertEqual(iframe["src"], "https://www.youtube.com/embed/dmfTnfHs5A4?feature=oembed")
        self.assertIsNone(iframe.find_parent("a"), "YouTube iframe must not be nested inside a link")

        self.assertIsNone(lead.find("img"), "Sports video lead should replace the lead image")

        cap = lead.select_one("figcaption.lx-lead-video-caption")
        self.assertIsNotNone(cap)
        self.assertIn("Video: Denver Broncos on YouTube", cap.get_text(" ", strip=True))
        self.assertIsNone(cap.find_parent("a", href=broncos.href))

        story_link = lead.find("a", href=broncos.href)
        self.assertIsNotNone(story_link)
        self.assertIsNotNone(story_link.select_one("h3.lx-lead-title"))
        self.assertEqual(story_link.select_one("h3.lx-lead-title").get_text(), broncos.title)

    def test_other_section_pages_and_homepage_keep_logo_image(self):
        broncos = make_card(
            "sports-broncos-disputed-fumble-afc-top-seed",
            datetime(2026, 12, 28, 9, 0, tzinfo=EST),
        )
        other = make_card("us-other", datetime(2026, 12, 28, 7, 0, tzinfo=EST), page="us", src="other.jpg")

        # Non-sports render_block (video_lead=False default)
        sec_html, _ = bl.render_block([broncos, other], "h3", "More in U.S.")
        sec_soup = BeautifulSoup(sec_html, "html.parser")
        self.assertIsNone(sec_soup.find("iframe"))
        self.assertEqual(sec_soup.select_one("article.lx-lead img")["src"], "denver-broncos-logo.jpg")

        # Homepage render_home
        home_html, _ = bl.render_home([broncos, other], date(2026, 12, 28))
        home_soup = BeautifulSoup(home_html, "html.parser")
        self.assertIsNone(home_soup.find("iframe"))
        self.assertEqual(home_soup.select_one("article.lx-lead img")["src"], "denver-broncos-logo.jpg")

    def test_non_lead_sports_card_uses_logo_not_video(self):
        newer = [
            make_card(f"sports-newer-{i}", datetime(2026, 12, 31 - i, 9, 0, tzinfo=EST), src=f"new-{i}.jpg")
            for i in range(6)
        ]
        broncos = make_card(
            "sports-broncos-disputed-fumble-afc-top-seed",
            datetime(2026, 12, 28, 9, 0, tzinfo=EST),
        )
        older = [
            make_card(f"sports-older-{i}", datetime(2026, 12, 20 - i, 9, 0, tzinfo=EST), src=f"old-{i}.jpg")
            for i in range(3)
        ]
        # 6 newer stories -> 1 lead + 5 rail -> broncos lands in the row of three as an .lx-card
        html_out, _ = bl.render_block(newer + [broncos] + older, "h3", "More in Sports", video_lead=True)
        soup = BeautifulSoup(html_out, "html.parser")
        self.assertIsNone(soup.find("iframe"), "Non-lead story must not render an iframe")
        row_imgs = [im["src"] for im in soup.select(".lx-row img")]
        self.assertIn("denver-broncos-logo.jpg", row_imgs)

    def test_unlisted_story_with_embed_keeps_image(self):
        other = make_card(
            "sports-other-team-story",
            datetime(2026, 12, 29, 9, 0, tzinfo=EST),
            src="other-team.jpg",
        )
        other.youtube_embed = (SAMPLE_IFRAME, SAMPLE_CAPTION)
        html_out, _ = bl.render_block([other], "h3", "More in Sports", video_lead=True)
        soup = BeautifulSoup(html_out, "html.parser")
        self.assertIsNone(soup.find("iframe"))
        self.assertEqual(soup.select_one("article.lx-lead img")["src"], "other-team.jpg")

    def test_real_broncos_story_when_present(self):
        story_path = ROOT / "stories" / f"{BRONCOS}.html"
        if not story_path.exists():
            self.skipTest("Broncos story not in this checkout")
        doc = story_path.read_text(encoding="utf-8")
        article = BeautifulSoup(doc, "html.parser")
        self.assertEqual(article.find_all("iframe"), [], "Broncos article must not contain an iframe")
        self.assertEqual(article.select(".team-embed, .team-embed-caption"), [])
        self.assertNotIn("team-embed", doc)
        self.assertNotIn("dmfTnfHs5A4", doc)

        cards = [bl.Card(s) for s in seo.load_stories() if not s.noindex]
        broncos = next((c for c in cards if c.slug == BRONCOS), None)
        self.assertIsNotNone(broncos)
        self.assertEqual(broncos.src, "denver-broncos-logo.jpg")
        self.assertEqual(broncos.alt, "Denver Broncos logo centered on a white background")
        html_out, _ = bl.render_block([broncos], "h3", "More in Sports", video_lead=True)
        soup = BeautifulSoup(html_out, "html.parser")
        frames = soup.select("article.lx-video-lead iframe")
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["src"], "https://www.youtube.com/embed/dmfTnfHs5A4?feature=oembed")
        self.assertIsNone(frames[0].find_parent("a"))
        caption = soup.select_one("figcaption.lx-lead-video-caption")
        self.assertEqual(caption.get_text(" ", strip=True), "Video: Denver Broncos on YouTube")
        self.assertEqual(caption.find("a")["href"], "https://www.youtube.com/watch?v=dmfTnfHs5A4")

        for c in cards:
            if c.slug != BRONCOS:
                other_html, _ = bl.render_block([c], "h3", "More in Sports", video_lead=True)
                self.assertNotIn("lx-video-lead", other_html, c.slug)


if __name__ == "__main__":
    unittest.main()
