"""
More places to find free historical pictures, besides Wikimedia Commons.

Every source here is free to reuse, including on a monetised channel:
  - NASA Image and Video Library: NASA's own mission and telescope pictures (public domain;
    pictures credited to someone outside NASA are skipped)                        no key needed
  - The Metropolitan Museum of Art (New York): public-domain objects only        no key needed
  - Art Institute of Chicago: public-domain artworks only (CC0)                  no key needed
  - Cleveland Museum of Art: CC0 objects only                                     no key needed
  - Openverse: millions of CC0 / public-domain / CC BY pictures from museums,
    libraries and archives (Flickr Commons, the Smithsonian, Europeana and more)  no key needed
  - Wellcome Collection (London): medicine, disease, the body, strange deaths;
    public-domain, CC0 and CC BY only                                             no key needed
  - Library of Congress: photos, prints and maps; only those it marks
    "no known restrictions on publication"                                        no key needed
  - Europeana: Europe's museums, libraries and archives, open licences only      free key: EUROPEANA_API_KEY
  - Smithsonian Open Access: CC0 only                                             free key: SMITHSONIAN_API_KEY
The last two are used only if their free key is in the GitHub Secrets; without it they are skipped.

Each result looks like a Commons picture (file, url, license, artist, page, name, desc, categories) plus
"date" and "source", so the same relevance rules and the same Gemini check apply to every picture.
A source that fails or is busy is simply skipped for the rest of the run: it never stops a video.
"""
import os
import re
import time

from .http import get_json

PER_SOURCE = 6          # results taken from each source per search
_off = set()            # sources that failed this run


def _years_text(*parts):
    return " ".join(str(p) for p in parts if p)


def _clip(s, n):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(s or ""))).strip()[:n]


# ---------------------------------------------------------------- the sources

