"""Find one freely licensed historical image per beat (Wikimedia Commons)."""
import os
import re

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from . import wiki
import config
from .http import download

FONT = os.path.join(os.path.dirname(__file__), "..", "fonts", "Montserrat.ttf")


# Pictures: prefer period artwork, maps and engravings; never use graphic photos of bodies.
GRAPHIC = re.compile(r"corpse|cadaver|dead[ _-]?bod|bodies[ _-]of|autopsy|mutilat|decapitat|severed|"
                     r"dismember|disembowel|gore\b|exhum|morgue|mortuary", re.I)
ART = re.compile(r"painting|engraving|woodcut|etching|lithograph|illustration|drawing|\bmap\b|manuscript|"
                 r"\bprint\b|fresco|miniature|portrait|chronicle|codex|sketch|broadside|caricature|plate", re.I)
OLD_YEAR = re.compile(r"(?<!\d)1[0-8]\d\d(?!\d)")
MODERN = re.compile(r"photograph|\bphoto\b|\bdsc[_ ]?\d|\bimg[_ ]?\d|20[0-2]\d", re.I)


def _usable(x):
    return not GRAPHIC.search(x["file"])


def _score(x):
    f = x["file"]
    return 2 * bool(ART.search(f)) + bool(OLD_YEAR.search(f)) - bool(MODERN.search(f))


def _best(results, used, top=6):
    """Among the most relevant few unused results, take the one that looks most like period art."""
    cand = [x for x in results if x["file"] not in used and _usable(x)][:top]
    return max(cand, key=_score) if cand else None


END_SCREEN_IMAGE = os.path.join(os.path.dirname(__file__), "..", "assets", "end_screen.png")
ART_WORDS = ("painting", "engraving", "woodcut", "illustration", "map", "manuscript")


def _queries(q, title):
    """Several ways to search for one beat, most specific first."""
    words = q.split()
    out = [q]
    if len(words) > 2:
        out.append(" ".join(words[:2]))
    if len(words) > 1:
        out.append(f"{words[0]} {ART_WORDS[len(q) % len(ART_WORDS)]}")
    out.append(title)
    return list(dict.fromkeys(x for x in out if x.strip()))


def _pool(title):
    """Every usable picture we can find for the topic as a whole: the article's own pictures,
    pictures from the same article in other languages, and Commons searches for the topic."""
    files, pool, seen = [], [], set()
    try:
        files += wiki.article_image_files(title)
        for lang, t in wiki.other_language_titles(title):
            try:
                files += wiki.article_image_files(t, lang)
            except Exception:
                pass
    except Exception as e:
        print("  ! article images failed:", e)
    try:
        pool += wiki.commons_info(list(dict.fromkeys(f for f in files if not wiki.SKIP_FILE.search(f))))
    except Exception as e:
        print("  ! image info failed:", e)
    for q in [title] + [f"{title} {w}" for w in ART_WORDS[:3]]:
        try:
            pool += wiki.commons_search(q, limit=20)
        except Exception:
            pass
    out = []
    pool = sorted((x for x in pool if _usable(x)), key=_score, reverse=True)
    for x in pool:
        if x["file"] not in seen:
            seen.add(x["file"])
            out.append(x)
    return out


CINZEL = os.path.join(os.path.dirname(__file__), "..", "fonts", "Cinzel.ttf")
GOLD, RED = (232, 181, 71), (150, 34, 22)


def _font(size, weight=b"Bold"):
    try:
        f = ImageFont.truetype(CINZEL, size)
        f.set_variation_by_name(weight)
        return f
    except Exception:
        return ImageFont.truetype(FONT, size)


