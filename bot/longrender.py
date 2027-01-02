"""
Pictures and rendering for long sleep videos (1.5-3 hours), built to be fast on GitHub's small machines:
- every picture gets a warm, dim candle-light grade ONCE, as a still image
- each picture is encoded as its own still clip with a soft fade in and out (a dissolve through
  darkness), then all clips are joined without re-encoding
- the sound is mixed once: narration + quiet music + soft generated rain, faded out at the end
"""
import math
import os
import random
import re
import subprocess
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import config
from . import ambience, images, picsources, render, wiki
from .http import download

W, H = 1920, 1080
FONTS = os.path.join(os.path.dirname(__file__), "..", "fonts")


# ---------------------------------------------------------------- pictures
BOOST = re.compile(config.P["image_boost"], re.I)
SPACE = config.TOPIC == "space"
# Never use AI-made pictures.
AI_MADE = re.compile(r"\bai[- ]generated|generated (by|with|using) (an? )?(ai|artificial)|midjourney|stable ?diffusion|"
                     r"dall[- ·]?e|generative ai|\bai art\b|text-to-image|ai-assisted image", re.I)
AGENCY = re.compile(r"\bnasa\b|\besa\b|\beso\b|hubble|webb|jwst|\bjpl\b|stsci|chandra|spitzer|cassini|voyager|juno|"
                    r"new horizons|noirlab|jaxa|\bcsa\b|apollo|curiosity|perseverance|hirise|rosetta|messenger|"
                    r"\bsdo\b|soho|gaia|planck|alma\b|event horizon telescope|kepler|osiris|hayabusa|\blro\b", re.I)
ILLUSTRATION = re.compile(r"artist'?s?(’s)? (impression|concept|rendering|illustration|view)|illustration|"
                          r"impression\b|\brender(ing|ed)?\b|concept art|\bcgi\b|simulat", re.I)
MISSIONS = [
    (r"james webb|jwst|\bwebb\b", "James Webb Space Telescope"), (r"hubble|\bhst\b|stsci", "Hubble Space Telescope"),
    (r"chandra", "Chandra X-ray Observatory"), (r"spitzer", "Spitzer Space Telescope"), (r"cassini", "Cassini"),
    (r"voyager[ _-]?1", "Voyager 1"), (r"voyager[ _-]?2", "Voyager 2"), (r"voyager", "Voyager"),
    (r"junocam|\bjuno\b", "Juno"), (r"new horizons", "New Horizons"), (r"galileo (orbiter|spacecraft|probe)|galileo ssi", "Galileo"),
    (r"\bapollo[ _]?\d+", None), (r"lunar reconnaissance|\blro\b", "Lunar Reconnaissance Orbiter"),
    (r"curiosity", "Curiosity rover"), (r"perseverance", "Perseverance rover"),
    (r"hirise|mars reconnaissance", "Mars Reconnaissance Orbiter"), (r"mars express", "Mars Express"),
    (r"\bviking\b", "Viking"), (r"rosetta", "Rosetta"), (r"messenger", "MESSENGER"),
    (r"solar dynamics|\bsdo\b", "Solar Dynamics Observatory"), (r"\bsoho\b", "SOHO"),
    (r"parker solar", "Parker Solar Probe"), (r"\bgaia\b", "Gaia"), (r"\bplanck\b", "Planck"), (r"\balma\b", "ALMA"),
    (r"event horizon telescope|\beht\b", "Event Horizon Telescope"), (r"\bvlt\b|very large telescope", "ESO Very Large Telescope"),
    (r"\beso\b", "ESO"), (r"kepler", "Kepler"), (r"\btess\b", "TESS"), (r"osiris", "OSIRIS-REx"), (r"hayabusa", "Hayabusa2"),
    (r"international space station|\biss\b|expedition \d+", "International Space Station"),
    (r"noirlab|kitt peak|cerro tololo|gemini observatory", "NOIRLab"), (r"\besa\b", "ESA"), (r"\bjpl\b", "NASA/JPL"),
    (r"\bnasa\b", "NASA"),
]


