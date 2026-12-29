"""Turn images + narration + word timings into a video: 1080x1920 Shorts (animated captions)
or 1920x1080 long-form videos (optional captions, plus an .srt subtitle file)."""
import glob
import os
import random
import re
import subprocess

from PIL import Image, ImageFilter, ImageFont, ImageOps

import config

ROOT = os.path.join(os.path.dirname(__file__), "..")
FPS = 30
SHORT = (1080, 1920)
LONG = (1920, 1080)


def compose(src, dst, size=SHORT):
    """Frame: blurred, darkened copy as background + the full picture on top."""
    W, H = size
    k = 2 if H > W else 1.5  # work above output size so the slow zoom stays smooth
    SW, SH = int(W * k), int(H * k)
    im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
    if abs(im.width / im.height - W / H) < 0.02:  # already made for this frame (e.g. the end card): fill it
        ImageOps.fit(im, (SW, SH), Image.LANCZOS).save(dst, quality=93)
        return dst
    # background: cover-crop, blur at small size, darken
    bg = ImageOps.fit(im, (SW // 4, SH // 4), Image.LANCZOS)
    bg = bg.filter(ImageFilter.GaussianBlur(18)).point(lambda v: int(v * 0.42))
    bg = bg.resize((SW, SH), Image.BILINEAR)
    # foreground: as large as possible while leaving room for captions
    aspect = im.width / im.height
    if H > W:  # Short: leave room for captions
        max_w, max_h, cy = SW, SH * (0.80 if aspect < 0.8 else 0.62), int(SH * 0.43)
    else:      # long-form: fill most of the frame
        max_w, max_h, cy = SW * 0.94, SH * 0.94, SH // 2
    fw = int(max_w)
    fh = int(fw / aspect)
    if fh > max_h:
        fh = int(max_h)
        fw = int(fh * aspect)
    fg = im.resize((fw, fh), Image.LANCZOS)
    bg.paste(fg, ((SW - fw) // 2, max(0, cy - fh // 2)))
    bg.save(dst, quality=93)
    return dst


def _ts(t):
    t = max(0.0, t)
    return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def captions(words, path, total, size=SHORT):
    W, H = size
    long_form = W > H
    branded = not long_form and config.TOPIC == "space" and getattr(config, "OBSERVATORY_BRANDING", False)
    font_size = 62 if long_form else min(72, config.CAPTION_SIZE) if branded else config.CAPTION_SIZE
    margin_l, margin_r = (88, 158) if branded else (70, 70)
    measure = None
    if branded:
        measure = ImageFont.truetype(os.path.join(ROOT, "fonts", "Montserrat.ttf"), font_size)
        try:
            measure.set_variation_by_name("Bold")
        except (AttributeError, OSError, ValueError):
            pass
    margin_v = 70 if long_form else config.CAPTION_FROM_BOTTOM
    per_line = 6 if long_form else config.CAPTION_WORDS_PER_LINE
    clean = []
    for w in words:
        txt = re.sub(r"[{}\\]", "", w["word"]).strip()
        if txt:
            clean.append({**w, "word": txt.upper()})

    groups, cur = [], []
    for w in clean:
        # Keep a single caption line within the area clear of vertical UI and photo credits.
        if cur and measure and measure.getlength(" ".join(x["word"] for x in [*cur, w])) > W - margin_l - margin_r - 30:
            groups.append(cur)
            cur = []
        cur.append(w)
        if len(cur) >= per_line or re.search(r"[.,!?;:]$", w["word"]):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)

    hdr = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{config.CAPTION_FONT},{font_size},{config.CAPTION_COLOR},&H000000FF,&H00000000,&H96000000,-1,0,0,0,100,100,1,0,1,{5 if long_form else 7},3,2,{margin_l},{margin_r},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    for gi, g in enumerate(groups):
        nxt = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else total
        for wi, w in enumerate(g):
            start = w["start"]
            end = g[wi + 1]["start"] if wi + 1 < len(g) else min(nxt, w["end"] + 0.6)
            if end <= start:
                end = start + 0.08
            parts = [(f"{{\\c{config.CAPTION_HIGHLIGHT}}}{x['word']}{{\\c{config.CAPTION_COLOR}}}"
                      if j == wi else x["word"]) for j, x in enumerate(g)]
            pop = "{\\fscx108\\fscy108\\t(0,90,\\fscx100\\fscy100)}" if wi == 0 and not branded else ""
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,{pop}{' '.join(parts)}")
    with open(path, "w", encoding="utf-8") as f:
        f.write(hdr + "\n".join(lines) + "\n")
    return path


def _srt_ts(t):
    ms = int(round(max(0.0, t) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def srt(words, path, max_chars=42):
    """Subtitle file for uploading to YouTube (Studio -> Subtitles -> Upload file)."""
    cues, cur = [], []
    for w in words:
        cur.append(w)
        text = " ".join(x["word"] for x in cur)
        if len(text) >= max_chars * 2 - 10 or re.search(r"[.!?]$", w["word"]):
            cues.append(cur)
            cur = []
    if cur:
        cues.append(cur)
    out = []
    for i, c in enumerate(cues, 1):
        words_ = [x["word"] for x in c]
        line, lines = "", []
        for w in words_:
            if len(line) + len(w) + 1 > max_chars and line:
                lines.append(line)
                line = w
            else:
                line = (line + " " + w).strip()
        lines.append(line)
        out.append(f"{i}\n{_srt_ts(c[0]['start'])} --> {_srt_ts(c[-1]['end'] + 0.2)}\n" + "\n".join(lines[:2]) + "\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    return path


def _audio_len(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


AUDIO_EXT = (".mp3", ".m4a", ".wav", ".ogg", ".oga", ".flac", ".aac", ".opus")


def local_music():
    """Every audio file under /music (any letter case, subfolders included)."""
    out = []
    for dirpath, _, files in os.walk(os.path.join(ROOT, "music")):
        out += [os.path.join(dirpath, f) for f in files if f.lower().endswith(AUDIO_EXT)]
    return sorted(out)


def commons_music(workdir, total):
    """Fallback when /music is empty: public-domain classical recordings from Wikimedia Commons."""
    from . import wiki
    from .http import download
    queries = list(config.MUSIC_FALLBACK_QUERIES)
    random.shuffle(queries)
    got, length = [], 0.0
    for q in queries:
        try:
            found = wiki.commons_music(q)
        except Exception as e:
            print("  ! music search failed:", q, e)
            continue
        random.shuffle(found)
        for t in found[:2]:
            src = os.path.join(workdir, f"music_src{len(got)}" + os.path.splitext(t["url"])[1])
            mp3 = os.path.join(workdir, f"music_fallback{len(got)}.mp3")
            try:
                download(t["url"], src)
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-vn", "-ac", "2",
                                "-b:a", "160k", mp3], check=True)
            except Exception as e:
                print("  ! music download failed:", t["file"], e)
                continue
            got.append(mp3)
            length += t["seconds"]
            print(f"     music (public domain, Wikimedia Commons): {t['file']}")
        if length >= total + 5 and got:
            break
    return got


def music_bed(total, workdir, source="auto"):
    """Background music long enough for the video: random tracks joined with 4-second crossfades, so a long
    video doesn't loop one tune over and over.
    source: "auto" = /music (or public-domain recordings if it's empty), "public_domain" = only public-domain /
    CC0 recordings from Wikimedia Commons, "none" = no music."""
    if source == "none":
        print("     music: none here (MUSIC_OUTSIDE_YOUTUBE)")
        return None
    tracks = local_music() if source == "auto" else []
    if tracks:
        print(f"     music: {len(tracks)} track(s) in the music folder")
    elif config.MUSIC_FALLBACK_COMMONS or source == "public_domain":
        tracks = commons_music(workdir, total)
    if not tracks:
        print("  ! NO MUSIC: no tracks in the music folder and none could be fetched; video has voice only")
        return None
    random.shuffle(tracks)
    picked, length = [], 0.0
    while length < total + 2 and len(picked) < 12:
        t = tracks[len(picked) % len(tracks)]
        d = _audio_len(t)
        if d < 8:
            if len(picked) >= len(tracks):
                break
            picked.append(None)  # unreadable: skip but count it
            continue
        picked.append(t)
        length += d - (4 if len(picked) > 1 else 0)
    picked = [t for t in picked if t]
    if not picked:
        return None
    out = os.path.join(workdir, "music_bed.m4a")
    # Every bed is set to the same perceived loudness (EBU R128), whatever the track's own level.
    norm = f"loudnorm=I={config.MUSIC_LOUDNESS}:TP=-3:LRA=11,aresample=44100"
    if len(picked) == 1:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", picked[0], "-vn", "-af", norm,
                        "-ac", "2", "-c:a", "aac", "-b:a", "160k", out], check=True)
        return out
    ins, chain, last = [], [], "[0:a]"
    for t in picked:
        ins += ["-i", os.path.abspath(t)]
    for j in range(1, len(picked)):
        lab = f"[x{j}]"
        chain.append(f"{last}[{j}:a]acrossfade=d=4:c1=tri:c2=tri{lab}")
        last = lab
    chain.append(f"{last}{norm}[bed]")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *ins, "-filter_complex", ";".join(chain),
                    "-map", "[bed]", "-vn", "-ac", "2", "-c:a", "aac", "-b:a", "160k", out], check=True)
    return out


def render(image_paths, durations, words, narration, workdir, out_path, size=SHORT, burn_captions=True, overlays=None,
           music="auto"):
    """overlays: optional list (one per picture) of transparent PNGs laid over that picture without zooming."""
    W, H = size
    total = sum(durations)
    frames = []
    for i, p in enumerate(image_paths):
        frames.append(compose(p, f"{workdir}/frame{i}.jpg", size))
    if burn_captions:
        captions(words, f"{workdir}/captions.ass", total, size)

    # frame counts that add up exactly to the audio length
    counts, acc, done = [], 0.0, 0
    for d in durations:
        acc += d
        n = round(acc * FPS) - done
        counts.append(max(1, n))
        done += n

    inputs, filt = [], []
    z = config.ZOOM_AMOUNT
    for i, (f, n) in enumerate(zip(frames, counts)):
        inputs += ["-i", os.path.basename(f)]
        branded = (config.TOPIC == "space" and getattr(config, "OBSERVATORY_BRANDING", False)
                   and os.path.basename(image_paths[i]).startswith(("brand_", "end.")))
        zexpr = "1" if branded else (f"1+{z}*on/{n}" if i % 2 == 0 else f"{1 + z}-{z}*on/{n}")
        filt.append(f"[{i}:v]zoompan=z='{zexpr}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2'"
                    f":d={n}:s={W}x{H}:fps={FPS},setsar=1[v{i}]")
    k = len(frames)
    nxt = k
    for i, ov in enumerate(overlays or []):
        if ov and i < k:
            inputs += ["-i", os.path.relpath(ov, workdir)]
            filt.append(f"[v{i}][{nxt}:v]overlay=0:0:format=auto,format=yuv420p[o{i}]")
            nxt += 1
    labels = [f"[o{i}]" if overlays and i < len(overlays) and overlays[i] else f"[v{i}]" for i in range(k)]
    fontsdir = os.path.relpath(os.path.join(ROOT, "fonts"), workdir).replace("\\", "/")
    subs = f"ass=captions.ass:fontsdir={fontsdir}," if burn_captions else ""
    filt.append("".join(labels) + f"concat=n={k}:v=1:a=0,{subs}format=yuv420p[vout]")

    inputs += ["-i", os.path.basename(narration)]
    k = nxt  # audio inputs come after the pictures and overlays
    bed = music_bed(total, workdir, music)
    if bed:
        inputs += ["-stream_loop", "-1", "-i", os.path.basename(bed)]
        fade = f"afade=t=out:st={max(0, total - 1.5):.2f}:d=1.5"
        if config.MUSIC_DUCKING:  # music dips while the narrator speaks, rises again in pauses
            filt.append(f"[{k}:a]asplit=2[vo][vsc];"
                        f"[{k + 1}:a]aformat=channel_layouts=mono,{fade}[mraw];"
                        f"[vsc]aformat=channel_layouts=mono[sc];"
                        f"[mraw][sc]sidechaincompress=threshold=0.02:ratio=5:attack=40:release=450:makeup=1[m];"
                        f"[vo][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]")
        else:
            filt.append(f"[{k + 1}:a]aformat=channel_layouts=mono,{fade}[m];"
                        f"[{k}:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]")
    else:
        filt.append(f"[{k}:a]anull[aout]")

    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt),
           "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.3f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", os.path.abspath(out_path)]
    subprocess.run(cmd, check=True, cwd=workdir)
    return out_path
