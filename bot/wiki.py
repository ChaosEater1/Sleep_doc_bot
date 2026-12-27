"""Wikipedia (facts) and Wikimedia Commons (freely licensed images)."""
import html
import re

from .http import get_json

WP = "https://en.wikipedia.org/w/api.php"
COMMONS = "https://commons.wikimedia.org/w/api.php"

SKIP_FILE = re.compile(
    r"(logo|icon|flag_of|symbol|ambox|question_book|edit-clear|wiki|portal|"
    r"padlock|crystal_clear|nuvola|stub|disambig|\.svg$|\.gif$|\.webm$|\.ogg$|\.ogv$|\.pdf$|\.djvu$)",
    re.I,
)
OK_LICENSE = re.compile(r"(public domain|^pd|cc0|^cc by(-sa)?( \d| |$))", re.I)


def article(title):
    """Return {'title','url','text'} for a Wikipedia article, or None."""
    d = get_json(WP, {
        "action": "query", "format": "json", "prop": "extracts|info", "explaintext": 1,
        "redirects": 1, "inprop": "url", "titles": title,
    })
    page = next(iter(d["query"]["pages"].values()))
    if "missing" in page or not page.get("extract"):
        return None
    text = page["extract"]
    text = re.split(r"\n== (See also|References|Notes|Further reading|External links) ==", text)[0]
    return {"title": page["title"], "url": page.get("fullurl", ""), "text": text[:14000]}


def article_image_files(title, lang="en"):
    d = get_json(WP.replace("en.", f"{lang}.", 1), {"action": "query", "format": "json", "prop": "images",
                      "imlimit": 80, "redirects": 1, "titles": title})
    page = next(iter(d["query"]["pages"].values()))
    files = [i["title"] for i in page.get("images", [])]
    return [f for f in files if not SKIP_FILE.search(f)]


def _clean(s):
    s = re.sub(r"<[^>]+>", "", html.unescape(s or ""))
    return re.sub(r"\s+", " ", s).strip()


def _info(pages):
    out = []
    for p in pages:
        ii = (p.get("imageinfo") or [None])[0]
        if not ii or p.get("missing") is not None:
            continue
        meta = ii.get("extmetadata", {})
        lic = _clean(meta.get("LicenseShortName", {}).get("value", ""))
        if not OK_LICENSE.search(lic):
            continue
        if ii.get("width", 0) < 450 or ii.get("height", 0) < 350:
            continue
        out.append({
            "file": p["title"],
            "url": ii.get("thumburl") or ii["url"],
            "license": lic,
            "artist": _clean(meta.get("Artist", {}).get("value", ""))[:80] or "Unknown",
            "page": ii.get("descriptionurl", ""),
            "name": _clean(meta.get("ObjectName", {}).get("value", ""))[:120],
            "desc": _clean(meta.get("ImageDescription", {}).get("value", ""))[:400],
            "credit": _clean(meta.get("Credit", {}).get("value", ""))[:200],
            "categories": _clean(meta.get("Categories", {}).get("value", ""))[:600],
        })
    return out


IIPROPS = {"prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiurlwidth": 2160,
           "format": "json", "action": "query"}


def other_language_titles(title, langs=("de", "fr", "es", "it", "nl", "pl")):
    """The same article's title in other Wikipedias: their pictures are often different."""
    d = get_json(WP, {"action": "query", "format": "json", "prop": "langlinks", "lllimit": 500,
                      "redirects": 1, "titles": title})
    page = next(iter(d["query"]["pages"].values()))
    have = {l["lang"]: l["*"] for l in page.get("langlinks", [])}
    return [(lang, have[lang]) for lang in langs if lang in have]


def commons_info(file_titles):
    if not file_titles:
        return []
    out = []
    for i in range(0, len(file_titles), 40):
        d = get_json(COMMONS, {**IIPROPS, "titles": "|".join(file_titles[i:i + 40])})
        out += _info(d.get("query", {}).get("pages", {}).values())
    return out


def commons_music(query, limit=20, min_seconds=60):
    """Public-domain or CC0 audio recordings on Wikimedia Commons (no credit needed)."""
    d = get_json(COMMONS, {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrlimit": limit, "gsrsearch": f"{query} filetype:audio",
        "prop": "imageinfo", "iiprop": "url|size|extmetadata", "iiextmetadatafilter": "LicenseShortName",
    })
    out = []
    for p in d.get("query", {}).get("pages", {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        lic = ii.get("extmetadata", {}).get("LicenseShortName", {}).get("value", "")
        if not re.search(r"public domain|\bpd\b|cc0", lic, re.I):
            continue
        if float(ii.get("duration") or 0) < min_seconds or not ii.get("url"):
            continue
        out.append({"file": p["title"], "url": ii["url"], "license": lic, "seconds": float(ii["duration"])})
    return out


def commons_search(query, limit=8):
    d = get_json(COMMONS, {
        **IIPROPS, "generator": "search", "gsrnamespace": 6, "gsrlimit": limit,
        "gsrsearch": f"{query} filetype:bitmap",
    })
    pages = sorted(d.get("query", {}).get("pages", {}).values(), key=lambda p: p.get("index", 0))
    return [x for x in _info(pages) if not SKIP_FILE.search(x["file"])]