def _text(x):
    return " ".join(str(x.get(k, "")) for k in ("file", "name", "desc", "credit", "artist", "categories"))


def _score(x):
    """Prefer pictures that fit the topic's look: for space, real images from space agencies first."""
    t = _text(x)
    if SPACE:
        return 2 * bool(BOOST.search(t)) + 3 * bool(AGENCY.search(t)) - bool(ILLUSTRATION.search(t))
    return 2 * bool(BOOST.search(x["file"])) + images._score(x)


def _real(x):
    return images._usable(x) and not AI_MADE.search(_text(x))


def _clean_name(x):
    name = (x.get("name") or "").strip()
    if not name and x.get("source"):  # museum/archive results: "The Met: Title (Print) #123" -> "Title"
        name = re.sub(r"\s*(\([^)]*\))?\s*#\S*$", "", re.sub(r"^[^:]{2,40}:\s*", "", x["file"]))
    if not name or len(name) > 70 or re.search(r"\.(jpe?g|png|tiff?)$|^(pia|potw|heic|eso|opo|stsci)[\d_-]", name, re.I):
        name = re.sub(r"^File:", "", x["file"])
        name = os.path.splitext(name)[0]
    name = re.sub(r"[_]+", " ", name)
    name = re.sub(r"\b(PIA\d+|heic\d+\w*|potw\w+|eso\d+\w*|opo\d+\w*|weic\d+\w*|STScI[-\w]*|\d{5,}|"
                  r"\d{4}-\d{2}-\d{2}|(full|high|hi|low)[ -]?res(olution)?|cropped|crop|edit(ed)?|jpe?g|png|tiff?|"
                  r"original|version \d+|v\d+|denoised|processed|enhanced|HST|WFC3[-\w]*|UVIS|ACS|NIRCam|MIRI|"
                  r"JunoCam|HiRISE|LROC|NAC|WAC)\b", " ", name, flags=re.I)
    name = re.sub(r"[()\[\]]", " ", name)
    name = re.sub(r"\s*[-–]\s*$|^\s*[-–]\s*", "", re.sub(r"\s+", " ", name)).strip(" -_,.")
    return name if len(name) >= 3 else ""


def caption(x):
    """'Saturn's rings · Cassini' or 'A young star (artist's illustration) · NASA/JPL'."""
    t = _text(x)
    name = _clean_name(x)
    source = ""
    for pat, label in MISSIONS:
        m = re.search(pat, t, re.I)
        if m:
            source = label or m.group(0).replace("_", " ").title()
            break
    if not source:
        a = (x.get("artist") or "").strip()
        source = a if 0 < len(a) <= 32 and a.lower() != "unknown" else ""
    name = name[:56].rsplit(" ", 1)[0] if len(name) > 56 else name
    if name and ILLUSTRATION.search(t) and not re.search(r"illustration|impression|artist", name, re.I):
        name += " (artist's illustration)"
    return " · ".join(p for p in (name, source) if p)


