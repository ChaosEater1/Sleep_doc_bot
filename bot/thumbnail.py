"""
The channel's thumbnail template (1280x720), the same look on every video so the channel is
recognisable: the episode's picture under the channel's dark grade, a soft fade on the left, the title in a
classic serif, a crescent moon and a length badge.
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config

TW, TH = 1280, 720
FONTS = os.path.join(os.path.dirname(__file__), "..", "fonts")
CREAM = config.P["text"]
GOLD = config.P["accent"]


def _font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)


def _wrap(draw, text, font, width):
    lines, line = [], ""
    for w in text.split():
        t = (line + " " + w).strip()
        if draw.textlength(t, font=font) <= width or not line:
            line = t
        else:
            lines.append(line)
            line = w
    return lines + ([line] if line else [])


def make(picture, text, minutes, out, part=None):
    im = Image.open(picture).convert("RGB")
    s = max(TW / im.width, TH / im.height)
    im = im.resize((math.ceil(im.width * s), math.ceil(im.height * s)), Image.LANCZOS)
    l, t = (im.width - TW) // 2, (im.height - TH) // 2
    a = np.asarray(im.crop((l, t, l + TW, t + TH))).astype(np.float32)
    a *= np.array(config.P["tint"], dtype=np.float32) * min(1.0, config.BRIGHTNESS + 0.1)
    x = np.linspace(0, 1, TW, dtype=np.float32)[None, :, None]
    a *= np.clip(0.28 + 1.1 * x, 0.28, 1.0)  # darker on the left, where the words go
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)

    # title: as large as fits in the left 56%
    words = text.upper()
    for size in range(118, 46, -4):
        f = _font("Cinzel.ttf", size)
        lines = _wrap(d, words, f, TW * 0.56)
        if len(lines) <= 3 and size * 1.08 * len(lines) <= TH * 0.56:
            break
    y = (TH - size * 1.08 * len(lines)) / 2 + 10
    shadow = Image.new("L", (TW, TH), 0)
    sd = ImageDraw.Draw(shadow)
    for k, ln in enumerate(lines):
        sd.text((64, y + k * size * 1.08 + 4), ln, font=f, fill=200)
    im.paste((0, 0, 0), mask=shadow.filter(ImageFilter.GaussianBlur(8)))
    d = ImageDraw.Draw(im)
    for k, ln in enumerate(lines):
        d.text((60, y + k * size * 1.08), ln, font=f, fill=CREAM)

    # crescent moon (top left) and length badge (bottom left)
    m = Image.new("L", (120, 120), 0)
    md = ImageDraw.Draw(m)
    md.ellipse((10, 10, 110, 110), fill=255)
    md.ellipse((38, 0, 128, 92), fill=0)
    glow = m.filter(ImageFilter.GaussianBlur(10))
    im.paste((255, 214, 140), (52, 40), glow.point(lambda v: v // 3))
    im.paste(GOLD, (52, 40), m)
    hours = max(0.5, round(minutes / 30) / 2)  # nearest half hour
    badge = f"{hours:.1f}".rstrip("0").rstrip(".") + (" HOUR" if hours == 1 else " HOURS") + " · SLEEP"
    if part:
        badge = f"{part.upper()} · {badge}"
    fb = _font("Montserrat.ttf", 30)
    bw = d.textlength(badge, font=fb)
    d.rounded_rectangle((60, TH - 98, 60 + bw + 40, TH - 46), radius=26, fill=(20, 14, 8), outline=GOLD, width=2)
    d.text((80, TH - 92), badge, font=fb, fill=GOLD)
    im.save(out, quality=92)
    return out
