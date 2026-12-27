"""
Say tricky names correctly. pronunciations.txt (in the repo's top folder) maps a name as written to how it
should be said. respell() changes the text before the voice speaks it; restore() puts the written names back
into the word timings so subtitles and captions show the real spelling.
"""
import os
import re

FILE = os.path.join(os.path.dirname(__file__), "..", "pronunciations.txt")
_cache = {}


def entries():
    """[(written, say)], longest names first so "Proxima Centauri" wins over "Centauri"."""
    if "e" not in _cache:
        out = []
        try:
            with open(FILE, encoding="utf-8") as fh:
                lines = fh.read().splitlines()
            for line in lines:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                a, b = (x.strip() for x in line.split("=", 1))
                if a and b:
                    out.append((a, b))
        except FileNotFoundError:
            pass
        out.sort(key=lambda x: -len(x[0]))
        _cache["e"] = out
    return _cache["e"]


def _pattern(written):
    # whole words only; possessive 's allowed after the name
    return re.compile(r"(?<![\w*])" + re.escape(written) + r"(?![\w*])")


def respell(text):
    for written, say in entries():
        text = _pattern(written).sub(say, text)
    return text


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def restore(words):
    """words: [{"word", "start", "end"}] as spoken. Joins the respelled pieces back into the written name."""
    targets = [(_norm(say), written) for written, say in entries()]
    out, i = [], 0
    while i < len(words):
        hit = None
        for target, written in targets:
            joined = ""
            for j in range(i, min(len(words), i + 8)):
                joined += _norm(words[j]["word"])
                poss = re.search(r"['’]s\W*$", words[j]["word"])
                if joined == target or (poss and joined[:-1] == target):
                    hit = (j, written)
                    break
                if not target.startswith(joined):
                    break
            if hit:
                break
        if hit:
            j, written = hit
            m = re.search(r"(['’]s)?[^\w]*$", words[j]["word"])  # keep a possessive 's and punctuation
            tail = m.group(0) if m else ""
            out.append({**words[i], "word": written + tail, "end": words[j]["end"]})
            i = j + 1
        else:
            out.append(words[i])
            i += 1
    return out
