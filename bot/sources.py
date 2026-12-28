"""
Gather as many independent sources as practical for one topic, so every claim can be cross-checked:

  1. the English Wikipedia article (the starting point only)
  2. the independent websites that article cites (museums, universities, archives, news, government)
  3. the same subject's Wikipedia articles in other languages (different editors, often different
     national perspectives)
  4. the independent websites THOSE articles cite (a second, separate pool of references)
  5. scholarly papers about the subject (abstracts from OpenAlex, a free index of academic research)

All Wikipedia articles together count as ONE source for the two-source rule (see script.py).
"""
import os
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from .http import get_json, session

WP = "https://{lang}.wikipedia.org/w/api.php"
OTHER_LANGS = ["de", "fr", "es", "it", "pl", "nl", "ru", "pt", "ja", "zh"]

# Paywalled, catalogue-only, social media or otherwise unreadable sites.
SKIP_DOMAINS = (
    "wikipedia.org", "wikimedia.org", "wikidata.org", "books.google", "google.com", "jstor.org",
    "doi.org", "worldcat.org", "isbn", "amazon.", "archive.org/details", "youtube.com", "facebook.com",
    "twitter.com", "x.com/", "instagram.com", "findagrave", "ancestry.", "newspapers.com", "proquest",
    "ebscohost", "sciencedirect", "springer.com", "tandfonline", "wiley.com", "academia.edu", "imdb.com",
    "pinterest", "reddit.com", "tiktok.com", "quora.com", "dnb.de", "viaf.org", "id.loc.gov",
    "catalogue.bnf.fr", "openlibrary.org", "goodreads", "geohack", "toolforge.org",
    # ticket, film-promo and shop pages, and library catalogue records: no history in them
    "fandango.", "rottentomatoes.", "metacritic.", "letterboxd.", "boxofficemojo.", "dramaticpublishing.",
    "d-nb.info", "aleph.", "swb.bsz-bw.de", "/opac", "catalog.", "catalogue.", "sudoc.", "copac.",
    "ebay.", "etsy.", "walmart.", "fnac.", "decitre.", "bol.com",
)


def _keywords(title):
    words = [w.lower() for w in re.findall(r"[^\W\d_]{4,}", title)]
    return words or [title.lower()]


def _relevant(text, keys):
    t = text.lower()
    hits = sum(1 for k in keys if k in t)
    return hits >= max(1, (len(keys) + 1) // 2)


def _page_text(url):
    r = session.get(url, timeout=20, headers={"Accept": "text/html"})
    if r.status_code != 200 or "html" not in r.headers.get("Content-Type", ""):
        return None
    soup = BeautifulSoup(r.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]):
        tag.decompose()
    paras = [p.get_text(" ", strip=True) for p in soup.find_all(["p", "li", "blockquote", "td"])]
    text = "\n".join(p for p in paras if len(p) > 60)
    title = (soup.title.get_text(strip=True) if soup.title else urlparse(url).netloc)[:120]
    return title, text


def _extlinks(lang, title):
    d = get_json(WP.format(lang=lang), {"action": "query", "format": "json", "prop": "extlinks",
                                         "ellimit": 300, "redirects": 1, "titles": title})
    page = next(iter(d["query"]["pages"].values()))
    return [l["*"] for l in page.get("extlinks", [])]


