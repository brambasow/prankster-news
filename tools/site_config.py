"""Single place for the site's name, domain and brand identifiers.

To move the site to a new domain later, change SITE_DOMAIN here (and EMAIL if the
mailbox moves), then run:

    python3 tools/build_layout.py
    python3 tools/update_seo.py

update_seo.py rewrites canonical, og:url, og:image, JSON-LD, sitemap.xml,
sitemap-news.xml, feed.xml and the robots.txt Sitemap lines from these values.
Hand-written mentions of the old domain and mailbox (privacy, terms, author JSON-LD) are rewritten too.
"""

SITE_NAME = "Point North News"
FORMER_NAMES = ["Prankster News"]          # kept as JSON-LD alternateName so search engines link old and new
SITE_DOMAIN = "pranksternews.com"          # <- the one domain setting. Switch to "pointnorthnews.com" at cutover.
SITE = f"https://{SITE_DOMAIN}"
FORMER_EMAILS = ["tips@pranksternews.com"]  # rewritten to EMAIL on every page when EMAIL changes
FORMER_DOMAINS = ["pranksternews.com"]    # absolute URLs on these hosts are rewritten to SITE when update_seo.py runs
EMAIL = "tips@pranksternews.com"           # editorial mailbox shown on About/Contact/Privacy/Terms
TWITTER_SITE = "@PranksterNewsHQ"          # existing X account; change when a Point North News handle exists
SAME_AS = [                                # existing social profiles; update when handles are renamed
    "https://bsky.app/profile/pranksternews.bsky.social",
    "https://www.linkedin.com/company/prankster-news",
    "https://x.com/PranksterNewsHQ",
]
