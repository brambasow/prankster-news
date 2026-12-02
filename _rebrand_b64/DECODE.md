# Rebrand binary assets

Base64 copies of binaries for the Point North News rebrand. A cloud agent must, on this branch:

1. For each `_rebrand_b64/<name>.b64`, run `base64 -d _rebrand_b64/<name>.b64 > <name>` (repo root), overwriting the existing file: favicon.ico, favicon.png, apple-touch-icon.png, og.jpg, gaza-map-og.jpg, ukraine-map-og.jpg.
2. Verify with `file`: favicon.ico is an ICO (16/32/48), favicon.png is 32x32 PNG, apple-touch-icon.png is 180x180 PNG, og.jpg and the two map jpgs are 1200x630 JPEG.
3. `git rm -r _rebrand_b64` so none of this ships.
4. Commit and push to rebrand/point-north-news. Do not merge.