def grade(src, dst, label=None):
    """Fit to 1920x1080 and give it the channel's look. With PICTURE_CAPTIONS, also writes a labelled copy:
    returns (labelled_or_plain_path, plain_path)."""
    im = Image.open(src).convert("RGB")
    sw, sh = im.size
    ratio = sw / sh
    if 1.25 <= ratio <= 2.4:  # landscape-ish: crop to fill
        s = max(W / sw, H / sh)
        im = im.resize((math.ceil(sw * s), math.ceil(sh * s)), Image.LANCZOS)
        l, t = (im.width - W) // 2, (im.height - H) // 2
        canvas = im.crop((l, t, l + W, t + H))
    else:  # portraits and tall pages: whole picture over a dark, soft copy of itself
        s = max(W / sw, H / sh)
        bg = im.resize((math.ceil(sw * s / 8), math.ceil(sh * s / 8))).filter(ImageFilter.GaussianBlur(6))
        bg = bg.resize((math.ceil(sw * s), math.ceil(sh * s)), Image.BILINEAR)
        l, t = (bg.width - W) // 2, (bg.height - H) // 2
        canvas = Image.eval(bg.crop((l, t, l + W, t + H)), lambda v: int(v * 0.35))
        s = min(W * 0.92 / sw, H * 0.94 / sh)
        fg = im.resize((round(sw * s), round(sh * s)), Image.LANCZOS)
        canvas.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    a = np.asarray(canvas).astype(np.float32)
    a *= np.array(config.P["tint"], dtype=np.float32) * config.BRIGHTNESS
    a *= _vignette()[..., None]
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    plain = dst.replace(".jpg", "_plain.jpg")
    im.save(plain, quality=90)
    if not (config.PICTURE_CAPTIONS and label):
        return plain, plain
    d = ImageDraw.Draw(im, "RGBA")
    f = ImageFont.truetype(os.path.join(FONTS, "Montserrat.ttf"), 26)
    x0, y0 = 52, H - 66
    for dx, dy in ((2, 2), (1, 1)):
        d.text((x0 + dx, y0 + dy), label, font=f, fill=(0, 0, 0, 150))
    d.text((x0, y0), label, font=f, fill=(*config.P["accent"], 185))
    im.save(dst, quality=90)
    return dst, plain


_vig = {}


def _vignette():
    if "v" not in _vig:
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        d = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
        _vig["v"] = np.clip(1.15 - 0.55 * d ** 1.6, 0.25, 1.0)
    return _vig["v"]


def plain(path):
    """The unlabelled copy of a graded picture (for the vertical clips)."""
    p = path.replace(".jpg", "_plain.jpg") if not path.endswith("_plain.jpg") else path
    return p if os.path.exists(p) else path


def starfield(path, seed=None):
    """A calm, near-black sky with faint stars: what the screen fades to after DIM_AFTER_MINUTES."""
    r = np.random.default_rng(seed)
    a = np.zeros((H, W, 3), np.float32)
    a[:] = (5, 6, 11)
    n = 700
    ys, xs = r.integers(1, H - 1, n), r.integers(1, W - 1, n)
    b = np.clip(r.gamma(1.6, 34, n), 25, 210)
    tint = r.choice([(1.0, 1.0, 1.0), (0.85, 0.92, 1.0), (1.0, 0.92, 0.8)], n)
    a[ys, xs] = b[:, None] * tint
    big = b > 90  # the brighter stars get a little more size, so they survive video compression
    for dy, dx in ((0, 1), (1, 0), (1, 1)):
        a[ys[big] + dy, xs[big] + dx] = b[big, None] * tint[big] * 0.7
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
    a = np.asarray(im).astype(np.float32) * 1.5 * _vignette()[..., None]
    Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).save(path, quality=92)
    return path


def blend(img, star, k, out):
    """k = 0: the picture; k = 1: the starfield."""
    a = np.asarray(Image.open(img).convert("RGB")).astype(np.float32)
    b = np.asarray(Image.open(star).convert("RGB")).astype(np.float32)
    Image.fromarray(np.clip(a * (1 - k) + b * k, 0, 255).astype(np.uint8)).save(out, quality=90)
    return out


# ---------------------------------------------------------------- more sources and stand-ins
# Wikimedia Commons first. If it has too few pictures for a segment, NASA's image library, museums and archives
# are searched too (picsources.py; a result must match its search). If the segment is still short, it gets
# stand-ins: real pictures of the same KIND of thing (any spiral galaxy for a segment about one with no good
# picture), captioned "an example of a spiral galaxy" so nobody takes it for the object itself.
STOP = set("""a an and the of in on at to for from with by or as is are was were this that its into over under
about near between view image images picture photo photograph photos nasa esa eso""".split())
GENERIC = set("""space star stars sky night galaxy galaxies planet planets moon moons sun solar light dark deep
cosmic universe cloud clouds dust gas field region surface image telescope old ancient historic history century
great large small big new first red blue white black""".split())
_budget = {}


