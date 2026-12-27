"""Lights Out Observatory's production art direction.

The only non-documentary graphics are the channel mark, decorative chart arcs and
text. Episode images must be supplied by the existing licensed-image pipeline;
the renderers do not invent astrophotography or fetch anything.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps
import config

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets" / "brand"
FONTS = ROOT / "fonts"
NAVY = (11, 23, 38)
DEEP = (6, 15, 25)
IVORY = (228, 230, 222)
GOLD = (189, 163, 128)
MUTED = (159, 180, 196)
LINE = (44, 64, 82)
TAGLINE = "Explore the universe. Drift into sleep."
VERSION = "1.0.0"


def enabled():
    return bool(getattr(config, "OBSERVATORY_BRANDING", True) and
                config.TOPIC == "space" and (ASSETS / "mark.png").is_file())


def font(size, serif=False):
    ft = ImageFont.truetype(str(FONTS / ("Cinzel.ttf" if serif else "Montserrat.ttf")), size)
    # Bundled Montserrat is variable and defaults to Thin. Medium remains readable on phones.
    try:
        if serif:  # Cinzel at weight 550 matches the logo and banner lettering
            ft.set_variation_by_axes([550])
        else:
            ft.set_variation_by_name("Medium")
    except (AttributeError, OSError, ValueError):
        pass
    return ft


def _wrap(draw, text, ft, width):
    # Wrap at word boundaries; split a single unbroken token only as a last resort.
    words = str(text).split()
    lines, cur = [], ""
    for word in words:
        if draw.textlength(word, font=ft) > width:
            if cur:
                lines.append(cur)
                cur = ""
            frag = ""
            for ch in word:
                if frag and draw.textlength(frag + ch, font=ft) > width:
                    lines.append(frag)
                    frag = ch
                else:
                    frag += ch
            cur = frag
            continue
        candidate = f"{cur} {word}".strip()
        if cur and draw.textlength(candidate, font=ft) > width:
            lines.append(cur)
            cur = word
        else:
            cur = candidate
    if cur:
        lines.append(cur)
    return lines or [""]


def fit(draw, text, width, height, maximum, minimum=18, serif=False, max_lines=3):
    """Fit a complete text block; ellipsize only pathological input."""
    for size in range(maximum, minimum - 1, -2):
        ft = font(size, serif)
        lines = _wrap(draw, text, ft, width)
        step = round(size * 1.24)
        if len(lines) <= max_lines and step * len(lines) <= height:
            return ft, lines, step
    ft = font(minimum, serif)
    step = round(minimum * 1.24)
    n = max(1, min(max_lines, height // step))
    lines = _wrap(draw, text, ft, width)
    if len(lines) > n:
        lines = lines[:n]
        last = lines[-1]
        while last and draw.textlength(last + "…", font=ft) > width:
            last = last[:-1]
        lines[-1] = last + "…"
    return ft, lines, step


def block(draw, text, x, y, width, height, maximum, minimum=18,
          serif=False, max_lines=3, colour=IVORY, center=False):
    ft, lines, step = fit(draw, text, width, height, maximum, minimum, serif, max_lines)
    for i, line in enumerate(lines):
        draw.text((x + width / 2 if center else x, y + i * step), line,
                  font=ft, fill=colour, anchor="mt" if center else "lt")
    return len(lines) * step


def mark(im, x, y, width, brightness=1):
    with Image.open(ASSETS / "mark.png") as original:
        icon = original.convert("RGBA")
    icon = icon.resize((width, round(width * icon.height / icon.width)), Image.Resampling.LANCZOS)
    if brightness < 1:
        a = icon.getchannel("A")
        icon = icon.point(lambda p: round(p * brightness))
        icon.putalpha(a)
    im.paste(icon, (round(x), round(y)), icon)
    return icon.height


def _canvas(size, quiet=False):
    im = Image.new("RGB", size, DEEP if quiet else NAVY)
    d = ImageDraw.Draw(im)
    w, h = size
    # Abstract orbital motifs, NOT a chart of measured positions.
    colour = (15, 24, 33) if quiet else LINE
    d.arc((int(w*.38), -int(h*.75), int(w*1.45), int(h*.74)),
          80, 224, fill=colour, width=max(1, w//800))
    d.arc((-int(w*.7), int(h*.38), int(w*.49), int(h*1.5)),
          208, 342, fill=colour, width=max(1, w//900))
    return im


def _photo(im, picture, box):
    """Contain real picture without altering its colour or stretching its subject."""
    x, y, w, h = map(int, box)
    with Image.open(picture) as src:
        photo = ImageOps.exif_transpose(src).convert("RGB")
        photo = ImageOps.contain(photo, (w, h), Image.Resampling.LANCZOS)
    im.paste(photo, (x + (w-photo.width)//2, y + (h-photo.height)//2))
    return im


def _save(im, out):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() in (".jpg", ".jpeg"):
        im.save(out, quality=92, optimize=True)
    else:
        im.save(out)
    return str(out)


def series_line(series=None, part=None):
    return "  /  ".join(s.upper() for s in (series, part) if s) or "NIGHTLY OBSERVATORY"


def runtime(minutes):
    n = max(1, round(minutes))
    return (f"{n//60}H {n%60:02d}M" if n >= 60 else f"{n} MIN")


def thumbnail(picture, subject, minutes, out, part=None, series=None, credit=None):
    """16:9, compact left title and contained authentic hero image, mobile-readable."""
    im = _canvas((1280, 720))
    d = ImageDraw.Draw(im)
    # The hero is deliberately ungraded, full subject visible and no artificial glow.
    d.rectangle((637, 0, 1279, 719), fill=(3, 8, 15))
    _photo(im, picture, (641, 44, 634, 600))
    d = ImageDraw.Draw(im)
    d.line((636, 35, 636, 685), fill=LINE, width=2)
    mark(im, 54, 46, 74)
    block(d, config.CHANNEL_NAME.upper(), 145, 53, 430, 48, 22, 16, max_lines=2)
    d.line((54, 138, 584, 138), fill=LINE, width=2)
    block(d, series_line(series, part), 54, 177, 534, 62, 24, 18, max_lines=2, colour=GOLD)
    # title dominates, no badges or false urgency.
    ft, lines, step = fit(d, subject.upper(), 530, 290, 103, 35, True, 4)
    y = 274 + max(0, (233 - step*len(lines))//2)
    for i, line in enumerate(lines):
        d.text((54, y + i*step), line, font=ft, fill=IVORY, anchor="lt")
    d.line((54, 590, 584, 590), fill=LINE, width=2)
    block(d, f"{runtime(minutes)}  ·  SPACE FOR SLEEP", 54, 628, 535, 35, 25, 20, colour=MUTED, max_lines=1)
    if credit:
        block(d, credit, 662, 655, 589, 45, 18, 15, max_lines=2, colour=MUTED)
    return _save(im, out)


def title_frame(picture, title, out, part=None, series=None, credit=None):
    """Gentle 1920×1080 welcome: quiet masthead, actual image, source caption."""
    im = _canvas((1920, 1080), quiet=True)
    d = ImageDraw.Draw(im)
    mark(im, 108, 100, 120, .73)
    block(d, config.CHANNEL_NAME.upper(), 255, 120, 790, 58, 31, 22, colour=MUTED, max_lines=2)
    d.line((108, 220, 1812, 220), fill=LINE, width=2)
    _photo(im, picture, (1030, 263, 780, 608))
    d = ImageDraw.Draw(im)
    block(d, series_line(series, part), 108, 294, 850, 70, 31, 23, colour=GOLD, max_lines=2)
    block(d, title, 108, 414, 840, 335, 100, 40, serif=True, max_lines=4, colour=(180, 195, 204))
    block(d, TAGLINE, 108, 868, 850, 64, 33, 24, colour=MUTED, max_lines=2)
    if credit:
        block(d, credit, 1030, 903, 780, 92, 23, 17, colour=MUTED, max_lines=2, center=True)
    return _save(im, out)


def long_end(out):
    """Sleep-safe, deliberately low-contrast ending; never replaces the dimmed starfield."""
    im = _canvas((1920, 1080), quiet=True)
    d = ImageDraw.Draw(im)
    mark(im, 880, 360, 160, .30)
    block(d, "Goodnight.", 510, 530, 900, 140, 74, 55, serif=True,
          colour=(58, 74, 87), max_lines=1, center=True)
    block(d, config.CHANNEL_NAME, 510, 650, 900, 70, 30, 24, colour=(41, 56, 70), center=True)
    return _save(im, out)


def short_frame(picture, series, part, out, credit=None):
    """Vertical clip frame, reserving center-lower band for existing word captions.
    Keep text away from platform's right-hand controls and lower description."""
    im = _canvas((1080, 1920))
    d = ImageDraw.Draw(im)
    mark(im, 86, 182, 90)
    block(d, config.CHANNEL_NAME.upper(), 201, 186, 720, 70, 31, 24, max_lines=2)
    block(d, series_line(series, part), 88, 312, 830, 86, 27, 20, colour=GOLD, max_lines=2)
    d.rectangle((70, 410, 950, 1050), fill=DEEP)
    _photo(im, picture, (80, 420, 860, 620))
    d = ImageDraw.Draw(im)
    if credit:
        block(d, credit, 88, 1076, 830, 105, 24, 18, colour=MUTED, max_lines=2)
    return _save(im, out)


