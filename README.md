# Banner Integrity QA

A small, deterministic preflight tool for e-commerce and promotional graphics. It helps designers catch factual and visual-layer regressions before a human reviews an image. It performs checks locally; no AI account, API key, cloud upload, or telemetry is required.

## Why it exists

When background generation or image compositing accidentally changes an identifiable product, a plausible-looking banner can be misleading. Pricing and typography mistakes can also be difficult to catch at mobile scale. This tool supplies repeatable, explicit checks as an early gate, not a substitute for art direction.

## Quick start

Requires Python 3.10+ and Pillow. Clone this repo, then from its root:

```sh
python -m pip install .
python make_demo.py demo
banner-qa demo/manifest.json --as-of 2026-12-26 --output demo/report.json
python -m unittest discover -s tests -v
```

The demo creates synthetic artwork; the displayed prices are not actual offers. The report uses exit code **0** for all declared checks passing, **1** for one or more failing checks, **2** for invalid input or unreadable files. Human review is always required.

## Input

Create a UTF-8 JSON manifest next to your images. The product reference is a transparent RGBA cutout of the original, not a generated substitute. The coordinates describe the intended placement on the final banner. For exact-pixel checks, use lossless PNG and the same resize algorithm. All boxes use pixel coordinates with an exclusive right/bottom edge.

```json
{
  "banner": "banner.png",
  "size": [1080, 1080],
  "product": {
    "reference": "original-cutout.png",
    "rect": [80, 180, 590, 900],
    "channel_tolerance": 0
  },
  "text_regions": [{
    "name": "old-price",
    "rect": [680, 620, 1020, 730],
    "foreground": "#243B29",
    "background": "#FFFFFF",
    "glyph_height_px": 46,
    "min_contrast": 4.5,
    "mobile_width": 360,
    "min_mobile_glyph_px": 12
  }],
  "prices": {
    "old": "100",
    "new": "60",
    "discount_percent": 40,
    "valid_until": "2099-01-08"
  }
}
```

* **Canvas size**: compares the exported dimensions against the declared dimensions.
* **Product identity**: LANCZOS-resizes the reference into the declared box and compares only pixels with alpha = 255. Reports per-channel threshold, count and fraction of differing opaque pixels, and mean maximum channel error. Tolerance 0 is strict; changing it explicitly relaxes the check.
* **Text contrast and scale**: calculates relative luminance contrast from declared layer colors and projects declared glyph height to a chosen mobile width. The common 4.5:1 ratio is a readily configurable heuristic, not a certification of banner accessibility.
* **Price arithmetic and date**: decimal nearest-integer, half-up rounding; optional expiry is inclusive. Prices and dates are supplied by the caller; the tool does not verify retailer claims or product availability.
* **JSON output**: consistent pass/fail checks for CI or local batch workflows.

All checks except canvas dimensions are optional. Omitting a check means it has not been evaluated. A pass does not prove product authenticity: the input reference and its placement must be trusted and visually checked.

## Limitations

No OCR, text localization, perceptual matching, automatic masking, perspective inference, shadow evaluation, or product recognition. Foreground/background colors and glyph height are declared by the caller and must correspond to the actual rendered text. Image format transformations, EXIF color changes, resampling, and intentional relighting may cause strict pixel differences. Do not raise tolerance simply to make a failed image pass. Inspect support geometry, contact shadows, lettering, and visual composition independently.

## Contributing

Use synthetic or rights-cleared fixtures only. Add a failing regression test and an explanation when reporting a bug. Please avoid posting client images, API keys, or private paths in issues. Code and docs MIT-licensed; third-party dependencies retain their own licenses.

Roadmap: multi-product manifest, optional pixel-difference masks, and non-destructive reports for batch exports. This is an initial release, not a claim of broad adoption.