def _norm(t):
    return " " + re.sub(r"[^a-z0-9]+", " ", str(t).lower()) + " "


def _words(q):
    return [w for w in _norm(q).split() if w not in STOP and len(w) > 1]


def _stem_hit(w, text):
    w = w[:-1] if len(w) > 4 and w.endswith("s") else w
    forms = [w, w + "s", w + "es"] + ([w[:-1] + "ies"] if w.endswith("y") else [])
    return any(f" {f} " in text for f in forms)


def matches(x, q):
    """A picture from a museum/archive search counts only if it really matches the search: all its distinctive
    words, or one distinctive word plus another word of the search ("crab nebula": both words)."""
    text = _norm(_text(x))
    words = _words(q)
    special = [w for w in words if w not in GENERIC]  # names and catalogue numbers ("ngc", "1300")
    if not special:
        return bool(words) and all(_stem_hit(w, text) for w in words)
    others = [w for w in words if w not in special]
    return all(_stem_hit(w, text) for w in special) and (not others or any(_stem_hit(w, text) for w in others))


def shows(x, thing):
    """Stand-ins: EVERY word of the thing must be in the picture's details ("spiral galaxy", not "spiral staircase")."""
    text = _norm(_text(x))
    words = _words(thing)
    return bool(words) and all(_stem_hit(w, text) for w in words)


def _extra(q):
    if not config.EXTRA_PICTURE_SOURCES:
        return []
    if "until" not in _budget:
        _budget["until"] = time.time() + 60 * config.EXTRA_PICTURE_MINUTES
        print(f"     extra picture sources: {', '.join(picsources.active()) or 'none'}")
    if time.time() > _budget["until"]:
        return []
    return picsources.search(q, _budget["until"])


def _article(thing):
    return ("an " if thing[:1].lower() in "aeiou" else "a ") + thing


def _stand_ins(seg, have, used_global, used_video):
    """Stand-in pictures for a segment: the generic kinds of thing the writer named for it."""
    era = seg["result"].get("generic_era")
    try:
        era = (int(era[0]), int(era[1])) if era else None
    except (TypeError, ValueError, IndexError):
        era = None
    out = []
    for thing in (seg["result"].get("generic_images") or [])[:4]:
        thing = str(thing).strip()
        if not thing:
            continue
        found = []
        try:
            found += wiki.commons_search(f"{thing} {config.P['image_suffix']}", limit=10)
            found += wiki.commons_search(thing, limit=10)
        except Exception as e:
            print("  ! stand-in search failed:", thing, e)
        if len([x for x in found if shows(x, thing)]) < 3:
            found += _extra(thing)
        for x in sorted(found, key=_score, reverse=True):
            if x["file"] in have or x["file"] in used_global or x["file"] in used_video or not _real(x):
                continue
            if not shows(x, thing) or picsources.era_fit(x, era) is False:
                continue
            have.add(x["file"])
            out.append(dict(x, illustrative=thing))
    return out


