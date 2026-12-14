# Point North News

The public site. Cloudflare Pages should publish this repository from `main` with no build step. The site root is this folder (`wrangler.jsonc` sets the asset directory to `.`). A commit on `main` is the deploy.

## Editor's Picks

The homepage Editor's Picks row is four stories chosen by `tools/build_layout.py`. They rotate once per America/New_York date.

The pool is every non-sports story that is not already the lead, one of the two side stories, or in a section strip. Sports stories are never eligible. Stories marked `noindex` are retired (stale) and are skipped. The builder prefers stories from the last 30 days and widens to 45, then further, only when that pool cannot fill four picks while skipping yesterday's set and keeping at most two stories from one section. Selection is deterministic for that Eastern date: the same date produces the same picks unless the leftover pool itself changed. A scheduled publish at 7, 8, or 9 AM ET therefore keeps the picks when it does not change which stories are left over, and can change them when it does. The row avoids yesterday's set when the pool is large enough, and shows at most two stories from the same section when the pool allows.

`tools/update_seo.py` rewrites heads, sitemaps, and the RSS feed. It does not change the picks row or the homepage story list.

Rebuild the homepage, optionally for a specific Eastern date:

```bash
python3 tools/build_layout.py
python3 tools/build_layout.py --date 2026-12-14
PICKS_DATE=2026-12-14 python3 tools/build_layout.py
python3 tools/build_layout.py --home-only          # index.html only
```

GitHub Actions workflow [Rotate Editor's Picks](.github/workflows/rotate-editors-picks.yml) runs at 04:05 and 05:05 UTC, which is 12:05 AM EDT and 12:05 AM EST. The builder uses the Eastern date, and the job commits `index.html` only when it changed, so the run that is still the previous Eastern evening does nothing. `main` is not a protected branch, so the job pushes that commit directly (Cloudflare then publishes it). Run it by hand from the Actions tab: Rotate Editor's Picks → Run workflow. Or from the command line, on a checkout of `main`:

```bash
python3 tools/build_layout.py --home-only
```

## SEO feeds

`tools/update_seo.py` rewrites canonical, social, and NewsArticle tags in page heads, and regenerates `sitemap.xml`, `sitemap-news.xml`, `feed.xml`, and `llms.txt` (a plain-text site summary for AI assistants) from `stories/`. After adding a story, run:

```bash
python3 tools/update_seo.py
```

The news sitemap includes stories published in the last 48 hours. The RSS feed lists the 30 newest stories. `llms.txt` lists the 12 newest stories.

## IndexNow

`update_seo.py` also writes the IndexNow key file (`/<key>.txt`, key in `tools/site_config.py`). After a story is deployed and live, tell Bing and other IndexNow engines:

```bash
python3 tools/indexnow.py            # home + stories from the last 48 hours
python3 tools/indexnow.py URL ...    # specific URLs
```

## Images

New story images should be about 1280 pixels wide, saved as JPEG, and kept under 250 KB. The hero image on a page can load immediately. Every other image should use `loading="lazy"`.
