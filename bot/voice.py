"""Free neural text-to-speech with word timings for captions.
config.TTS_PROVIDER: "edge" (Microsoft voices, online) or "kokoro" (open-source model, runs on the GitHub machine)."""
import asyncio
import re
import subprocess

import edge_tts

import config


def _duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", path], capture_output=True, text=True)
    return float(out.stdout.strip())


async def _edge_tts(text, path):
    kwargs = dict(voice=config.VOICE, rate=config.VOICE_RATE, pitch=config.VOICE_PITCH)
    try:
        comm = edge_tts.Communicate(text, boundary="WordBoundary", **kwargs)
    except TypeError:  # older edge-tts versions send word boundaries by default
        comm = edge_tts.Communicate(text, **kwargs)
    words = []
    with open(path, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                words.append({"word": chunk["text"],
                              "start": chunk["offset"] / 1e7,
                              "end": (chunk["offset"] + chunk["duration"]) / 1e7})
    return words


_kokoro = {}


def _kokoro_tts(text, path, voice=None, speed=None, pitch=None):
    """Kokoro-82M: open-source voice model. Gives word timings for the captions.
    pitch: semitones (e.g. -1.5 = a little deeper), applied afterwards without changing the speed."""
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    voice = voice or config.KOKORO_VOICE
    lang = "b" if voice.split(",")[0].startswith("b") else "a"  # b = British English, a = American
    if lang not in _kokoro:
        _kokoro[lang] = KPipeline(lang_code=lang, repo_id="hexgrad/Kokoro-82M")
    pipe = _kokoro[lang]
    chunks, words, offset = [], [], 0.0
    for r in pipe(text, voice=voice, speed=speed or config.KOKORO_SPEED, split_pattern=None):
        if r.audio is None:
            continue
        audio = r.audio.detach().cpu().numpy() if hasattr(r.audio, "detach") else np.asarray(r.audio)
        for t in (r.tokens or []):
            if getattr(t, "start_ts", None) is not None and getattr(t, "end_ts", None) is not None \
                    and re.search(r"\w", t.text or ""):
                words.append({"word": t.text, "start": offset + t.start_ts, "end": offset + t.end_ts})
        chunks.append(audio)
        offset += len(audio) / 24000
    wav = path.rsplit(".", 1)[0] + "_k.wav"
    sf.write(wav, np.concatenate(chunks) if chunks else np.zeros(2400, dtype="float32"), 24000)
    st = getattr(config, "KOKORO_PITCH", 0) if pitch is None else pitch
    af = []
    if st:
        f = 2 ** (st / 12)  # lower the pitch, then restore the original speed (word timings stay right)
        af = ["-af", f"asetrate={24000 * f:.1f},aresample=24000,atempo={1 / f:.5f}"]
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, *af, "-c:a", "libmp3lame", "-q:a", "2", path],
                   check=True)
    return words


_kokoro_broken = False


def _tts(text, path):
    global _kokoro_broken
    if config.TTS_PROVIDER == "kokoro" and not _kokoro_broken:
        try:
            return _kokoro_tts(text, path)
        except Exception as e:  # e.g. Kokoro not installed: use the Microsoft voice for the rest of this run
            print(f"Kokoro voice failed ({type(e).__name__}: {e}); using the Microsoft voice instead.")
            _kokoro_broken = True
    return asyncio.run(_edge_tts(text, path))


def _even_words(text, dur):
    toks = text.split()
    total = sum(len(t) for t in toks) or 1
    t, out = 0.05, []
    for w in toks:
        d = (dur - 0.1) * len(w) / total
        out.append({"word": re.sub(r"[^\w'’-]", "", w) or w, "start": t, "end": t + d})
        t += d
    return out


def _speech_bounds(path, dur):
    """Where speech starts and ends in a clip (used when the voice service sends no word timings)."""
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "silencedetect=noise=-40dB:d=0.08",
                          "-f", "null", "-"], capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: ([0-9.]+)", out)]
    ends = [float(x) for x in re.findall(r"silence_end: ([0-9.]+)", out)]
    s0 = ends[0] if starts and starts[0] < 0.05 and ends else 0.0
    s1 = starts[-1] if starts and (len(ends) < len(starts) or ends[-1] > dur - 0.3) else dur
    return s0, max(s1, s0 + 0.1)


def narrate(beats, workdir):
    """Speak each beat separately, trim the voice service's built-in silence from both ends,
    then join the beats with a short, controlled pause.
    Returns (audio_path, beat_durations, words_with_global_times)."""
    parts, durations, all_words, t0 = [], [], [], 0.0
    for i, beat in enumerate(beats):
        p = f"{workdir}/beat{i}.mp3"
        if beat.get("silent"):
            dur = float(beat.get("seconds", 2.5))
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                            f"anullsrc=r=44100:cl=mono:d={dur:.3f}", "-c:a", "libmp3lame", p], check=True)
            parts.append((p, 0.0, dur, dur))
            durations.append(dur)
            t0 += dur
            continue
        words = _tts(beat["text"], p)
        raw = _duration(p)
        if words:
            s0 = max(0.0, words[0]["start"] - 0.04)
            s1 = min(raw, words[-1]["end"] + 0.18)
        else:
            s0, s1 = _speech_bounds(p, raw)
            words = [{**w, "start": w["start"] + s0, "end": w["end"] + s0}
                     for w in _even_words(beat["text"], s1 - s0)]
        last = i == len(beats) - 1
        nxt_silent = not last and beats[i + 1].get("silent")
        gap = config.END_PAUSE if last else (0.35 if nxt_silent else config.BEAT_PAUSE)
        dur = (s1 - s0) + gap
        for w in words:
            all_words.append({**w, "start": w["start"] - s0 + t0, "end": w["end"] - s0 + t0})
        parts.append((p, s0, s1, dur))
        durations.append(dur)
        t0 += dur

    # Join beats into one track: cut each to its speech, then pad to its planned length.
    inputs, filt = [], []
    for i, (p, s0, s1, dur) in enumerate(parts):
        inputs += ["-i", p]
        filt.append(f"[{i}:a]aresample=44100,atrim={s0:.3f}:{s1:.3f},asetpts=PTS-STARTPTS,"
                    f"afade=t=out:st={max(0, s1 - s0 - 0.03):.3f}:d=0.03,apad,atrim=0:{dur:.3f}[a{i}]")
    filt.append("".join(f"[a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]")
    out = f"{workdir}/narration.wav"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filt),
                    "-map", "[out]", out], check=True)
    return out, durations, all_words