def segment_pictures(seg, n, workdir, tag, used_global, used_video, theme):
    """Up to n graded pictures for one segment, none used in any earlier video."""
    cands, seen = [], set()
    for q in list(seg["result"].get("image_queries") or [])[:6] + [f"{seg['wiki']} {config.P['image_suffix']}", seg["wiki"]]:
        try:
            res = wiki.commons_search(q, limit=10)
        except Exception as e:
            print("  ! picture search failed:", q, e)
            continue
        for x in sorted(res[:8], key=_score, reverse=True):
            if x["file"] not in seen:
                seen.add(x["file"])
                cands.append(x)
    try:
        for x in images._pool(seg["wiki"]):
            if x["file"] not in seen:
                seen.add(x["file"])
                cands.append(x)
    except Exception as e:
        print("  ! picture pool failed:", e)
    fresh = lambda xs: [x for x in xs if _real(x) and x["file"] not in used_global and x["file"] not in used_video]
    cands = fresh(cands)
    # Too few on Commons? NASA, museums and archives too (each result must match its search).
    if len(cands) < 2 * n:
        queries = list(seg["result"].get("image_queries") or [])[:3] + [seg["wiki"]]
        for q in dict.fromkeys(queries):
            for x in _extra(q):
                if x["file"] not in seen and matches(x, q):
                    seen.add(x["file"])
                    cands.append(x)
        cands = fresh(cands)
    if SPACE:  # real images from space agencies and observatories first
        cands.sort(key=lambda x: -3 * bool(AGENCY.search(_text(x))) - bool(BOOST.search(_text(x))) + bool(ILLUSTRATION.search(_text(x))))
    # Still short? Stand-ins: real pictures of the same kind of thing, captioned as examples.
    if len(cands) < n + 3 and config.STAND_IN_PICTURES:
        extra = _stand_ins(seg, seen, used_global, used_video)
        if extra:
            print(f"     segment '{seg['wiki']}': {len(extra)} stand-in pictures ({', '.join(dict.fromkeys(x['illustrative'] for x in extra))})")
        cands += extra
    paths, credits = [], []
    for x in cands:
        if len(paths) >= n:
            break
        ext = os.path.splitext(x["url"].split("?")[0])[1].lower() or ".jpg"
        raw = f"{workdir}/{tag}_{len(paths)}_raw{ext}"
        try:
            download(x["url"], raw)
            with Image.open(raw) as im:
                im.verify()
            with Image.open(raw) as im:
                if im.width < 450 or im.height < 350:
                    raise ValueError(f"too small ({im.width}x{im.height})")
            x["caption"] = caption(x)
            if x.get("illustrative"):
                x["caption"] = f"{x['caption'][:60]} · an example of {_article(x['illustrative'])}".lstrip(" ·")
            paths.append(grade(raw, f"{workdir}/{tag}_{len(paths)}.jpg", x["caption"])[0])
            if len(paths) == 1:
                os.replace(raw, f"{workdir}/{tag}_original{ext}")  # ungraded, for the thumbnail
            else:
                os.remove(raw)
        except Exception as e:
            print("  ! picture failed:", x["file"], e)
            continue
        used_video.add(x["file"])
        credits.append(x)
    return paths, credits


def title_frame(base, title, path, sub=None):
    """The opening picture with the video's title softly over it."""
    im = Image.open(base).convert("RGB")
    im = Image.eval(im, lambda v: int(v * 0.6))
    d = ImageDraw.Draw(im)
    size = 92
    while size > 40:
        f = ImageFont.truetype(os.path.join(FONTS, "Cinzel.ttf"), size)
        if d.textlength(title, font=f) <= W * 0.84:
            break
        size -= 4
    tw = d.textlength(title, font=f)
    d.text(((W - tw) / 2, H * 0.42), title, font=f, fill=config.P['text'])
    if sub:
        fs = ImageFont.truetype(os.path.join(FONTS, "Cinzel.ttf"), 34)
        sw = d.textlength(sub, font=fs)
        d.text(((W - sw) / 2, H * 0.42 + size + 28), sub, font=fs, fill=config.P['accent'])
    im.save(path, quality=92)
    return path