# Cited websites are read strongest first: research, space agencies, universities, museums, archives and
# government; then established newspapers and magazines; then everything else.
STRONG = re.compile(r"(^|\.)(nasa\.gov|esa\.int|eso\.org|noirlab\.edu|stsci\.edu|jaxa\.jp|cnes\.fr|dlr\.de|"
                    r"caltech\.edu|harvard\.edu|si\.edu|loc\.gov|archives\.gov|nationalarchives\.gov\.uk|"
                    r"britishmuseum\.org|metmuseum\.org|rmg\.co\.uk|doi\.org|arxiv\.org|jstor\.org|nature\.com|"
                    r"science\.org|sciencedirect\.com|springer\.com|link\.springer\.com|wiley\.com|"
                    r"cambridge\.org|oup\.com|tandfonline\.com|iop\.org|aanda\.org|aas\.org|pnas\.org|"
                    r"ncbi\.nlm\.nih\.gov|europeana\.eu|bl\.uk|gallica\.bnf\.fr|unesco\.org)$|"
                    r"\.(edu|gov|mil|museum)$|\.(ac|edu|gov|gouv)\.[a-z]{2}$|(^|\.)(museum|archive|archiv|"
                    r"musee|museo)[a-z.-]*\.", re.I)
PRESS = re.compile(r"(^|\.)(bbc\.co\.uk|bbc\.com|reuters\.com|apnews\.com|nytimes\.com|theguardian\.com|"
                   r"washingtonpost\.com|nationalgeographic\.com|smithsonianmag\.com|scientificamerican\.com|"
                   r"newscientist\.com|britannica\.com|history\.com|economist\.com|ft\.com|lemonde\.fr|"
                   r"spiegel\.de|time\.com|theatlantic\.com|npr\.org|pbs\.org|skyandtelescope\.org|"
                   r"astronomy\.com|space\.com|planetary\.org)$", re.I)


def tier(url):
    dom = urlparse(url).netloc.lower().replace("www.", "")
    return 0 if STRONG.search(dom) else 1 if PRESS.search(dom) else 2


TIER_LABEL = {0: "research, agency, university, museum or archive", 1: "established newspaper or magazine",
              2: "independent website"}


def cited_pages(links, keys, seen_domains, want, label, max_tries=30):
    """Fetch readable, on-topic pages from a list of cited links (one per website), strongest first."""
    out, tries = [], 0
    links = sorted(links, key=tier)  # stable: keeps the article's order within each group
    for url in links:
        if len(out) >= want or tries >= max_tries:
            break
        if not url.startswith("http") or any(s in url.lower() for s in SKIP_DOMAINS):
            continue
        dom = urlparse(url).netloc.lower().replace("www.", "")
        if dom in seen_domains:
            continue
        tries += 1
        try:
            got = _page_text(url)
        except Exception:
            continue
        if not got:
            continue
        name, text = got
        if len(text) < 1000 or not _relevant(text, keys):
            continue
        seen_domains.add(dom)
        kind = TIER_LABEL[tier(url)] if label == "independent website" else label
        out.append({"name": f"{name} ({dom})", "url": url, "text": text[:5000], "kind": kind})
    return out


def other_language_articles(title, want=4):
    d = get_json(WP.format(lang="en"), {"action": "query", "format": "json", "prop": "langlinks",
                                         "lllimit": 500, "redirects": 1, "titles": title, "llprop": "url"})
    page = next(iter(d["query"]["pages"].values()))
    links = {l["lang"]: l for l in page.get("langlinks", [])}
    out = []
    for lang in OTHER_LANGS:
        if lang not in links or len(out) >= want:
            continue
        ll = links[lang]
        try:
            e = get_json(WP.format(lang=lang), {"action": "query", "format": "json", "prop": "extracts",
                                                "explaintext": 1, "redirects": 1, "titles": ll["*"]})
            text = next(iter(e["query"]["pages"].values())).get("extract", "")
        except Exception:
            continue
        if len(text) > 1500:
            out.append({"name": f"{lang.upper()} Wikipedia: {ll['*']}", "url": ll.get("url", ""),
                        "text": text[:4000], "kind": "Wikipedia (other language)",
                        "_lang": lang, "_title": ll["*"]})
    return out


