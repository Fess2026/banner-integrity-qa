"""Deterministic local checks for product-banner preflight. No network, no OCR."""
from __future__ import annotations

import argparse
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
from pathlib import Path
from PIL import Image, ImageChops, ImageOps
import sys

VERSION = "0.1.0"
MAX_PIXELS = 20_000_000
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def open_image(path: Path, mode: str) -> Image.Image:
    with Image.open(path) as img:
        if img.width * img.height > MAX_PIXELS:
            raise ValueError("Image exceeds 20 megapixels")
        return ImageOps.exif_transpose(img).convert(mode)


def check(name: str, ok: bool, **details):
    return {"check": name, "pass": bool(ok), **details}


def integer(value, label):
    if type(value) is not int:
        raise ValueError(f"{label} must be an integer")
    return value


def validated_rect(rect, size):
    if not isinstance(rect, list) or len(rect) != 4:
        raise ValueError("Rect must be [left, top, right, bottom]")
    x, y, r, b = [integer(v, "rect coordinate") for v in rect]
    if not (0 <= x < r <= size[0] and 0 <= y < b <= size[1]):
        raise ValueError("Rect outside banner bounds or empty")
    return x, y, r, b


def color(value):
    if not isinstance(value, str) or len(value) != 7 or not value.startswith("#"):
        raise ValueError("Color must be #RRGGBB")
    return tuple(int(value[i:i+2], 16) for i in (1, 3, 5))


def luminance(rgb):
    vals = [v / 255 for v in rgb]
    lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055)/1.055)**2.4 for v in vals]
    return sum(a*b for a,b in zip(lin, (0.2126, 0.7152, 0.0722)))


def contrast_ratio(a, b):
    low, high = sorted((luminance(a), luminance(b)))
    return (high + 0.05) / (low + 0.05)


def compare_product(banner, source, rect, threshold):
    x, y, r, b = validated_rect(rect, banner.size)
    expected = source.resize((r-x, b-y), Image.Resampling.LANCZOS)
    alpha = expected.getchannel("A")
    mask = alpha.point(lambda a: 255 if a == 255 else 0)
    count = mask.histogram()[255]
    if count == 0:
        raise ValueError("No opaque reference pixels; supply a masked product cutout")
    delta = ImageChops.difference(banner.crop((x,y,r,b)), expected.convert("RGB"))
    channels = delta.split()
    maximum = ImageChops.lighter(ImageChops.lighter(channels[0], channels[1]), channels[2])
    changed = maximum.point(lambda v: 255 if v > threshold else 0)
    bad = ImageChops.multiply(mask, changed).histogram()[255]
    hist = ImageChops.multiply(maximum, mask).histogram()
    return check("product_integrity", bad == 0, opaque_pixels=count,
                 changed_pixels=bad, fraction_changed=round(bad/count, 6),
                 channel_tolerance=threshold,
                 mean_max_channel_error=round(sum(i*n for i,n in enumerate(hist))/count, 4))


def decimal_value(value, name):
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise ValueError(f"{name}: use a decimal string or integer")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"{name}: invalid decimal") from exc
    if not result.is_finite() or abs(result) > Decimal("1000000000"):
        raise ValueError(f"{name}: non-finite or out of bounds")
    return result


def price_check(data, as_of):
    old = decimal_value(data["old"], "old price")
    new = decimal_value(data["new"], "new price")
    discount = integer(data["discount_percent"], "discount percent")
    if old <= 0 or new < 0 or new > old or not 0 <= discount <= 100:
        raise ValueError("Prices or percentage are outside the valid range")
    actual = int(((old-new)/old*100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    checks = [check("discount_math", discount == actual, declared=discount, calculated=actual)]
    if "valid_until" in data:
        until = date.fromisoformat(data["valid_until"])
        checks.append(check("offer_date", until >= as_of, valid_until=until.isoformat(),
                            as_of=as_of.isoformat()))
    return checks


def run(manifest_path: Path, as_of: date):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise ValueError("Manifest must be a JSON object")
    root = manifest_path.resolve().parent
    banner = open_image(root / manifest["banner"], "RGB")
    expected_size = manifest.get("size", [1080, 1080])
    if (not isinstance(expected_size, list) or len(expected_size) != 2
            or any(type(n) is not int or n <= 0 for n in expected_size)):
        raise ValueError("size must contain two positive integers")
    results = [check("canvas_size", list(banner.size) == expected_size,
                     expected=expected_size, actual=list(banner.size))]
    if "product" in manifest:
        p = manifest["product"]
        source = open_image(root / p["reference"], "RGBA")
        tol = integer(p.get("channel_tolerance", 0), "channel_tolerance")
        if not 0 <= tol <= 255:
            raise ValueError("channel_tolerance must be within 0..255")
        results.append(compare_product(banner, source, p["rect"], tol))
    for index, text in enumerate(manifest.get("text_regions", [])):
        x, y, r, b = validated_rect(text["rect"], banner.size)
        label = text.get("name", str(index))
        # Declared colors, not OCR or segmentation; callers must supply actual layer colors.
        ratio = contrast_ratio(color(text["foreground"]), color(text["background"]))
        minimum = float(text.get("min_contrast", 4.5))
        target_width = integer(text.get("mobile_width", 360), "mobile_width")
        glyph_height = integer(text["glyph_height_px"], "glyph_height_px")
        min_glyph = integer(text.get("min_mobile_glyph_px", 12), "min_mobile_glyph_px")
        if not 1 <= minimum <= 21 or min(target_width,glyph_height,min_glyph) <= 0:
            raise ValueError("Text thresholds out of bounds")
        if glyph_height > b-y:
            raise ValueError("glyph_height_px exceeds declared text region height")
        projected = glyph_height * target_width / banner.width
        results.append(check(f"text_contrast:{label}", ratio >= minimum,
                             ratio=round(ratio, 3), minimum=minimum))
        results.append(check(f"text_mobile_height:{label}", projected >= min_glyph,
                             projected_px=round(projected, 2), minimum_px=min_glyph))
    if "prices" in manifest:
        results.extend(price_check(manifest["prices"], as_of))
    return {"version": VERSION, "passed": all(r["pass"] for r in results),
            "checks": results, "manual_review_required": True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--as-of", type=date.fromisoformat, default=date.today())
    parser.add_argument("--output", type=Path, help="Write JSON report here, as well as stdout")
    args = parser.parse_args(argv)
    try:
        report = run(args.manifest, args.as_of)
    except (OSError, ValueError, KeyError, TypeError, InvalidOperation, Image.DecompressionBombError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    output = json.dumps(report, indent=2, ensure_ascii=False)
    print(output)
    if args.output:
        try:
            args.output.write_text(output+"\n", encoding="utf-8")
        except OSError as exc:
            print(json.dumps({"error": str(exc)}), file=sys.stderr)
            return 2
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