# ---------------------------------------------------------------- video
def _still_clip(img, frames, out, fade_in, fade_out, zoom=False):
    dur = frames / config.FPS
    vf = []
    if zoom:
        vf.append(f"zoompan=z='1+0.05*on/{frames}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d={frames}:s={W}x{H}:fps={config.FPS}")
    if fade_in:
        vf.append(f"fade=t=in:st=0:d={fade_in:.2f}")
    if fade_out:
        vf.append(f"fade=t=out:st={max(0, dur - fade_out):.2f}:d={fade_out:.2f}")
    vf.append("format=yuv420p")
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    cmd += ["-i", img] if zoom else ["-loop", "1", "-framerate", str(config.FPS), "-i", img]
    cmd += ["-vf", ",".join(vf), "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast",
            "-tune", "stillimage", "-crf", str(config.VIDEO_CRF), "-maxrate", config.VIDEO_MAXRATE,
            "-bufsize", "2400k", "-g", str(config.FPS * 10), "-r", str(config.FPS), "-an", out]
    subprocess.run(cmd, check=True)


def render_video(timeline, total, workdir, out_video, star=None):
    """timeline: list of (image_path, seconds). Builds a silent video exactly `total` seconds long.
    A run of starfield entries (image == star) becomes one long still stretch: one 60-second clip is encoded
    and repeated without re-encoding, so the dimmed part of a long video costs almost nothing to render."""
    half = config.DISSOLVE_SECONDS / 2
    groups = []  # merge consecutive starfield entries
    for img, secs in timeline:
        if star and img == star and groups and groups[-1][0] == star:
            groups[-1] = (star, groups[-1][1] + secs)
        else:
            groups.append((img, secs))
    clips, done, acc = [], 0, 0.0
    base = {}
    for i, (img, secs) in enumerate(groups):
        acc += secs
        frames = max(1, round(acc * config.FPS) - done)
        done += frames
        first, last = i == 0, i == len(groups) - 1
        fi = 3.0 if first else half
        fo = config.OUTRO_FADE_SECONDS if last else half
        fo = min(fo, frames / config.FPS * 0.9)
        fi = min(fi, frames / config.FPS * 0.4)
        if star and img == star and frames > 3 * 60 * config.FPS:
            clips += _star_stretch(img, frames, fi, fo, workdir, i, base)
        else:
            out = f"{workdir}/clip{i:04d}.mp4"
            _still_clip(img, frames, out, fi, fo, zoom=config.KEN_BURNS)
            clips.append(out)
        if i % 25 == 0:
            print(f"       video: {i + 1}/{len(groups)} pictures encoded")
    lst = f"{workdir}/clips.txt"
    with open(lst, "w") as f:
        f.writelines(f"file '{os.path.basename(c)}'\n" for c in clips)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", "clips.txt",
                    "-c", "copy", os.path.abspath(out_video)], check=True, cwd=workdir)
    for c in set(clips):
        os.remove(f"{workdir}/{os.path.basename(c)}")
    return out_video


def _star_stretch(img, frames, fade_in, fade_out, workdir, i, base):
    """A long starfield stretch: fade-in clip, repeats of one 60-second clip, remainder (with any fade-out)."""
    unit = 60 * config.FPS
    head, tail = unit, unit + frames % unit
    reps = (frames - head - tail) // unit
    out = []
    p = f"{workdir}/star{i:04d}_in.mp4"
    _still_clip(img, head, p, fade_in, 0)
    out.append(p)
    if reps > 0:
        if "unit" not in base:
            base["unit"] = f"{workdir}/star_unit.mp4"
            _still_clip(img, unit, base["unit"], 0, 0)
        out += [base["unit"]] * reps
    p = f"{workdir}/star{i:04d}_out.mp4"
    _still_clip(img, tail, p, 0, fade_out)
    out.append(p)
    return out