def _vertical_end_card(src, W, H):
    """A full-screen 9:16 end card built from the artwork itself: its parchment edges become the
    background, the logo sits large near the top, and a Subscribe button sits under the captions."""
    sw, sh = src.size
    # background: the artwork's grungy map edges (no logo in them), mirrored into a seamless texture
    strip = src.crop((0, 0, int(sw * 0.17), sh))
    strip = strip.resize((W // 2, H), Image.LANCZOS)
    bg = Image.new("RGB", (W, H))
    bg.paste(strip, (0, 0))
    bg.paste(ImageOps.mirror(strip), (W // 2, 0))
    bg = ImageEnhance.Brightness(bg).enhance(0.72)
    # the logo: crop away the empty sides so the ring and title fill the width
    l, r = int(sw * 0.15), int(sw * 0.85)
    logo = src.crop((l, 0, r, sh))
    lw = int(W * 0.96)
    logo = logo.resize((lw, round(logo.height * lw / logo.width)), Image.LANCZOS)
    mask = Image.new("L", logo.size, 255)
    md = ImageDraw.Draw(mask)
    fade = 140
    for k in range(fade):  # feather every edge into the background
        a = int(255 * (k / fade) ** 1.6)
        md.rectangle((k, k, logo.width - 1 - k, logo.height - 1 - k), outline=a)
    top = int(H * 0.035)
    bg.paste(logo, ((W - lw) // 2, top), mask)
    # soft vignette to pull the eye to the centre
    vig = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vig).ellipse((-W * 0.35, -H * 0.12, W * 1.35, H * 1.12), fill=255)
    vig = vig.filter(ImageFilter.GaussianBlur(160))
    bg = Image.composite(bg, Image.new("RGB", (W, H), (8, 4, 3)), vig)
    d = ImageDraw.Draw(bg)
    # Subscribe button: under the logo, above where the captions sit
    f = _font(int(W * 0.068))
    label = "SUBSCRIBE"
    tw = d.textlength(label, font=f)
    bw, bh = int(tw + W * 0.16), int(W * 0.13)
    bx, by = (W - bw) // 2, int(H * 0.515)
    d.rounded_rectangle((bx + 6, by + 10, bx + bw + 6, by + bh + 10), bh // 2, fill=(0, 0, 0))
    d.rounded_rectangle((bx, by, bx + bw, by + bh), bh // 2, fill=RED, outline=GOLD, width=5)
    asc, desc = f.getmetrics()
    d.text((W / 2, by + bh / 2 + 2), label, font=f, fill=(250, 236, 205), anchor="mm")
    # tagline
    t = _font(int(W * 0.036), b"Regular")
    # tagline below the captions, clear of YouTube's title and buttons
    d.text((W / 2, int(H * 0.715)), config.TAGLINE.upper(), font=t, fill=GOLD, anchor="mm")
    return bg


def _end_screen(path, size):
    """The channel's end-screen artwork: fills a landscape frame; becomes a full vertical end card for Shorts."""
    W, H = size
    src = Image.open(END_SCREEN_IMAGE).convert("RGB")
    sw, sh = src.size
    if H > W:
        _vertical_end_card(src, W, H).save(path, quality=93)
        return path
    s = max(W / sw, H / sh)
    im = src.resize((round(sw * s), round(sh * s)), Image.LANCZOS)
    l, t = (im.width - W) // 2, (im.height - H) // 2
    im.crop((l, t, l + W, t + H)).save(path, quality=93)
    return path


def gather(script, workdir, used=None, size=(1080, 1920)):
    """Returns list of local image paths (one per beat) and a credits list.
    `used` is a set of image files already used by earlier parts of a series.

    Tries hard to give every beat its own real picture: several searches per beat, then a big pool
    for the topic. Only when nothing new exists is a picture repeated (spaced far apart). Text cards
    are used only for chapter titles, never as stand-ins for missing pictures."""
    pool = _pool(script["source_title"])
    print(f"     picture pool for the topic: {len(pool)}")
    used = used if used is not None else set()
    cache = {}

    chosen = []
    for beat in script["beats"]:
        if beat.get("outro") or beat.get("intro") or beat.get("card") or beat.get("end_screen"):
            chosen.append(None)
            continue
        pick = None
        q = (beat.get("image_search") or "").strip()
        for query in (_queries(q, script["source_title"]) if q else []):
            if query not in cache:
                try:
                    cache[query] = wiki.commons_search(query, limit=10)
                except Exception as e:
                    print("  ! search failed:", query, e)
                    cache[query] = []
            pick = _best(cache[query], used)
            if pick:
                break
        if not pick:
            pick = next((x for x in pool if x["file"] not in used), None)
        if pick:
            used.add(pick["file"])
        chosen.append(pick)

    # Download. A picture that fails is swapped for another new one from the pool if possible.
    spare = [x for x in pool if x["file"] not in used]
    got, credits = {}, {}
    def fetch(c, i):
        if c["file"] in got:
            return got[c["file"]]
        ext = os.path.splitext(c["url"].split("?")[0])[1].lower() or ".jpg"
        local = f"{workdir}/img{i}{ext}"
        download(c["url"], local)
        Image.open(local).verify()
        got[c["file"]] = local
        credits[c["file"]] = c
        return local

    paths = [None] * len(chosen)
    for i, c in enumerate(chosen):
        while c is not None:
            try:
                paths[i] = fetch(c, i)
                break
            except Exception as e:
                print("  ! download failed:", c["url"], e)
                c = spare.pop(0) if spare else None

    # Beats still without a picture reuse one we have: the one shown longest ago, never the neighbour's.
    have = [p for p in paths if p]
    last_shown = {}
    for i, p in enumerate(paths):
        if p:
            last_shown[p] = i
    repeats = 0
    for i, beat in enumerate(script["beats"]):
        if beat.get("card"):
            paths[i] = title_card(beat["card_title"], f"{workdir}/chapter{i}.jpg", size, beat.get("card_sub"))
            continue
        if beat.get("end_screen"):
            paths[i] = (_end_screen(f"{workdir}/end{i}.jpg", size) if os.path.exists(END_SCREEN_IMAGE)
                        else title_card(beat.get("card_title", script["title"]), f"{workdir}/end{i}.jpg", size,
                                        beat.get("card_sub")))
            continue
        if (beat.get("outro") and size[1] > size[0] and config.SHORTS_OUTRO_ARTWORK
                and os.path.exists(END_SCREEN_IMAGE)):  # Shorts: the channel artwork under the closing line
            paths[i] = _end_screen(f"{workdir}/end{i}.jpg", size)
            continue
        if beat.get("outro") or beat.get("intro"):  # opener shares, and outro loops back to, the first picture
            if have:
                paths[i] = have[0]
                continue
        if paths[i] is None and have:
            prev = paths[i - 1] if i else None
            p = min((x for x in have if x != prev), key=lambda x: last_shown.get(x, -1), default=have[0])
            paths[i] = p
            last_shown[p] = i
            repeats += 1
        if paths[i] is None:  # truly nothing found for the whole topic
            paths[i] = title_card(script["title"], f"{workdir}/card{i}.jpg", size)
    print(f"     pictures: {len(got)} different, {repeats} beats reuse one")
    return paths, list(credits.values())


def title_card(text, path, size=(1080, 1920), subtitle=None):
    """Dark parchment-style card: chapter titles, end screens, or a stand-in when no picture is found."""
    W, H = size
    img = Image.new("RGB", (W, H), (28, 22, 16))
    d = ImageDraw.Draw(img)
    for y in range(H):
        s = int(18 * (1 - abs(y - H / 2) / (H / 2)))
        d.line([(0, y), (W, y)], fill=(40 + s, 31 + s, 22 + s))
    big = ImageFont.truetype(FONT, 78 if H > W else 88)
    small = ImageFont.truetype(FONT, 34 if H > W else 38)
    for f_ in (big, small):
        try:
            f_.set_variation_by_axes([800])  # extra-bold
        except Exception:
            pass
    words, lines, cur = text.upper().split(), [], ""
    for w in words:
        if d.textlength(cur + " " + w, font=big) > W - 220:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    line_h = 104
    y = (H * 0.32) if H > W else (H / 2 - (len(lines) - 1) * line_h / 2 + (30 if subtitle else 0))
    if subtitle:
        d.text((W / 2, y - 110), subtitle.upper(), font=small, fill=(196, 160, 96), anchor="mm")
        d.line([(W / 2 - 160, y - 72), (W / 2 + 160, y - 72)], fill=(196, 160, 96), width=3)
    for ln in lines:
        d.text((W / 2, y), ln, font=big, fill=(235, 215, 170), anchor="mm")
        y += line_h
    img.filter(ImageFilter.GaussianBlur(0.5)).save(path, quality=92)
    return path
