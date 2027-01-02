"""
Make one calm documentary for sleep (1.5-3 hours): usually the next stop of a series (series.py), with
its thumbnail, title, description, subtitles, podcast MP3, pinned sources comment, ad-break list and
3 one-minute clips, and send them to Telegram.

Runs every night. On start nights (config.VIDEO_DAYS) it begins a new video; every other night it
only resumes one that was paused (AI down or out of time). Progress is saved after every step.

    python main_sleep.py             # normal nightly run
    python main_sleep.py --start     # start a new video now, whatever the day
    python main_sleep.py --no-send   # make everything but send nothing
"""
import argparse
import datetime as dt
import glob
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import config  # noqa: E402
from bot import brand, clock, deliver, images, llm, longrender, pronounce, render, runlog, sleep, thumbnail, voice  # noqa: E402
import series as series_defs  # noqa: E402

DATA = os.path.join(ROOT, "data")
USED = os.path.join(DATA, "used_topics.json")
SKIPPED = os.path.join(DATA, "skipped_topics.json")
USED_IMAGES = os.path.join(DATA, "used_images.json")
PROGRESS = os.path.join(DATA, "doc_progress.json")
SERIES_FILE = os.path.join(DATA, "series_progress.json")
JOB = "sleep-video"


# ---------------------------------------------------------------- small helpers
def load_env():
    p = os.path.join(ROOT, ".env")
    if os.path.exists(p):
        for line in open(p):
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"'))


def read_json(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        if os.path.exists(path):  # damaged: rescue what we can
            text = open(path, encoding="utf-8", errors="replace").read()
            if isinstance(default, list):
                return [{"title": t} for t in dict.fromkeys(re.findall(r'"title":\s*"((?:[^"\\]|\\.)*)"', text))]
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)  # a brand-new repo may not have the data folder yet
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def eastern_now():
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo("America/New_York"))
    except Exception:
        return dt.datetime.utcnow() - dt.timedelta(hours=5)


def gh_output(**kv):
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            for k, v in kv.items():
                f.write(f"{k}={str(v).replace(chr(10), ' ')}\n")


def hms(t):
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50]


def record_skipped(skipped, send):
    if not skipped:
        return
    log = read_json(SKIPPED, [])
    stamp = dt.date.today().isoformat()
    log += [{**t, "date": stamp} for t in skipped]
    write_json(SKIPPED, log)
    if send:
        deliver.telegram_text("🗂 THEMES THAT DIDN'T MAKE THE CUT\n\n" + "\n\n".join(
            f"• {t['title']}: {t['reason']}\n  " + "\n  ".join(t.get("details", [])[:6]) for t in skipped))


def active_rejections():
    cutoff = (dt.date.today() - dt.timedelta(days=config.REJECT_RETRY_DAYS)).isoformat()
    return [t["title"] for t in read_json(SKIPPED, []) if str(t.get("date", ""))[:10] >= cutoff]


# ---------------------------------------------------------------- series
def _series_state():
    d = read_json(SERIES_FILE, {})
    return d if isinstance(d, dict) else {}


def series_context():
    """The next stop to make, or None for stand-alone episodes. Follows config.SERIES; when a series is
    finished, moves on to the next one in SERIES_ORDER (if NEXT_SERIES_AUTOMATICALLY)."""
    if not config.SERIES:
        return None
    d = _series_state()
    if d.get("chosen") != config.SERIES:  # you changed SERIES in config.py: jump to it
        d["chosen"] = d["current"] = config.SERIES
    name = d.get("current") or config.SERIES
    for _ in range(len(series_defs.SERIES) + 1):
        if name not in series_defs.SERIES:
            print(f"! Series '{name}' is not in series.py: making a stand-alone episode instead.")
            return None
        prog = d.setdefault("series", {}).setdefault(name, {"next": 0, "made": [], "skipped": []})
        stops = series_defs.SERIES[name]["stops"]
        if prog["next"] < len(stops):
            d["current"] = name
            write_json(SERIES_FILE, d)
            i = prog["next"]
            return {"name": name, "about": series_defs.SERIES[name]["about"], "index": i,
                    "part": len(prog["made"]) + 1, "total": len(stops), "stop": stops[i],
                    "prev": prog["made"][-1]["stop"] if prog["made"] else None,
                    "next": stops[i + 1]["name"] if i + 1 < len(stops) else None}
        if name not in d.setdefault("finished", []):
            d["finished"].append(name)
        order = [n for n in config.SERIES_ORDER if n in series_defs.SERIES and n not in d["finished"]]
        if not (config.NEXT_SERIES_AUTOMATICALLY and order):
            write_json(SERIES_FILE, d)
            return None
        name = order[0]
    return None