def mix_audio(narration, total, workdir, out_audio, music="auto"):
    """Narration + quiet music bed + the soft background layer (space hum or rain), all faded out at the end.
    Returns (path, credit line or "")."""
    inputs = ["-i", narration]
    mix = [f"[0:a]aresample=44100,loudnorm=I={config.VOICE_LOUDNESS}:TP=-2:LRA=9,"
           "aresample=44100,aformat=channel_layouts=stereo[v]"]
    labels = ["[v]"]
    bed = render.music_bed(total, workdir, music)
    k = 1
    if bed:
        inputs += ["-stream_loop", "-1", "-i", bed]
        mix.append(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{total:.2f}[m]")
        labels.append("[m]")
        k += 1
    credit, kind = "", config.AMBIENCE
    if kind == "space_hum":
        hum, src = ambience.space_hum(workdir)
        if hum:
            inputs += ["-stream_loop", "-1", "-i", hum]
            mix.append(f"[{k}:a]aresample=44100,aformat=channel_layouts=stereo,atrim=0:{total:.2f}[r]")
            labels.append("[r]")
            credit = ambience.credit(src)
        else:
            print("  ! no space hum available tonight: using soft rain instead")
            kind = "rain"
    if kind == "rain":
        seed = random.randint(1, 10 ** 6)  # a fresh rain recording for every video
        gain = 10 ** ((config.AMBIENCE_LOUDNESS + 27.5) / 20)  # this filtered noise measures -27.5 LUFS before gain
        inputs += ["-f", "lavfi", "-i", f"anoisesrc=color=brown:amplitude=0.3:seed={seed}:duration={total:.2f}:sample_rate=44100"]
        mix.append(f"[{k}:a]highpass=f=70,lowpass=f=1400,volume={gain:.4f},aformat=channel_layouts=stereo[r]")
        labels.append("[r]")
    fade = config.OUTRO_FADE_SECONDS
    mix.append("".join(labels) + f"amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,"
               f"afade=t=in:st=0:d=3,afade=t=out:st={max(0, total - fade):.2f}:d={fade:.2f}[out]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(mix),
                    "-map", "[out]", "-t", f"{total:.2f}", "-c:a", "aac", "-b:a", "128k", out_audio], check=True)
    return out_audio, credit


def podcast_mp3(audio, chapters, title, out):
    """An MP3 of the whole episode with chapter markers (ID3 chapters, read by Apple Podcasts and most apps).
    chapters: [(seconds, name)]."""
    total = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                  "default=nw=1:nk=1", audio], capture_output=True, text=True).stdout)
    meta = os.path.join(os.path.dirname(out), "chapters.ffmeta")
    esc = lambda t: re.sub(r"([=;#\\\n])", r"\\\1", t)  # noqa: E731
    with open(meta, "w", encoding="utf-8") as f:
        f.write(f";FFMETADATA1\ntitle={esc(title)}\nartist={esc(config.CHANNEL_NAME)}\nalbum={esc(config.CHANNEL_NAME)}\n"
                "genre=Podcast\n")
        for n, (t, name) in enumerate(chapters):
            end = chapters[n + 1][0] if n + 1 < len(chapters) else total
            f.write(f"[CHAPTER]\nTIMEBASE=1/1000\nSTART={int(t * 1000)}\nEND={int(end * 1000)}\ntitle={esc(name)}\n")
    from . import brand
    inputs = ["-i", audio, "-i", meta]
    maps = ["-map", "0:a", "-map_metadata", "1", "-map_chapters", "1"]
    cover = brand.ASSETS / "podcast_cover.jpg"
    if brand.enabled() and getattr(config, "BRAND_PODCAST_ART", True) and cover.is_file():
        inputs += ["-i", str(cover)]
        maps += ["-map", "2:v:0", "-c:v", "copy", "-disposition:v:0", "attached_pic",
                 "-metadata:s:v", "title=Lights Out Observatory", "-metadata:s:v", "comment=Cover (front)"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, *maps,
                    "-c:a", "libmp3lame", "-b:a", config.PODCAST_BITRATE, "-ac", "2",
                    "-id3v2_version", "3", "-write_id3v1", "1", out], check=True)
    return out


def mux(video, audio, out):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", audio, "-c", "copy",
                    "-shortest", "-movflags", "+faststart", out], check=True)
    return out