def short_cover(picture, subject, out, series=None, part=None, credit=None):
    """9:16 cover; upload where supported or select a representative in-video frame."""
    im = _canvas((1080, 1920))
    d = ImageDraw.Draw(im)
    mark(im, 86, 185, 106)
    block(d, config.CHANNEL_NAME.upper(), 224, 192, 700, 90, 31, 23, max_lines=2)
    block(d, series_line(series, part), 90, 350, 830, 85, 30, 22, colour=GOLD, max_lines=2)
    _photo(im, picture, (74, 478, 872, 630))
    d = ImageDraw.Draw(im)
    block(d, subject.upper(), 90, 1155, 820, 265, 81, 35, serif=True, max_lines=3)
    if credit:
        block(d, credit, 90, 1450, 820, 80, 25, 18, max_lines=2, colour=MUTED)
    return _save(im, out)


def short_end(out):
    """Vertical end card, with room for spoken CTA captions and no fake UI controls."""
    im = _canvas((1080, 1920))
    d = ImageDraw.Draw(im)
    mark(im, 346, 435, 320)
    block(d, "LIGHTS OUT", 90, 730, 840, 120, 82, 64, serif=True, max_lines=1, center=True)
    block(d, "OBSERVATORY", 90, 830, 840, 100, 64, 48, serif=True, max_lines=1, center=True)
    block(d, "Full journey on YouTube", 90, 978, 840, 90, 36, 28, colour=GOLD, max_lines=1, center=True)
    return _save(im, out)