def series_done(ctx, made=None, skipped_reason=None):
    d = _series_state()
    prog = d.setdefault("series", {}).setdefault(ctx["name"], {"next": 0, "made": [], "skipped": []})
    stamp = dt.date.today().isoformat()
    if made:
        prog["made"].append({"part": ctx["part"], "stop": ctx["stop"]["name"], "title": made, "date": stamp})
    else:
        prog["skipped"].append({"stop": ctx["stop"]["name"], "date": stamp, "reason": skipped_reason or ""})
    prog["next"] = max(prog.get("next", 0), ctx["index"] + 1)
    write_json(SERIES_FILE, d)


def full_title(th, ser, episode):
    """'<title> | Space Documentary for Sleep | The Long Way Out, Part 3 · Lights Out Observatory' (max 100)."""
    t, suf, ch = th["title"], config.P["title_suffix"], config.CHANNEL_NAME
    tag, short = ((f"{ser['name']}, Part {ser['part']}", f"Part {ser['part']}") if ser
                  else (f"Episode {episode}", f"Episode {episode}"))
    if brand.enabled():
        for opt in (f"{t} | {suf} | {tag}", f"{t} | {suf} | {short}", f"{t} | {suf}", f"{t} | {short}"):
            if len(opt) <= 100:
                return opt
        return f"{t[:100-len(short)-3].rstrip()} | {short}"
    for opt in (f"{t} | {suf} | {tag} · {ch}", f"{t} | {suf} | {short} · {ch}", f"{t} | {tag} · {ch}",
                f"{t} | {short} · {ch}", f"{t} · {short}"):
        if len(opt) <= 100:
            return opt
    return f"{t} · {short}"[:100]