def met(q):
    d = get_json("https://collectionapi.metmuseum.org/public/collection/v1/search",
                 {"q": q, "hasImages": "true"}, tries=2)
    out = []
    for oid in (d.get("objectIDs") or [])[:PER_SOURCE + 2]:
        o = get_json(f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{oid}", tries=2)
        if not o.get("isPublicDomain") or not (o.get("primaryImage") or o.get("primaryImageSmall")):
            continue
        kind = o.get("objectName") or o.get("classification") or ""
        out.append({
            "file": f"The Met: {_clip(o.get('title'), 90)} ({kind}) #{oid}",
            "url": o.get("primaryImage") or o.get("primaryImageSmall"),
            "license": "Public domain (CC0)", "artist": _clip(o.get("artistDisplayName"), 80) or "Unknown",
            "page": o.get("objectURL", ""), "name": _clip(o.get("title"), 150),
            "desc": _clip(_years_text(o.get("objectDate"), o.get("culture"), o.get("period"), o.get("country"),
                                      o.get("region"), o.get("medium"), kind), 400),
            "categories": "; ".join(t.get("term", "") for t in (o.get("tags") or []))[:500],
            "date": _years_text(o.get("objectDate"), o.get("objectBeginDate"), o.get("objectEndDate")),
            "source": "The Met",
        })
        if len(out) >= PER_SOURCE:
            break
    return out


def artic(q):
    d = get_json("https://api.artic.edu/api/v1/artworks/search", {
        "q": q, "limit": PER_SOURCE * 2,
        "fields": "id,title,image_id,is_public_domain,date_display,date_start,date_end,place_of_origin,"
                  "artist_display,medium_display,classification_title,term_titles,subject_titles,thumbnail"}, tries=2)
    iiif = (d.get("config") or {}).get("iiif_url") or "https://www.artic.edu/iiif/2"
    out = []
    for a in d.get("data") or []:
        if not a.get("is_public_domain") or not a.get("image_id"):
            continue
        th = a.get("thumbnail") or {}
        if th.get("width") and (th["width"] < 450 or th.get("height", 0) < 350):
            continue
        out.append({
            "file": f"Art Institute of Chicago: {_clip(a.get('title'), 90)} ({a.get('classification_title') or ''}) #{a['id']}",
            "url": f"{iiif}/{a['image_id']}/full/1686,/0/default.jpg",
            "license": "Public domain (CC0)", "artist": _clip(a.get("artist_display"), 80) or "Unknown",
            "page": f"https://www.artic.edu/artworks/{a['id']}", "name": _clip(a.get("title"), 150),
            "desc": _clip(_years_text(a.get("date_display"), a.get("place_of_origin"), a.get("medium_display"),
                                      th.get("alt_text")), 400),
            "categories": "; ".join((a.get("term_titles") or []) + (a.get("subject_titles") or []))[:500],
            "date": _years_text(a.get("date_display"), a.get("date_start"), a.get("date_end")),
            "source": "Art Institute of Chicago",
        })
    return out[:PER_SOURCE]


def cleveland(q):
    d = get_json("https://openaccess-api.clevelandart.org/api/artworks/",
                 {"q": q, "cc0": 1, "has_image": 1, "limit": PER_SOURCE}, tries=2)
    out = []
    for a in d.get("data") or []:
        im = (a.get("images") or {})
        best = im.get("print") or im.get("web") or {}
        if not best.get("url") or a.get("share_license_status", "CC0") != "CC0":
            continue
        out.append({
            "file": f"Cleveland Museum of Art: {_clip(a.get('title'), 90)} ({a.get('type') or ''}) #{a.get('id')}",
            "url": best["url"], "license": "Public domain (CC0)",
            "artist": _clip("; ".join(c.get("description", "") for c in a.get("creators") or []), 80) or "Unknown",
            "page": a.get("url", ""), "name": _clip(a.get("title"), 150),
            "desc": _clip(_years_text(a.get("creation_date"), "; ".join(a.get("culture") or []), a.get("technique"),
                                      a.get("description")), 400),
            "categories": _clip(_years_text(a.get("type"), a.get("department")), 500),
            "date": _years_text(a.get("creation_date"), a.get("creation_date_earliest"), a.get("creation_date_latest")),
            "source": "Cleveland Museum of Art",
        })
    return out


OV_LICENSE = {"cc0": "CC0", "pdm": "Public domain", "by": "CC BY", "by-sa": "CC BY-SA"}


def openverse(q):
    d = get_json("https://api.openverse.org/v1/images/",
                 {"q": q, "license": "cc0,pdm,by,by-sa", "page_size": PER_SOURCE * 2, "mature": "false"}, tries=2)
    out = []
    for a in d.get("results") or []:
        if (a.get("source") or "").startswith("wikimedia"):
            continue  # already searched on Commons directly, with better details
        if a.get("width") and (a["width"] < 450 or (a.get("height") or 0) < 350):
            continue
        lic = OV_LICENSE.get(a.get("license"))
        if not lic or not a.get("url"):
            continue
        ver = f" {a['license_version']}" if a.get("license_version") and a.get("license") in ("by", "by-sa") else ""
        out.append({
            "file": f"Openverse/{a.get('source', '')}: {_clip(a.get('title'), 90)} #{a.get('id', '')[:8]}",
            "url": a["url"], "license": lic + ver, "artist": _clip(a.get("creator"), 80) or "Unknown",
            "page": a.get("foreign_landing_url", ""), "name": _clip(a.get("title"), 150),
            "desc": _clip(a.get("description") or "", 400),
            "categories": "; ".join(t.get("name", "") for t in a.get("tags") or [])[:500],
            "date": "", "source": f"Openverse ({a.get('source', '')})",
        })
    return out[:PER_SOURCE]


def _rights(url):
    u = (url or "").lower()
    if "publicdomain/mark" in u:
        return "Public domain"
    if "publicdomain/zero" in u:
        return "CC0"
    m = re.search(r"licenses/(by(?:-sa)?)/([\d.]+)", u)
    return f"CC {m.group(1).upper()} {m.group(2)}" if m else None


def europeana(q):
    key = os.environ.get("EUROPEANA_API_KEY")
    if not key:
        return []
    d = get_json("https://api.europeana.eu/record/v2/search.json", {
        "wskey": key, "query": q, "qf": "TYPE:IMAGE", "reusability": "open", "media": "true",
        "thumbnail": "true", "rows": PER_SOURCE * 2, "profile": "standard"}, tries=2)
    out = []
    for a in d.get("items") or []:
        lic = _rights((a.get("rights") or [""])[0])
        url = (a.get("edmIsShownBy") or a.get("edmPreview") or [None])[0]
        if not lic or not url:
            continue
        title = (a.get("title") or [""])[0]
        out.append({
            "file": f"Europeana: {_clip(title, 90)} ({(a.get('dataProvider') or [''])[0][:40]})",
            "url": url, "license": lic, "artist": _clip((a.get("dcCreator") or [""])[0], 80) or "Unknown",
            "page": a.get("guid", ""), "name": _clip(title, 150),
            "desc": _clip(" ".join(a.get("dcDescription") or []), 400),
            "categories": _clip("; ".join(c.get("def", "") for c in a.get("edmConceptLabel") or []
                                          if isinstance(c, dict)), 500),
            "date": " ".join(a.get("year") or []), "source": "Europeana",
        })
    return out[:PER_SOURCE]


def smithsonian(q):
    key = os.environ.get("SMITHSONIAN_API_KEY")
    if not key:
        return []
    d = get_json("https://api.si.edu/openaccess/api/v1.0/search",
                 {"q": f'{q} AND online_media_type:"Images"', "rows": PER_SOURCE * 2, "api_key": key}, tries=2)
    out = []
    for r in (d.get("response") or {}).get("rows") or []:
        c = r.get("content") or {}
        dn = c.get("descriptiveNonRepeating") or {}
        media = [m for m in (dn.get("online_media") or {}).get("media", [])
                 if (m.get("usage") or {}).get("access") == "CC0" and m.get("content")]
        if not media:
            continue
        url = media[0]["content"]
        if "ids.si.edu" in url and "max=" not in url:
            url += "&max=2160"
        ix = c.get("indexedStructured") or {}
        ft = c.get("freetext") or {}
        out.append({
            "file": f"Smithsonian: {_clip(r.get('title'), 90)} ({dn.get('data_source', '')[:40]})",
            "url": url, "license": "CC0",
            "artist": _clip("; ".join(x.get("content", "") for x in ft.get("name", [])), 80) or "Unknown",
            "page": dn.get("record_link", ""), "name": _clip(r.get("title"), 150),
            "desc": _clip(" ".join(x.get("content", "") for x in ft.get("notes", [])), 400),
            "categories": _clip("; ".join((ix.get("topic") or []) + (ix.get("place") or [])), 500),
            "date": " ".join((ix.get("date") or []) + [x.get("content", "") for x in ft.get("date", [])]),
            "source": "Smithsonian",
        })
    return out[:PER_SOURCE]


WELLCOME_OK = {"pdm": "Public domain", "cc-0": "CC0", "cc-by": "CC BY 4.0"}


def wellcome(q):
    d = get_json("https://api.wellcomecollection.org/catalogue/v2/images", {
        "query": q, "pageSize": PER_SOURCE * 2, "locations.license": ",".join(WELLCOME_OK),
        "include": "source.contributors,source.subjects,source.genres"}, tries=2)
    out = []
    for a in d.get("results") or []:
        loc = next((l for l in a.get("locations") or [] if (l.get("license") or {}).get("id") in WELLCOME_OK), None)
        if not loc or "info.json" not in (loc.get("url") or ""):
            continue
        src = a.get("source") or {}
        title = _clip(src.get("title"), 150)
        out.append({
            "file": f"Wellcome Collection: {_clip(title, 90)} #{a.get('id', '')}",
            "url": loc["url"].replace("info.json", "full/1600,/0/default.jpg"),
            "license": WELLCOME_OK[loc["license"]["id"]],
            "artist": _clip("; ".join(c.get("agent", {}).get("label", "") for c in src.get("contributors") or []), 80)
                      or "Wellcome Collection",
            "page": f"https://wellcomecollection.org/works/{src.get('id', '')}", "name": title,
            "desc": _clip("; ".join(g.get("label", "") for g in src.get("genres") or []), 400),
            "categories": "; ".join(x.get("label", "") for x in src.get("subjects") or [])[:500],
            "date": title, "source": "Wellcome Collection",
        })
    return out[:PER_SOURCE]


def _text(v):
    if isinstance(v, list):
        return " ".join(_text(x) for x in v)
    return str(v or "")


def loc(q):
    d = get_json("https://www.loc.gov/pictures/search/", {"q": q, "fo": "json", "c": PER_SOURCE * 2}, tries=2)
    out = []
    for r in d.get("results") or []:
        link = (r.get("links") or {}).get("item") or ""
        if not link:
            continue
        try:  # the search answer has no rights field: read each picture's own record
            item = get_json(link.rstrip("/") + "/", {"fo": "json"}, tries=1)
        except Exception:
            continue
        it = item.get("item") or item
        rights = _text(it.get("rights_advisory") or it.get("rights_information") or it.get("rights")).lower()
        if "no known restrictions" not in rights and "public domain" not in rights:
            continue
        im = r.get("image") or {}
        url = im.get("full") or im.get("alt") or ""
        if url.startswith("//"):
            url = "https:" + url
        if not url:
            continue
        out.append({
            "file": f"Library of Congress: {_clip(r.get('title'), 90)} #{r.get('pk', '')}",
            "url": url, "license": "Public domain (no known restrictions)",
            "artist": _clip(r.get("creator"), 80) or "Unknown", "page": link, "name": _clip(r.get("title"), 150),
            "desc": _clip(_text(it.get("summary") or it.get("notes")), 400),
            "categories": _clip(_text(it.get("subjects") or r.get("subjects")), 500),
            "date": _clip(_text(r.get("created_published_date") or it.get("date")), 80),
            "source": "Library of Congress",
        })
        if len(out) >= PER_SOURCE:
            break
    return out


THIRD_PARTY = re.compile(r"©|\(c\)\s*\d{4}|copyright|getty|\bap photo|reuters|all rights reserved", re.I)


def nasa(q):
    d = get_json("https://images-api.nasa.gov/search", {"q": q, "media_type": "image", "page_size": PER_SOURCE * 2},
                 tries=2)
    out = []
    for it in ((d.get("collection") or {}).get("items") or []):
        data = (it.get("data") or [{}])[0]
        nid = data.get("nasa_id")
        thumb = next((l.get("href") for l in it.get("links") or [] if l.get("rel") == "preview"), "")
        if not nid or not thumb:
            continue
        who = " ".join(str(data.get(k, "")) for k in ("photographer", "secondary_creator", "description"))
        if THIRD_PARTY.search(who):
            continue  # not NASA's own picture: may be copyrighted
        url = re.sub(r"~(thumb|small|medium)\.(jpg|png)$", "~large.jpg", thumb)
        out.append({
            "file": f"NASA: {_clip(data.get('title'), 90)} #{nid}",
            "url": url, "license": "Public domain (NASA)",
            "artist": _clip(data.get("photographer") or data.get("secondary_creator") or
                            f"NASA{'/' + data['center'] if data.get('center') else ''}", 80),
            "page": f"https://images.nasa.gov/details/{nid}", "name": _clip(data.get("title"), 150),
            "desc": _clip(data.get("description"), 400),
            "categories": "; ".join(data.get("keywords") or [])[:500],
            "date": str(data.get("date_created", ""))[:10],
            "source": "NASA",
        })
    return out[:PER_SOURCE]


SOURCES = [("NASA", nasa), ("The Met", met), ("Art Institute of Chicago", artic), ("Cleveland Museum of Art", cleveland),
           ("Openverse", openverse),
           ("Wellcome Collection", wellcome), ("Library of Congress", loc), ("Europeana", europeana), ("Smithsonian", smithsonian)]


def _ordered():
    """Space videos: NASA and the Smithsonian (Air and Space Museum) first; other topics: museums first."""
    try:
        import config
        topic = config.TOPIC
    except Exception:
        topic = ""
    if topic == "space":
        first = ["NASA", "Smithsonian", "Europeana", "Openverse"]
    else:
        first = ["Europeana", "Smithsonian", "The Met", "Openverse"]
    return sorted(SOURCES, key=lambda s: first.index(s[0]) if s[0] in first else len(first))


def search(q, deadline=None):
    """Search every source that is working, until `deadline` (time.time() value) passes."""
    out, seen = [], set()
    for name, fn in _ordered():
        if name in _off or (deadline and time.time() > deadline):
            continue
        try:
            for x in fn(q):
                if x["url"] not in seen:
                    seen.add(x["url"])
                    out.append(dict(x, _from="extra"))
        except Exception as e:
            _off.add(name)
            print(f"  ! {name} picture search unavailable ({str(e)[:80]}): skipped for this video")
    return out


def active():
    """Names of the sources that will be used (for the log)."""
    keyed = {"Europeana": "EUROPEANA_API_KEY", "Smithsonian": "SMITHSONIAN_API_KEY"}
    return [n for n, _ in SOURCES if n not in _off and (n not in keyed or os.environ.get(keyed[n]))]


# ---------------------------------------------------------------- dates

CENTURY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)[\s-]+century\b", re.I)
DECADES = re.compile(r"\b(1[0-9]\d)0s\b")
YEAR4 = re.compile(r"(?<![\d.,])(1[0-9]\d\d|20[0-2]\d)(?![\d.,]|px)")


def spans(text):
    """Year ranges mentioned in a picture's details: "1786" -> (1786, 1786), "18th century" -> (1700, 1799),
    "1780s" -> (1780, 1789)."""
    t = str(text or "")
    out = [(int(y), int(y)) for y in YEAR4.findall(t)]
    out += [((int(c) - 1) * 100, (int(c) - 1) * 100 + 99) for c in CENTURY.findall(t) if 1 <= int(c) <= 21]
    out += [(int(d) * 10, int(d) * 10 + 9) for d in DECADES.findall(t)]
    return out


def era_fit(x, era, slack=60):
    """True: the picture is dated within the era (give or take `slack` years); False: it is dated, but
    outside it; None: no date found in its details."""
    if not era:
        return None
    lo, hi = era
    found = spans(" ".join(str(x.get(k, "")) for k in ("date", "name", "desc", "file", "categories")))
    if not found:
        return None
    return any(a <= hi + slack and b >= lo - slack for a, b in found)