def promo(picture, subject, out, series=None, part=None, credit=None):
    """1080×1350 portrait feed card: manually share after publishing an episode."""
    im = _canvas((1080, 1350))
    d = ImageDraw.Draw(im)
    mark(im, 72, 66, 90)
    block(d, config.CHANNEL_NAME.upper(), 190, 76, 820, 52, 27, 20, max_lines=1)
    block(d, series_line(series, part), 72, 182, 930, 85, 27, 20, colour=GOLD, max_lines=2)
    _photo(im, picture, (72, 285, 936, 600))
    d = ImageDraw.Draw(im)
    block(d, subject.upper(), 72, 923, 936, 240, 84, 36, serif=True, max_lines=3)
    if credit:
        block(d, credit, 72, 1180, 936, 60, 20, 16, colour=MUTED, max_lines=2)
    block(d, "Tonight's journey  ·  Space documentaries for sleep", 72, 1263, 936, 55, 23, 18, colour=GOLD, max_lines=2)
    return _save(im, out)


# ---------------------------------------------------------------- full-screen layouts (v1.1)
def _cover(picture, size, focus_x=0.5):
    """Fill `size` with the real picture. Wide pictures are cropped to fill; square or tall pictures
    (a planet on black, say) are fitted to the height and set against their own background colour,
    with a soft edge, so the subject is never cut in half."""
    W, H = size
    with Image.open(picture) as src:
        photo = ImageOps.exif_transpose(src).convert("RGB")
    aspect = photo.width / photo.height
    vertical_wide = H > W and aspect > 1.3
    if aspect >= W / H * 0.9 and not vertical_wide:
        return ImageOps.fit(photo, size, Image.Resampling.LANCZOS, centering=(focus_x, 0.5))
    # median colour of the picture's border = its own sky
    small = photo.resize((64, 64))
    px = [small.getpixel((x, y)) for x in range(64) for y in (0, 63)] + \
         [small.getpixel((x, y)) for y in range(64) for x in (0, 63)]
    bg = tuple(sorted(p[c] for p in px)[len(px) // 2] for c in range(3))
    canvas = Image.new("RGB", size, bg)
    if vertical_wide:  # a wide picture in a tall frame: large (sides trimmed a little), set into its own sky
        tw = round(W * 1.6)
        photo = photo.resize((tw, round(tw / aspect)), Image.Resampling.LANCZOS)
        photo = photo.crop(((tw - W) // 2, 0, (tw - W) // 2 + W, photo.height))
        x, y = 0, round(H * 0.45 - photo.height / 2)
    elif H >= W:  # vertical: fit the width, centred a little above the middle
        photo = ImageOps.contain(photo, (W, round(H * 0.9)), Image.Resampling.LANCZOS)
        x, y = (W - photo.width) // 2, round(H * 0.42 - photo.height / 2)
    else:       # wide: fit the height, placed towards focus_x
        photo = ImageOps.contain(photo, (W, H), Image.Resampling.LANCZOS)
        x, y = round((W - photo.width) * focus_x), (H - photo.height) // 2
    mask = Image.new("L", photo.size, 255)
    md = ImageDraw.Draw(mask)
    feather = max(8, min(photo.size) // 9)
    for i in range(feather):  # soft edges blend into the sky colour
        a = round(255 * i / feather)
        md.rectangle((i, i, photo.width - 1 - i, photo.height - 1 - i), outline=a)
    canvas.paste(photo, (max(0, x), max(0, y)), mask)
    return canvas


def _shade(im, side, strength=0.8, reach=0.55):
    """Darken one side (left/top/bottom) so text on it stays readable."""
    W, H = im.size
    grad = Image.new("L", (W, H), 0)
    g = ImageDraw.Draw(grad)
    n = round((W if side == "left" else H) * reach)
    for i in range(n):
        a = round(255 * strength * (1 - i / n) ** 1.6)
        if side == "left":
            g.line((i, 0, i, H), fill=a)
        elif side == "top":
            g.line((0, i, W, i), fill=a)
        else:
            g.line((0, H - 1 - i, W, H - 1 - i), fill=a)
    return Image.composite(Image.new("RGB", (W, H), DEEP), im, grad)


def _shadow_text(im, xy, text, ft, fill, anchor="lt", blur=6):
    from PIL import ImageFilter
    layer = Image.new("L", im.size, 0)
    ImageDraw.Draw(layer).text(xy, text, font=ft, fill=200, anchor=anchor)
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    im.paste(Image.new("RGB", im.size, (0, 0, 0)), (0, 0), layer)
    ImageDraw.Draw(im).text(xy, text, font=ft, fill=fill, anchor=anchor)


def thumbnail_b(picture, subject, minutes, out, part=None, series=None, credit=None):
    """Version B for YouTube's Test & Compare: the real picture fills the frame, same title text and logo.
    The picture's centre sits right of the middle, so the subject doesn't hide behind the title."""
    W, H = 1280, 720
    with Image.open(picture) as src:
        photo = ImageOps.exif_transpose(src).convert("RGB")
    if photo.width / photo.height >= 1.3:
        im = _cover(picture, (W, H))  # only used for its sky colour edges below
        sky = im.resize((1, 1), Image.Resampling.BOX).getpixel((0, 0))
        im = Image.new("RGB", (W, H), tuple(min(c, 30) for c in sky))
        h = round(H * 1.1)
        photo = photo.resize((round(h * photo.width / photo.height), h), Image.Resampling.LANCZOS)
        x = round(W * 0.68 - photo.width / 2)
        mask = Image.new("L", photo.size, 255)
        md = ImageDraw.Draw(mask)
        fw = photo.width // 4
        for i in range(fw):  # soft left edge
            md.line((i, 0, i, photo.height), fill=round(255 * i / fw))
        im.paste(photo, (x, (H - h) // 2), mask)
    else:
        im = _cover(picture, (W, H), focus_x=1.0)
    im = _shade(im, "left", 0.92, 0.62)
    d = ImageDraw.Draw(im)
    mark(im, 54, 46, 74)
    block(d, config.CHANNEL_NAME.upper(), 145, 53, 430, 48, 22, 16, max_lines=2)
    block(d, series_line(series, part), 54, 150, 560, 62, 24, 18, max_lines=2, colour=GOLD)
    ft, lines, step = fit(d, subject.upper(), 560, 330, 103, 35, True, 4)
    y = 230 + max(0, (300 - step * len(lines)) // 2)
    for i, line in enumerate(lines):
        _shadow_text(im, (54, y + i * step), line, ft, IVORY)
    d = ImageDraw.Draw(im)
    block(d, f"{runtime(minutes)}  ·  SPACE FOR SLEEP", 54, 600, 560, 35, 25, 20, colour=MUTED, max_lines=1)
    if credit:
        block(d, credit, 54, 648, 560, 40, 17, 14, max_lines=1, colour=MUTED)
    return _save(im, out)


SHORT_SIZE = (1080, 1920)


def short_fill(picture, out):
    """A full-screen 9:16 picture for the vertical clips (made at 2x so the slow zoom stays sharp)."""
    im = _cover(picture, (2160, 3840))
    return _save(im, out)


def _rgba_text(im, xy, text, ft, fill, anchor="lt", shadow=200, blur=7):
    """Text with a soft dark glow behind it, so it reads on bright pictures too."""
    from PIL import ImageFilter
    layer = Image.new("L", im.size, 0)
    ImageDraw.Draw(layer).text(xy, text, font=ft, fill=shadow, anchor=anchor, stroke_width=4)
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    dark = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dark.putalpha(layer)
    im.alpha_composite(dark)
    ImageDraw.Draw(im).text(xy, text, font=ft, fill=fill, anchor=anchor)


def short_overlay(series, part, out, credit=None):
    """The still layer over a vertical clip: small logo + series at the top, a small picture credit near the
    bottom. Kept clear of the apps' own buttons (top bar, right-hand column, bottom description)."""
    W, H = SHORT_SIZE
    im = Image.new("RGBA", SHORT_SIZE, (0, 0, 0, 0))
    band = Image.new("L", (W, 560), 0)  # soft dark band at the top
    bd = ImageDraw.Draw(band)
    for i in range(560):
        bd.line((0, i, W, i), fill=round(205 * (1 - i / 560) ** 1.3))
    im.paste(Image.new("RGBA", (W, 560), (*DEEP, 255)), (0, 0), band)
    with Image.open(ASSETS / "mark.png") as m:
        icon = m.convert("RGBA")
    icon = icon.resize((84, round(84 * icon.height / icon.width)), Image.Resampling.LANCZOS)
    im.alpha_composite(icon, (72, 196))
    _rgba_text(im, (172, 196 + icon.height / 2), config.CHANNEL_NAME.upper(), font(30), (*IVORY, 255), "lm")
    _rgba_text(im, (74, 196 + icon.height + 34), series_line(series, part), font(28), (*GOLD, 255))
    if credit:
        ft = font(24)
        lines = _wrap(ImageDraw.Draw(im), credit, ft, 760)[:2]
        y = 1350
        for ln in lines:
            _rgba_text(im, (74, y), ln, ft, (*IVORY, 225), shadow=230, blur=6)
            y += 32
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return str(out)