# ---------------------------------------------------------------- making the video
def produce(plan, outdir, title, part_label, ser=None):
    th, segs = plan["theme"], plan["segments"]
    work = os.path.join(outdir, "work")
    os.makedirs(work, exist_ok=True)

    # 1. narration: a quiet start, the welcome (+ how it was researched), every segment (each after a short quiet
    #    pause where an ad can go), the goodbye, then a long quiet fade. Tricky names are respelled for the voice.
    say = pronounce.respell
    intro = th["intro"].strip() + (" " + config.RESEARCH_LINE if config.RESEARCH_LINE else "")
    beats, ranges = [{"text": "", "silent": True, "seconds": 3.0}, {"text": say(intro)}], []
    for k, s in enumerate(segs):
        a = len(beats)
        if k and config.AD_BREAK_PAUSE_SECONDS:
            beats.append({"text": "", "silent": True, "seconds": float(config.AD_BREAK_PAUSE_SECONDS)})
        beats += [{"text": say(b["text"])} for b in s["result"]["beats"]]
        ranges.append((a, len(beats)))
    beats += [{"text": say(th["outro"])}, {"text": "", "silent": True, "seconds": float(config.OUTRO_FADE_SECONDS)}]
    print(f"3/6  Narrating {sum(len(b['text'].split()) for b in beats)} words…")
    narration, durs, words = voice.narrate(beats, work)
    words = pronounce.restore(words)
    total = sum(durs)
    intro_secs = sum(durs[: ranges[0][0]])
    seg_secs = [sum(durs[a:b]) for a, b in ranges]
    seg_start = [intro_secs + sum(seg_secs[:k]) for k in range(len(segs))]
    outro_secs = total - intro_secs - sum(seg_secs)
    print(f"     narration: {total / 60:.1f} minutes")

    # 2. pictures: fresh ones for every segment, none used in an earlier video. After DIM_AFTER_MINUTES the
    #    screen fades to a starfield, so later segments only need a couple of pictures (for the clips).
    dim_start = config.DIM_AFTER_MINUTES * 60 if config.DIM_SCREEN else float("inf")
    dim_len = max(1.0, config.DIM_FADE_MINUTES * 60)
    dim = lambda t: min(1.0, max(0.0, (t - dim_start) / dim_len))  # noqa: E731
    picks = clip_picks(len(segs))
    print("4/6  Gathering and grading pictures…")
    used_global = {x if isinstance(x, str) else x.get("file", "") for x in read_json(USED_IMAGES, [])}
    used_video, seg_pics, credits, slots, pic_credits = set(), [], [], [], {}
    for i, (s, secs) in enumerate(zip(segs, seg_secs)):
        n = max(1, round(secs / config.SECONDS_PER_IMAGE))
        sl = [(seg_start[i] + j * secs / n, secs / n) for j in range(n)]
        slots.append(sl)
        want = sum(1 for t, d in sl if dim(t + d / 2) < 1)
        want = max(want, 2 if i in picks else 0, 3 if i == 0 else 0)
        if i == 0 and brand.enabled():
            want += 1  # one extra picture for the welcome, so chapter 1 opens on a different one
        pics, cred = ([], [])
        if want:
            pics, cred = longrender.segment_pictures(s, want, work, f"s{i:02d}", used_global, used_video, th["theme"])
        print(f"     segment {i + 1}: {len(pics)} of {want} pictures")
        seg_pics.append(pics)
        credits += cred
        pic_credits.update(zip(pics, cred))
    pool = [p for ps in seg_pics for p in ps]
    if not pool:
        raise RuntimeError("no usable pictures found for any segment")
    star = longrender.starfield(f"{work}/starfield.jpg") if config.DIM_SCREEN else None
    first = next(ps[0] for ps in seg_pics if ps)
    # The welcome (after the title card) shows its own picture, never the one that opens chapter 1.
    intro_pic = first
    if brand.enabled():
        if len(seg_pics[0]) > 1:
            intro_pic = seg_pics[0].pop()
        else:
            intro_pic = next((p for ps in seg_pics[1:] for p in ps[1:] or ps), first)
    series_name = ser["name"] if ser else None
    subject = ser["stop"]["name"] if ser else (th.get("thumbnail_text") or th["title"])
    first_record = pic_credits.get(first, {})
    first_credit = first_record.get("caption") or first_record.get("artist", "")
    if brand.enabled():
        title_img = brand.title_frame(longrender.plain(first), th["title"], f"{work}/title.jpg",
                                      part_label, series_name, first_credit)
        opening = min(intro_secs, max(0, float(config.INTRO_SECONDS)))
        timeline = [(title_img, opening)] if opening > 0 else []
        if intro_secs > opening:
            timeline.append((intro_pic, intro_secs - opening))
    else:
        timeline = [(longrender.title_frame(longrender.plain(first), th["title"], f"{work}/title.jpg",
                                            config.CHANNEL_NAME), intro_secs)]
    last_pic = last_source = first
    for i, sl in enumerate(slots):
        ps = seg_pics[i] or next((seg_pics[j] for j in range(i - 1, -1, -1) if seg_pics[j]), pool)
        for j, (t, d) in enumerate(sl):
            k = dim(t + d / 2)
            if k >= 1:
                timeline.append((star, d))
            else:
                img = ps[j % len(ps)]
                last_source = img
                if k > 0:
                    img = longrender.blend(img, star, k, f"{work}/dim_{i:02d}_{j:02d}.jpg")
                timeline.append((img, d))
                last_pic = img
    # Do not bring a bright CTA or wordmark back once the screen has started dimming.
    before_outro = total - outro_secs
    if brand.enabled() and star and dim(total) > 0:
        # Continue the existing dim phase throughout the goodbye, including partial dim.
        n = max(1, math.ceil(outro_secs / max(1, config.SECONDS_PER_IMAGE)))
        for j in range(n):
            d = outro_secs / n
            k = dim(before_outro + (j + .5) * d)
            # last_pic may already be blended; use a genuine unblended picture when available.
            frame = star if k >= 1 else (longrender.blend(last_source, star, k, f"{work}/outro_dim_{j}.jpg")
                                         if k > 0 else last_pic)
            timeline.append((frame, d))
    elif brand.enabled() and outro_secs > 0 and config.BRAND_LONG_END_SECONDS > 0:
        end_time = min(outro_secs, float(config.BRAND_LONG_END_SECONDS))
        if outro_secs > end_time:
            timeline.append((last_pic, outro_secs - end_time))
        timeline.append((brand.long_end(f"{work}/end.jpg"), end_time))
    else:
        timeline.append((star if star and dim(before_outro) >= 1 else last_pic, outro_secs))

    # 3. render
    print(f"5/6  Rendering {len(timeline)} picture clips…")
    vid = longrender.render_video(timeline, total, work, f"{work}/video_only.mp4", star=star)
    aud, hum_credit = longrender.mix_audio(narration, total, work, f"{work}/audio.m4a")
    final = longrender.mux(vid, aud, os.path.join(outdir, "video.mp4"))
    render.srt(words, os.path.join(outdir, "subtitles.srt"))

    # 4. chapters (and the ad-break moments: the quiet pause at the start of every chapter after the first)
    chapters = [(0.0, "Welcome")] + [(t, s["result"]["title"]) for t, s in zip(seg_start, segs)] + \
               [(intro_secs + sum(seg_secs), "Goodnight")]
    ad_breaks = [(t, s["result"]["title"]) for t, s in zip(seg_start[1:], segs[1:])] if config.AD_BREAK_PAUSE_SECONDS else []
    podcast = None
    if config.PODCAST_MP3:
        print("     podcast MP3 with chapters…")
        pod_audio = aud
        if config.MUSIC_OUTSIDE_YOUTUBE != "same":  # your /music tracks may only be cleared for YouTube
            pod_audio, _ = longrender.mix_audio(narration, total, work, f"{work}/audio_podcast.m4a",
                                                music=config.MUSIC_OUTSIDE_YOUTUBE)
        podcast = longrender.podcast_mp3(pod_audio, chapters, title, os.path.join(outdir, "podcast.mp3"))

    # 5. thumbnail from the first segment's picture (ungraded copy)
    orig = sorted(glob.glob(f"{work}/s*_original.*"))
    hero = orig[0] if orig else longrender.plain(first)
    if brand.enabled():
        brand.thumbnail(hero, subject, total / 60, os.path.join(outdir, "thumbnail.jpg"),
                        part_label, series_name, first_credit)
        # Version B for YouTube's Test & Compare: same text and logo, the picture fills the frame.
        brand.thumbnail_b(hero, subject, total / 60, os.path.join(outdir, "thumbnail_b.jpg"),
                          part_label, series_name, first_credit)
        if config.BRAND_PROMO_ASSETS:
            brand.promo(hero, subject, os.path.join(outdir, "promo.jpg"), series_name, part_label, first_credit)
            with open(os.path.join(outdir, "promo_copy.txt"), "w", encoding="utf-8") as f:
                f.write(f"Tonight at {config.CHANNEL_NAME}: {subject}.\n"
                        f"{series_name + ' · ' if series_name else ''}{part_label}. "
                        "A gentle, source-checked journey through astronomy.\n"
                        f"{brand.TAGLINE}\n\n"
                        "Watch the full episode on YouTube: [add public episode URL]\n"
                        "Share only after checking the episode, image credits and public link.\n"
                        f"Image: {image_attribution(first_record)}\n")
    else:
        thumbnail.make(hero, th.get("thumbnail_text") or th["title"], total / 60,
                       os.path.join(outdir, "thumbnail.jpg"), part=part_label)
    clips = make_clips(segs, seg_pics, outdir, picks, pic_credits, series_name, part_label)
    return {"final": final, "total": total, "chapters": [(hms(t), n) for t, n in chapters], "credits": credits,
            "clips": clips, "used": used_video, "ad_breaks": [(hms(t), n) for t, n in ad_breaks],
            "podcast": podcast, "hum_credit": hum_credit}