def scholarly(title, want=3):
    """Abstracts of academic papers about the subject (OpenAlex). Free key: OPENALEX_API_KEY."""
    params = {"search": title, "filter": "has_abstract:true", "per_page": 15,
              "select": "id,display_name,publication_year,abstract_inverted_index,primary_location,doi"}
    if os.environ.get("OPENALEX_API_KEY"):
        params["api_key"] = os.environ["OPENALEX_API_KEY"]
    d = get_json("https://api.openalex.org/works", params, tries=2)
    keys, out = _keywords(title), []
    for w in d.get("results", []):
        inv = w.get("abstract_inverted_index") or {}
        pos = sorted((i, word) for word, idxs in inv.items() for i in idxs)
        abstract = " ".join(word for _, word in pos)
        if len(abstract) < 400 or not _relevant(w.get("display_name", "") + " " + abstract, keys):
            continue
        venue = ((w.get("primary_location") or {}).get("source") or {}).get("display_name") or "journal"
        out.append({"name": f"{w['display_name']} ({venue}, {w.get('publication_year')})",
                    "url": w.get("doi") or w["id"], "text": abstract[:3000], "kind": "scholarly paper (abstract)"})
        if len(out) >= want:
            break
    return out


def gather(article):
    """Returns a list of sources, strongest first: scholarly papers, then research/agency/university/museum
    websites, newspapers, other websites, and Wikipedia (all languages) last. Wikipedia is where the
    search starts, not the best source."""
    keys = _keywords(article["title"])
    sources = [{"name": f"Wikipedia: {article['title']}", "url": article["url"],
                "text": article["text"], "kind": "Wikipedia (English)"}]
    seen = set()

    def step(name, fn):
        try:
            got = fn()
            print(f"       {name}: {len(got)}")
            return got
        except Exception as e:
            print(f"       {name}: failed ({e})")
            return []

    sources += step("sites cited by English Wikipedia",
                    lambda: cited_pages(_extlinks("en", article["title"]), keys, seen, 7, "independent website"))
    langs = step("other-language Wikipedia articles", lambda: other_language_articles(article["title"]))
    sources += langs
    foreign_links = []
    for l in langs:
        try:
            foreign_links += _extlinks(l["_lang"], l["_title"])
        except Exception:
            pass
    sources += step("sites cited by other-language Wikipedias",
                    lambda: cited_pages(foreign_links, keys, seen, 4, "independent website"))
    sources += step("scholarly papers", lambda: scholarly(article["title"]))
    for s in sources:
        s.pop("_lang", None)
        s.pop("_title", None)
    rank = {"scholarly paper (abstract)": 0, TIER_LABEL[0]: 1, TIER_LABEL[1]: 2, TIER_LABEL[2]: 3}
    sources.sort(key=lambda s: rank.get(s["kind"], 4 if s["kind"].startswith("Wikipedia") else 3))
    return sources


def independent_count(sources):
    return sum(1 for s in sources if not s["kind"].startswith("Wikipedia"))


def counted(sources):
    """Sources as they count for the minimums: every Wikipedia article (any language) together counts as
    ONE, because they often copy each other."""
    ind = independent_count(sources)
    return ind + (1 if len(sources) > ind else 0)


def enough(sources, min_total, min_independent):
    return counted(sources) >= min_total and independent_count(sources) >= min_independent


def summary(sources):
    kinds = {}
    for s in sources:
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    return ", ".join(f"{n} {k}" for k, n in kinds.items())


def as_prompt(sources, budget=60000):
    """Numbered sources for a prompt, trimmed to about `budget` characters in total so Gemini answers
    quickly. Every source gets an equal share (short sources pass their unused share on), so Wikipedia
    doesn't drown out the others."""
    if not sources:
        return ""
    share, left, n = {}, budget, len(sources)
    for i in sorted(range(n), key=lambda i: len(sources[i]["text"])):
        share[i] = min(len(sources[i]["text"]), left // max(1, n - len(share)))
        left -= share[i]
    texts = [s["text"][:share[i]] for i, s in enumerate(sources)]
    return "\n\n".join(f"=== SOURCE [{i + 1}] {s['name']} — type: {s['kind']} ===\n{t}"
                       for i, (s, t) in enumerate(zip(sources, texts)))
