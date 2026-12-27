"""Local, offline brand layout preview; never makes or uploads a video."""
import argparse
from pathlib import Path
from PIL import Image
from bot import brand
from tools import test_picture

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "out" / "preview" / "test_picture.jpg"
DEFAULT_OUT = ROOT / "out" / "preview"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--picture", type=Path, default=SAMPLE)
    parser.add_argument("--subject", default="The Moon")
    parser.add_argument("--title", default="The Moon: Our Quiet Companion")
    parser.add_argument("--series", default="The Long Way Out")
    parser.add_argument("--part", default="Part 1")
    parser.add_argument("--credit", default=None)
    parser.add_argument("--minutes", type=float, default=120)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    if args.picture.resolve() == SAMPLE.resolve() and args.credit is None:
        test_picture.make(SAMPLE)
        credit = "Test picture (not an observation)"
    elif not args.credit:
        parser.error("Provide --credit when using another image.")
    else:
        credit = args.credit
    with Image.open(args.picture) as im:
        im.verify()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    brand.thumbnail(args.picture, args.subject, args.minutes, out/"thumbnail.jpg", args.part, args.series, credit)
    brand.title_frame(args.picture, args.title, out/"opening.jpg", args.part, args.series, credit)
    brand.long_end(out/"ending.jpg")
    brand.short_frame(args.picture, args.series, args.part, out/"shorts_frame.jpg", credit)
    brand.short_end(out/"shorts_ending.jpg")
    brand.short_fill(args.picture, out/"shorts_fill.jpg")
    brand.short_overlay(args.series, args.part, out/"shorts_layer.png", credit)
    brand.thumbnail_b(args.picture, args.subject, args.minutes, out/"thumbnail_b.jpg", args.part, args.series, credit)
    brand.short_cover(args.picture, args.subject, out/"shorts_cover.jpg", args.series, args.part, credit)
    brand.promo(args.picture, args.subject, out/"promo.jpg", args.series, args.part, credit)
    print(f"Previewed 10 templates in {out}")


if __name__ == "__main__":
    main()