def clip_picks(n):
    return sorted({round(k * (n - 1) / max(1, config.CLIPS - 1)) for k in range(min(config.CLIPS, n))})


def make_clips(segs, seg_pics, outdir, picks, pic_credits=None, series_name=None, part_label=None):
    """2-3 vertical clips of about 70 seconds (TikTok, Reels, Shorts) from different segments."""
    out = []
    for n, i in enumerate(picks, 1):
        pics = seg_pics[i] or [p for ps in seg_pics for p in ps]
        # Keep the original path as the key into credits before converting to the plain photo.
        original_pics = pics
        pics = [longrender.plain(p) for p in pics]
        s = segs[i]
        text, words = [], 0
        for b in s["result"]["beats"]:
            for sent in re.split(r"(?<=[.;])\s+", b["text"]):
                if words >= config.CLIP_MIN_WORDS and words + len(sent.split()) > config.CLIP_MAX_WORDS:
                    break
                text.append(sent)
                words += len(sent.split())
            if words >= config.CLIP_MIN_WORDS:
                break
        paras = [" ".join(text[k:k + 2]) for k in range(0, len(text), 2)]
        beats = [{"text": pronounce.respell(p)} for p in paras] + [{"text": pronounce.respell(config.CLIP_OUTRO_LINE)}]
        cw = os.path.join(outdir, "work", f"clip{n}")
        os.makedirs(cw, exist_ok=True)
        narr, durs, wds = voice.narrate(beats, cw)
        wds = pronounce.restore(wds)
        overlays = None
        if brand.enabled():
            # Full-screen picture with the slow zoom; logo, series line and credit sit still on top.
            fills, layers = [], []
            for k, (picture, original) in enumerate(zip(pics, original_pics)):
                rec = (pic_credits or {}).get(original, {})
                credit = rec.get("caption") or rec.get("artist", "")
                fills.append(brand.short_fill(picture, f"{cw}/fill_{k}.jpg"))
                layers.append(brand.short_overlay(series_name, part_label, f"{cw}/layer_{k}.png", credit))
            imgs = [fills[k % len(fills)] for k in range(len(beats) - 1)]
            overlays = [layers[k % len(layers)] for k in range(len(beats) - 1)] + [None]
            imgs.append(brand.short_end(f"{cw}/end.jpg"))
            first_rec = (pic_credits or {}).get(original_pics[0], {})
            brand.short_cover(pics[0], s["result"]["title"], os.path.join(outdir, f"clip{n}_cover.jpg"),
                              series_name, part_label, first_rec.get("caption") or first_rec.get("artist", ""))
            used_paths = list(dict.fromkeys(original_pics[k % len(original_pics)] for k in range(len(beats) - 1)))
            with open(os.path.join(outdir, f"clip{n}_copy.txt"), "w", encoding="utf-8") as f:
                f.write(f'{s["result"]["title"]} | {config.CHANNEL_NAME}\n'
                        f'{series_name + " · " if series_name else ""}{part_label or ""}\n'
                        'Continue the full journey: [published episode URL]\n\n'
                        'Documentary clip; synthetic narration, AI-assisted script.\n'
                        'Picture credits (framed for vertical display):\n')
                for original in used_paths:
                    f.write("- " + image_attribution((pic_credits or {}).get(original, {})) + "\n")
                f.write("\nSources:\n")
                for src in s.get("sources", []):
                    if src.get("url"):
                        f.write(f'- {src.get("name", "")}: {src["url"]}\n')
        else:
            imgs = [pics[k % len(pics)] for k in range(len(beats) - 1)]
            end = images.END_SCREEN_IMAGE
            imgs.append(images._end_screen(f"{cw}/end.jpg", render.SHORT) if os.path.exists(end) else imgs[-1])
        path = os.path.join(outdir, f"clip{n}.mp4")
        render.render(imgs, durs, wds, narr, cw, path, size=render.SHORT, burn_captions=True, overlays=overlays,
                      music="auto" if config.MUSIC_OUTSIDE_YOUTUBE == "same" else config.MUSIC_OUTSIDE_YOUTUBE)
        cover = os.path.join(outdir, f"clip{n}_cover.jpg")
        out.append({"path": path, "title": s["result"]["title"], "seconds": round(sum(durs)),
                    "cover": cover if os.path.exists(cover) else None})
        print(f"     clip {n}: {s['result']['title']} ({round(sum(durs))}s)")
    return out


