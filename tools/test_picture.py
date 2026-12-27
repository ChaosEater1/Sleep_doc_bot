"""A plain drawn test picture (a grey disc on black) for offline previews and tests. Not an observation."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter


def make(path):
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        im = Image.new("RGB", (1280, 1280), (2, 2, 4))
        d = ImageDraw.Draw(im)
        d.ellipse((240, 240, 1040, 1040), fill=(170, 170, 165))
        for x, y, r in ((520, 470, 90), (760, 620, 60), (600, 800, 110), (820, 420, 40)):
            d.ellipse((x - r, y - r, x + r, y + r), fill=(120, 120, 118))
        im.filter(ImageFilter.GaussianBlur(2)).save(path, quality=92)
    return path
