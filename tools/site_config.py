"""Single place for the site's name, domain and brand identifiers.

To move the site to a new domain later, change SITE_DOMAIN here (and EMAIL if the
mailbox moves), then run:

    python3 tools/build_layout.py
    python3 tools/update_seo.py

update_seo.py rewrites canonical, og:url, og:image, JSON-LD, sitemap.xml,
sitemap-news.xml, feed.xml and the robots.txt Sitemap lines from these values.
Hand-written mentions of the old domain, mailbox, and former X handle
(privacy, terms, author JSON-LD, footer links, twitter:site) are rewritten too.
"""

SITE_NAME = "Point North News"
FORMER_NAMES = ["Prankster News"]          # kept as JSON-LD alternateName so search engines link old and new
SITE_DOMAIN = "pointnorthnews.com"         # <- the one domain setting.
SITE = f"https://{SITE_DOMAIN}"
FORMER_EMAILS = ["tips@pranksternews.com"]  # rewritten to EMAIL on every page when EMAIL changes
FORMER_DOMAINS = ["pranksternews.com"]    # absolute URLs on these hosts are rewritten to SITE when update_seo.py runs
EMAIL = "tips@pointnorthnews.com"          # editorial mailbox shown on About/Contact/Privacy/Terms
TWITTER_SITE = "@PointNorthHQ"             # official X account
TWITTER_URL = f"https://x.com/{TWITTER_SITE.lstrip('@')}"
FORMER_TWITTER_HANDLES = ["PranksterNewsHQ"]  # profile URLs and @handles rewritten when update_seo.py runs
BLUESKY_HANDLE = "@pointnorthnews.com"
BLUESKY_URL = "https://bsky.app/profile/pointnorthnews.com"
SAME_AS = [                                # official social profiles; update when handles are renamed
    BLUESKY_URL,
    "https://www.linkedin.com/company/pointnorthnews",
    TWITTER_URL,
]

# IndexNow (Bing, Yandex and others). The key is public by design: it must be served
# at /<key>.txt so search engines can confirm we own the host. tools/indexnow.py pings with it.
INDEXNOW_KEY = "5d8c1f0e7b3a4c29a6e41b7f90d2c385"