def image_attribution(c):
    if not c:
        return "Source details: see the episode credits; review before posting."
    return " · ".join(str(x) for x in (c.get("caption") or c.get("file"), c.get("artist"),
                                      c.get("license"), c.get("page") or c.get("url")) if x)


def all_sources(segs):
    """[(chapter title, [(name, url)])] without repeats."""
    seen, out = set(), []
    for s in segs:
        rows = []
        for x in s.get("sources", []):
            if x["url"] and x["url"] not in seen:
                seen.add(x["url"])
                rows.append((x["name"], x["url"]))
        out.append((s["result"]["title"], rows))
    return out


def description(th, chapters, segs, release_url, ser, hum_credit):
    head = [th.get("description", "").strip(), ""]
    if brand.enabled():
        head += [f"{config.CHANNEL_NAME} — {brand.TAGLINE}", ""]
    if ser:
        head += [f"Part {ser['part']} of {ser['name']}: {ser['about']}."]
        if ser.get("prev"):
            head += [f"Last stop: {ser['prev']}."]
        head += [f"Next stop: {ser['next']}." if ser.get("next") else "This is the final stop of the journey.",
                 f"Watch the whole journey in order in the playlist \"{ser['name']}\" on the channel.", ""]
    head += ["Settle in, dim the lights and let this calm journey carry you gently to sleep. "
             "The screen slowly fades to a quiet starfield, so it won't light up the room." if config.DIM_SCREEN else
             "Settle in, dim the lights and let this calm journey carry you gently to sleep.", "", "Chapters:"]
    head += [f"{t} {name}" for t, name in chapters]
    head += ["", config.DISCLOSURE, ""]
    tail = [""]
    if hum_credit:
        tail += [hum_credit, ""]
    tail += ["Pictures: NASA, ESA, ESO and other observatories, museums, archives and photographers via Wikimedia "
             "Commons, the NASA Image Library and open museum collections, used under their licences. Pictures "
             "captioned \"an example of…\" show the same kind of thing, not the object itself." + (f" Full picture credits: {release_url}" if release_url else ""), ""]
    tail += [" ".join(config.P["hashtags"].split()[:4] +
                      ["#" + re.sub(r"[^A-Za-z0-9]", "", t) for t in (th.get("tags") or [])[:3]])]
    budget = 4900 - len("\n".join(head)) - len("\n".join(tail)) - 120
    src_lines = ["Sources used for research and automated checks (full list in the pinned comment):"]
    for _, rows in all_sources(segs):
        for name, url in rows:
            if budget - len(url) - 1 < 0:
                break
            src_lines.append(url)
            budget -= len(url) + 1
    return "\n".join(head + src_lines + tail)[:4990]


