#!/usr/bin/env python3
"""Check that every story page's top-nav highlight and kicker match its section.

Fails (exit 1) when a page in stories/ has:
  * a highlighted top-nav item (class="active" or aria-current on a <nav> link)
    that is not the story's own section, e.g. a Politics news story that
    highlights "Opinion" because it was copied from an opinion template;
  * more than one highlighted top-nav item;
  * a kicker (<span class="category"> above the headline) that is not the
    story's own section, e.g. "News" on a site that has no News section.

The story's section is tools/story_sections.expected_section, the same label
the homepage and section pages use. Older stories with no nav highlight or no
kicker are left alone; only a highlight or kicker that is present and wrong
fails. tools/story_sections.apply_story_section fixes a page.

Run from the site root:

    python3 tools/check_story_sections.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import story_sections as ss  # noqa: E402


def main() -> int:
    fails: list[str] = []
    pages = sorted((ROOT / "stories").glob("*.html"))
    for path in pages:
        slug = path.stem
        doc = path.read_text(encoding="utf-8")
        try:
            section = ss.expected_section(slug, doc)
        except ValueError as e:
            fails.append(str(e))
            continue
        want = ss.NAV_HREF[section]
        nav = ss.highlighted_nav(doc)
        if len(nav) > 1:
            fails.append(f"{path.relative_to(ROOT)}: {len(nav)} top-nav items highlighted {nav}")
        for href, text in nav:
            if href != want:
                fails.append(
                    f"{path.relative_to(ROOT)}: top nav highlights {text!r} ({href}) "
                    f"but the story's section is {section} ({want})"
                )
        kicker = ss.story_kicker(doc)
        if kicker is not None and kicker != section:
            fails.append(
                f"{path.relative_to(ROOT)}: kicker says {kicker!r} but the story's section is {section!r}"
            )
    for f in fails:
        print("FAIL " + f)
    if fails:
        print(f"\nRESULT: {len(fails)} FAILED across {len(pages)} story pages")
        return 1
    print(f"RESULT: ALL PASS ({len(pages)} story pages: nav highlight and kicker match the section)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
