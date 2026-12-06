#!/usr/bin/env python3
"""Tell IndexNow search engines (Bing, Yandex, and others) about new or changed URLs.

Run this AFTER the site has deployed, because engines fetch the URLs right away:

    python3 tools/indexnow.py              # home + every story in sitemap-news.xml (last 48 hours)
    python3 tools/indexnow.py URL [URL..]  # specific URLs (absolute, on this site)
    python3 tools/indexnow.py --all        # every URL in sitemap.xml
    python3 tools/indexnow.py --dry-run    # print what would be sent

The ownership key lives in site_config.INDEXNOW_KEY and is served at /<key>.txt
(written by update_seo.py). The script checks that file is live before it pings.
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_config import INDEXNOW_KEY, SITE, SITE_DOMAIN  # noqa: E402

ENDPOINT = "https://api.indexnow.org/indexnow"
KEY_URL = f"{SITE}/{INDEXNOW_KEY}.txt"


def sitemap_urls(name: str) -> list[str]:
    text = (ROOT / name).read_text(encoding="utf-8")
    return re.findall(r"<loc>([^<]+)</loc>", text)


def check_key_live() -> None:
    req = urllib.request.Request(KEY_URL, headers={"User-Agent": "pnn-indexnow"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = resp.read().decode("utf-8").strip()
    if body != INDEXNOW_KEY:
        raise SystemExit(f"{KEY_URL} does not serve the IndexNow key; deploy first")


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    if args:
        urls = args
    elif "--all" in flags:
        urls = sitemap_urls("sitemap.xml")
    else:
        urls = [f"{SITE}/"] + sitemap_urls("sitemap-news.xml")
    urls = list(dict.fromkeys(urls))
    bad = [u for u in urls if not u.startswith(f"{SITE}/")]
    if bad:
        raise SystemExit(f"URLs must be on {SITE}: {bad}")
    print(f"{len(urls)} URL(s)")
    for url in urls:
        print("  ", url)
    if "--dry-run" in flags:
        return
    check_key_live()
    payload = {
        "host": SITE_DOMAIN,
        "key": INDEXNOW_KEY,
        "keyLocation": KEY_URL,
        "urlList": urls[:10000],
    }
    req = urllib.request.Request(
        ENDPOINT,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": "pnn-indexnow"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            print("IndexNow response:", resp.status)
    except urllib.error.HTTPError as err:
        print("IndexNow response:", err.code, err.read().decode("utf-8", "replace")[:200])
        if err.code not in (200, 202):
            raise SystemExit(1)


if __name__ == "__main__":
    main()