def pinned_comment(segs, chapters, release_url):
    lines = ["📚 Sources & corrections", "",
             "The sources below underpin this episode and its automated checks. Where they disagree, the narration "
             "says so. If you spot a mistake, reply to this comment: corrections are added here.", ""]
    times = [t for t, _ in chapters[1:1 + len(segs)]]  # chapter 0 is the welcome
    for k, (title, rows) in enumerate(all_sources(segs)):
        if not rows:
            continue
        lines.append(f"{times[k] if k < len(times) else ''} {title}".strip())
        lines += [f"• {name}: {url}" for name, url in rows]
        lines.append("")
    lines += ["Corrections:", "(none yet)"]
    text = "\n".join(lines)
    if len(text) > 9800:  # YouTube comments hold 10,000 characters
        text = text[:9500].rsplit("\n", 1)[0] + f"\n…\nFull list: {release_url or 'see the episode description'}\n\nCorrections:\n(none yet)"
    return text


# ---------------------------------------------------------------- main
def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", action="store_true")
    ap.add_argument("--no-send", action="store_true")
    a = ap.parse_args()
    send = not a.no_send
    clock.set_budget(config.RUN_BUDGET_MINUTES)

    state = read_json(PROGRESS, {})
    if state.get("mode") == "sleep":
        state["runs"] = state.get("runs", 1) + 1
        print(f"Resuming the paused video (night {state['runs']}): {sleep.progress_text(state)}")
        if send:
            deliver.telegram_text(f"▶️ Resuming the paused sleep video (night {state['runs']}): {sleep.progress_text(state)}.")
    else:
        today = eastern_now().strftime("%A")
        if not (a.start or today in config.VIDEO_DAYS):
            print(f"Nothing to do: no paused video, and {today} isn't a start night ({', '.join(config.VIDEO_DAYS)}).")
            gh_output(skip="true")
            return
        state = {"mode": "sleep", "started": eastern_now().strftime("%Y-%m-%d %H:%M"), "runs": 1,
                 "series": series_context()}
        write_json(PROGRESS, state)

    used = read_json(USED, [])
    used_themes = [u["title"] for u in used] + active_rejections()
    save = lambda st: write_json(PROGRESS, st)  # noqa: E731
    print("1/6  Planning the episode; 2/6 researching, writing and fact-checking segments…")
    plan = None
    for attempt in range(2):  # at most one stop skipped per night
        ser = state.get("series")
        if ser:
            print(f"     {ser['name']}, part {ser['part']}: {ser['stop']['name']}")
        try:
            plan = sleep.make(used_themes, state, save, ai=config.AI)
            break
        except sleep.StopFailed as e:
            # The stop itself can't be told well (not enough sources): skip it and go on to the next stop.
            record_skipped(e.skipped, send)
            series_done(ser, skipped_reason="not enough well-sourced segments")
            nxt = series_context()
            runlog.log(JOB, "skipped", title=f"{ser['name']}: {ser['stop']['name']}", reason="not enough sources")
            if send:
                deliver.telegram_text(f"⏭ Skipped the stop \"{ser['stop']['name']}\" in {ser['name']}: not enough "
                                      f"well-sourced material. Going on to: {nxt['stop']['name'] if nxt else 'a stand-alone episode'}.")
            state = {"mode": "sleep", "started": state.get("started"), "runs": state.get("runs", 1), "series": nxt}
            save(state)
        except sleep.NoTheme as e:
            record_skipped(e.skipped, send)
            write_json(PROGRESS, {})
            runlog.log(JOB, "failed", reason="no theme passed the rules")
            if send:
                deliver.telegram_text("⚠️ No sleep video this time: no theme had enough well-sourced segments.")
            raise
        except llm.AIUnavailable as e:
            # Not the topic's fault: everything is saved and the same episode carries on next night.
            record_skipped(state.get("skipped", []), send)
            state["skipped"] = []
            write_json(PROGRESS, state)
            runlog.log(JOB, "paused", reason=str(e))
            print(f"PAUSED: {e}\nProgress saved: {sleep.progress_text(state)}")
            if send:
                deliver.telegram_text(f"⏸ Sleep video paused: {str(e)[:200]}\nProgress saved ({sleep.progress_text(state)}). "
                                      "Nothing is rejected: it carries on automatically tomorrow night.")
            gh_output(paused="true")
            return
    if plan is None:
        runlog.log(JOB, "paused", reason="several stops in a row couldn't be made")
        gh_output(paused="true")
        return
    record_skipped(state.get("skipped", []), send)
    state["skipped"] = []
    write_json(PROGRESS, state)
    th, ser = plan["theme"], state.get("series")

    if clock.left() < config.RENDER_NEEDS_MINUTES * 60:
        runlog.log(JOB, "paused", title=th["title"], reason="written; not enough time left to render")
        if send:
            deliver.telegram_text(f"⏸ \"{th['title']}\" is fully written and fact-checked; it renders tomorrow night.")
        gh_output(paused="true")
        return

    episode = sum(1 for u in read_json(USED, []) if u.get("kind", "sleep") == "sleep") + 1
    title = full_title(th, ser, episode)
    part_label = f"Part {ser['part']}" if ser else f"Episode {episode}"
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    outdir = os.path.join(ROOT, "out", f"{stamp}_{slug(th['title'])}")
    os.makedirs(outdir, exist_ok=True)
    r = produce(plan, outdir, title, part_label, ser)
    total, chapters, credits, clips = r["total"], r["chapters"], r["credits"], r["clips"]

    print("6/6  Description, sources comment, credits and delivery…")
    repo = os.environ.get("GITHUB_REPOSITORY")
    tag = f"sleep-{stamp}"
    release_url = f"https://github.com/{repo}/releases/tag/{tag}" if repo else ""
    hours = total / 3600
    desc = description(th, chapters, plan["segments"], release_url, ser, r["hum_credit"])
    comment = pinned_comment(plan["segments"], chapters, release_url)
    breaks = "\n".join(f"{t}  (before \"{n}\")" for t, n in r["ad_breaks"])
    meta = {"title": title, "description": desc, "tags": th.get("tags", []), "minutes": round(total / 60, 1),
            "theme": th["theme"], "chapters": chapters, "ad_breaks": r["ad_breaks"],
            "brand_version": brand.VERSION if brand.enabled() else None,
            "series": {k: ser[k] for k in ("name", "part", "total") if k in ser} | {"stop": ser["stop"]["name"]} if ser else None,
            "segments": [{"title": s["result"]["title"], "article": s["wiki"], "claims": s["result"]["claims"],
                          "fixes": s["result"]["fixes"], "sources": s.get("sources", [])} for s in plan["segments"]]}
    write_json(os.path.join(outdir, "video.json"), meta)
    with open(os.path.join(outdir, "pinned_comment.txt"), "w", encoding="utf-8") as f:
        f.write(comment)
    with open(os.path.join(outdir, "ad_breaks.txt"), "w", encoding="utf-8") as f:
        f.write(f"Mid-roll ad positions for: {title}\n(each is the start of a 5-second quiet pause)\n\n{breaks}\n")
    with open(os.path.join(outdir, "credits.md"), "w", encoding="utf-8") as f:
        f.write("# Credits\n\n## Pictures\n\nDocumentary pictures from Wikimedia Commons, the NASA Image Library and open "
                "museum and archive collections, used under their licences. "
                "Branding graphics and the simulated night sky are decorative, not observational images.\n\n")
        f.writelines(f"- {c.get('caption') or c['file'].replace('File:', '')}: {c.get('artist') or 'unknown'}, "
                     f"{c.get('license', '')} ({c.get('page') or c['url']})\n" for c in credits)
        if r["hum_credit"]:
            f.write(f"\n## Sound\n\n{r['hum_credit']}\n")
    disputed = [c for s in plan["segments"] for c in s["result"]["claims"] if c.get("status") == "disputed"]
    with open(os.path.join(outdir, "release_notes.md"), "w", encoding="utf-8") as f:
        f.write(f"## {title}\n\n**Length:** {hours:.1f} hours · **Theme:** {th['theme']}\n\n"
                f"### Description (copy into YouTube)\n\n```\n{desc}\n```\n\n"
                f"### Pinned comment (post it, then pin it)\n\n```\n{comment}\n```\n\n"
                f"### Mid-roll ad positions (YouTube Studio → Monetization → Ad breaks)\n\n```\n{breaks or 'none'}\n```\n\n"
                f"### Tags\n\n{', '.join(th.get('tags', []))}\n\n"
                + (f"### Podcast\n\npodcast.mp3: the whole episode with chapter markers, for Spotify / Apple Podcasts.\n\n" if r["podcast"] else "")
                + ("### Promotion\n\npromo.jpg and promo_copy.txt are optional manual sharing materials. "
                   "Replace the placeholder with the published YouTube URL and retain picture attribution.\n\n"
                   if os.path.exists(os.path.join(outdir, "promo.jpg")) else "")
                + "### Clips (TikTok · Reels · Shorts)\n\n"
                + ("Each clip includes a portrait cover and copy file with picture credits and sources. "
                   "Insert the published episode URL before sharing.\n\n" if brand.enabled() else "")
                + "".join(f"- clip{k + 1}.mp4: {c['title']} ({c['seconds']}s)\n" for k, c in enumerate(clips)) +
                f"\n### Fact check\n\n{len(plan['segments'])} segments, each checked against its own sources. "
                f"Disputed points stated as disputed: {len(disputed)}.\n\n" +
                "".join(f"- ⚠️ {c['claim']}\n" for c in disputed[:20]) +
                "\n### Picture credits\n\n" +
                "".join(f"- {c.get('caption') or c['file'].replace('File:', '')}: {c.get('artist') or 'unknown'}, "
                        f"{c.get('license', '')}\n" for c in credits))

    if send:
        deliver.telegram_file(os.path.join(outdir, "thumbnail.jpg"),
                              f"🌙 NEW SLEEP VIDEO READY ({hours:.1f} hours)\n\n{title}\n\nThumbnail A (branded layout)", "photo")
        if os.path.exists(os.path.join(outdir, "thumbnail_b.jpg")):
            deliver.telegram_file(os.path.join(outdir, "thumbnail_b.jpg"),
                                  "Thumbnail B (full picture). Upload both with YouTube Studio → Thumbnail → "
                                  "Test & Compare, and YouTube picks the one viewers click more.", "photo")
        deliver.telegram_text(title)
        deliver.telegram_text(desc)
        deliver.telegram_text("📌 PINNED COMMENT (post it under the video, then pin it):\n\n" + comment)
        if breaks:
            deliver.telegram_text("📺 MID-ROLL AD POSITIONS (YouTube Studio → Monetization → Ad breaks → turn off "
                                  "automatic placement and add these):\n\n" + breaks)
        deliver.telegram_text(f"⬇️ Download the video, thumbnail, subtitles"
                              + (", podcast MP3" if r["podcast"] else "") +
                              f": {release_url or '(GitHub Release)'}\n\nTags: {', '.join(th.get('tags', []))}")
        for k, c in enumerate(clips, 1):
            deliver.telegram_file(c["path"], f"✂️ CLIP {k} of {len(clips)} for TikTok / Reels / Shorts\n\n"
                                  f"{c['title']} | {th['title']}\n{config.P['hashtags']}", "video")
            if c.get("cover"):
                deliver.telegram_file(c["cover"], f"Cover for clip {k} (use it where the app lets you pick a cover)", "photo")
        promo_img = os.path.join(outdir, "promo.jpg")
        if os.path.exists(promo_img):
            promo_txt = os.path.join(outdir, "promo_copy.txt")
            cap = open(promo_txt, encoding="utf-8").read()[:820] if os.path.exists(promo_txt) else ""
            deliver.telegram_file(promo_img, "📣 PROMO CARD (Community tab, Instagram, Facebook) — post after the "
                                  "episode is public and add its link:\n\n" + cap, "photo")

    used = read_json(USED, [])
    used.append({"title": th["theme"], "video_title": title, "date": stamp, "minutes": meta["minutes"], "kind": "sleep",
                 **({"series": ser["name"], "part": ser["part"]} if ser else {})})
    write_json(USED, used)
    write_json(USED_IMAGES, sorted(set(x if isinstance(x, str) else x.get("file", "") for x in read_json(USED_IMAGES, []))
                                   | r["used"]))
    if ser:
        series_done(ser, made=title)
    write_json(PROGRESS, {})
    runlog.log(JOB, "made", title=title, reason=f"{hours:.1f} h, night {state.get('runs', 1)}")
    print(f"DONE: {r['final']} ({total / 60:.1f} min)")
    gh_output(dir=os.path.relpath(outdir, ROOT), tag=tag, title=title)


if __name__ == "__main__":
    main()
