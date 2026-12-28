"""
Pick an unused obscure topic, gather several sources, then write a script where every claim is
cross-checked. Claims only one source supports are cut or attributed; disputed claims are said
to be disputed out loud. Topics that can't be verified are skipped.
"""
import json
import re

import config
from . import llm, sources, wiki


def _norm(t):
    return re.sub(r"[^a-z0-9]", "", t.lower())


def _mentions(text, title):
    """True if `title` appears as a whole phrase in `text` (case-insensitive)."""
    t = title.split(" (")[0].strip()
    return len(t) >= 6 and re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", text, re.I) is not None


LIVING = re.compile(r"\((?:[^()]*;\s*)?born\s+(?:\d|[A-Z][a-z]+ \d|c\.)", re.I)


def is_living_person(art):
    """Wikipedia opens a living person's article with '(born 12 May 1950)': skip those."""
    return bool(LIVING.search(art["text"][:400]))


def same_subject(art, covered):
    """Catch the same story under a different article name, e.g. 'Emu War' vs the officer who led it.
    Rejects a candidate whose opening paragraphs name an already-used topic, or whose title is named
    in the opening paragraphs of a topic already used. Returns the clashing used topic, or None."""
    lead = art["text"][:1500]
    for u, l in covered.items():
        if _mentions(lead, u) or (l and _mentions(l, art["title"])):
            return u
    return None


STYLES = {
    "complex": ("Prefer COMPLEX topics: contested events with many conflicting accounts, rival "
                "explanations or numbers that historians still argue over, that need careful weighing."),
    "simple": ("Prefer STRAIGHTFORWARD topics: well-documented events with one clear storyline, where "
               "the sources mostly agree on what happened, when and why. Still obscure and gripping."),
}


def candidates(used, forced=None, covered=None, style=None, backlog=None, length="a 50-second story"):
    """Yield Wikipedia articles to try, best first. Never yields a topic already used or rejected,
    or one that is really the same story under a different name. `style` ("complex"/"simple") steers
    the choice; `backlog` entries (pre-researched topics of that style) are tried first."""
    covered = covered or {}
    used_norm = {_norm(u) for u in used}
    if forced:
        art = wiki.article(forced)
        if not art:
            raise SystemExit(f"No Wikipedia article found for '{forced}'")
        yield art
        return
    for b in backlog or []:
        if _norm(b["title"]) in used_norm:
            continue
        art = wiki.article(b["title"])
        if art and _norm(art["title"]) not in used_norm and not same_subject(art, covered):
            used_norm.add(_norm(art["title"]))
            print(f"     (from the topic backlog: {art['title']})")
            yield art
    recent = ", ".join(used[-150:]) or "none yet"
    steer = STYLES.get(style, "")
    for round_ in range(3):
        ideas = llm.ask_json(f"""
You find topics for a YouTube Shorts channel about {config.NICHE}.
Suggest 10 topics. Each MUST be the exact title of an existing English Wikipedia article that is
well documented and well referenced (many independent citations), with enough detail for
{length}. {steer} Prefer genuinely surprising, specific stories (a single event, person, or object)
over broad subjects. Remarkable PEOPLE count too: lesser-known historical figures who accomplished extraordinary
feats (explorers, survivors, inventors, scientists, physicians, soldiers, spies, rebels, escape
artists, record-breakers) whose achievement is the story. Make roughly a third of your suggestions
such people. They must have died at least 25 years ago: no living people.
Do NOT shy away from dark material: grisly, macabre, disturbing, uncomfortable
or utterly insane events (massacres, executions, plagues, disasters, strange deaths, medical horrors,
cruel experiments, mass manias) are welcome and often make the best stories. Avoid famous topics
everyone knows, sexual content, anything from the last 25 years, and topics that are mostly legend
or folklore.
Mix eras and continents. Already used (do NOT repeat): {recent}

Return JSON: {{"topics": [{{"wikipedia_title": "...", "why_interesting": "..."}}]}}
""", temperature=1.0 + 0.1 * round_)
        for t in ideas.get("topics", []):
            title = t.get("wikipedia_title", "").strip()
            if not title or _norm(title) in used_norm:
                continue
            art = wiki.article(title)
            if art and _norm(art["title"]) not in used_norm and len(art["text"]) > 2500:
                used_norm.add(_norm(art["title"]))
                if is_living_person(art):
                    print(f"  - Skipping '{art['title']}': a living person.")
                    continue
                clash = same_subject(art, covered)
                if clash:
                    print(f"  - Skipping '{art['title']}': same story as '{clash}', which was already covered.")
                    continue
                yield art


FACT_RULES = """
FACT RULES (most important — the channel's reputation depends on these):
- Use ONLY facts found in the numbered SOURCES. Never add anything from your own memory.
- ALL Wikipedia articles (any language) together count as ONE source, because they often copy
  each other. A claim may be stated plainly only if it is supported by AT LEAST TWO independent
  sources, and at least one of them must NOT be Wikipedia (an independent website or a scholarly paper).
- Weigh sources by quality: scholarly papers, museums, archives, universities and government
  sources count for more than popular websites, blogs or listicles. Never let a single popular
  website override several stronger sources.
- Wikipedia is where the research starts, not the best source. Each source's type is shown next to
  it: research, agency, university, museum or archive sources count most, then established
  newspapers and magazines, then other websites. When Wikipedia and a stronger source differ, follow
  the stronger source, and say so if the difference matters.
- Stay neutral. Report what the sources say; do not add your own opinion or modern political spin,
  and do not pick a side in a genuine debate. Describe the range ("most sources say X, but some
  historians argue Y") and, where useful, who holds each view.
- A detail found in only one source must either be cut, or be clearly attributed in the narration
  ("according to one account", "one report claims").
- If sources DISAGREE (different numbers, dates, causes, outcomes) or any source says something is
  disputed, uncertain, legendary or a myth, the narration MUST say so plainly — e.g.
  "accounts differ on how many died — somewhere between X and Y", "historians still debate whether…",
  "the story is often told, but there's no proof it happened". Never present a disputed claim as fact.
- Popular myths that the sources debunk can be used as a hook, but the script must debunk them.
"""


NUM_WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight"]


def plan_series(srcs):
    """Decide whether the story fits in one Short or needs Part 1, Part 2…"""
    plan = llm.ask_json(f"""
You plan videos for a YouTube Shorts history channel. Each Short is about
{config.TARGET_WORDS_MIN}-{config.TARGET_WORDS_MAX} words of narration (under a minute).

Read the SOURCES and decide the MINIMUM number of Shorts (1 to {config.MAX_PARTS}) needed to tell this
story accurately — including any important disputes or competing accounts — without rushing or
oversimplifying. Prefer 1 whenever the story fits. Never pad: only use more parts if cutting would
leave out something important or make the story misleading.

If more than one part: split at natural turning points, in chronological order. Every part must
have its own payoff, and every part except the last should end on a genuine (true) cliffhanger.

{sources.as_prompt(srcs)}

Return JSON: {{"parts_needed": 1, "reason": "...", "series_title": "max 55 characters, truthful",
"parts": [{{"focus": "what this part covers", "must_cover": ["..."], "ends_on": "the payoff or cliffhanger"}}]}}
""", temperature=0.4)
    parts = plan.get("parts") or [{"focus": "the whole story", "must_cover": [], "ends_on": ""}]
    plan["parts"] = parts[: config.MAX_PARTS]
    return plan


def write_part(srcs, plan, i, previous):
    """Write + fact-check one part. Returns (script, None) or (None, reasons)."""
    src_text = sources.as_prompt(srcs)
    n = len(plan["parts"])
    part = plan["parts"][i]
    if n == 1:
        series_ctx = "This is a single, standalone Short."
    else:
        before = "\n".join(f"PART {k + 1}: {t}" for k, t in enumerate(previous)) or "(none yet)"
        series_ctx = f"""This is PART {i + 1} OF {n} of a series called "{plan.get('series_title', '')}".
Series plan: {json.dumps(plan['parts'], ensure_ascii=False)}
THIS PART covers: {part['focus']}. Must cover: {', '.join(part.get('must_cover', []))}.
It should end on: {part.get('ends_on', '')}
Narration of earlier parts (do not repeat it, except a one-sentence recap):
{before}
{"Open with a one-sentence recap hook that works for someone who missed earlier parts." if i > 0 else ""}"""

    draft = llm.ask_json(f"""
You write narration for a faceless YouTube Shorts history channel called "{config.CHANNEL_NAME}".
{series_ctx}
{FACT_RULES}
Style rules:
- First sentence is the hook: a surprising, concrete (and true) claim. Max 14 words.
- If the topic is a PERSON, open on their feat, not their birth, and tell it as a story.
- {config.TARGET_WORDS_MIN}-{config.TARGET_WORDS_MAX} words total, short punchy sentences, plain spoken English,
  vivid. Tell dark and grisly events honestly: don't sanitise or skip what happened, but state the
  facts plainly instead of dwelling on gore for shock. No emojis, hashtags, or stage directions.
- Write numbers and years so a voice reads them naturally.
- Build to a twist, payoff or cliffhanger at the end. No sign-off; one is added automatically.
  Do not say "part one" etc. — that is added automatically.
- Split into 5-7 "beats" (1-2 sentences each); each beat gets one picture. For each beat give
  "image_search": 2-5 words to search Wikimedia Commons for a real historical picture of it.

Also:
- "title": max 55 characters, curiosity-driven but truthful, no hashtags, no part number.
- "description": 2-3 sentences. If anything is disputed, mention it here too.
- "tags": 8-12 lowercase tags.
- "claims": EVERY factual claim in the narration, with the source numbers that support it and a
  status: "confirmed" (2+ independent sources agree, at least one not Wikipedia), "attributed"
  (one source, attributed in narration) or "disputed" (sources disagree / contested — narration says so).

{src_text}

Return JSON: {{"title": "...", "beats": [{{"text": "...", "image_search": "..."}}], "description": "...",
"tags": ["..."], "claims": [{{"claim": "...", "sources": [1, 2], "status": "confirmed", "note": ""}}]}}
""", temperature=0.7)
    llm.need(draft, "beats")

    check = llm.ask_json(role="check", prompt=f"""
You are a strict, independent fact-checker for a history channel. Check the SCRIPT against the
numbered SOURCES, claim by claim. Do not trust the writer's "claims" list — verify it yourself.
{FACT_RULES}
For every factual claim in the narration, list which sources truly support it, and whether any
source contradicts it. Then rewrite only the beats that break the rules (keep good beats exactly as
they are, same number of beats, same "image_search" values, similar length). Fix the title and
description if they are misleading or state disputed things as fact.

Set "verdict" to "pass" if your fixed version follows every rule, or "fail" if this can't be told
honestly in under a minute with these sources (e.g. almost everything is single-source).
If "fail", fill "fail_reasons" with the specific problems: which key claims lack independent support,
which sources contradict each other and how, or what is only legend/hearsay. Be concrete (names,
numbers, source numbers).

Context: {series_ctx.splitlines()[0]}

SCRIPT:
{json.dumps(draft, ensure_ascii=False)}

{src_text}

Return JSON: {{"verdict": "pass", "fail_reasons": [], "fixes_made": ["..."], "title": "...", "description": "...",
"beats": [{{"text": "...", "image_search": "..."}}],
"claims": [{{"claim": "...", "sources": [1, 3], "status": "confirmed|attributed|disputed", "note": "..."}}]}}
""", temperature=0.1)
    llm.need(check, "verdict")

    if check.get("verdict") != "pass" or not check.get("beats") or len(check["beats"]) < 3:
        return None, check.get("fail_reasons") or check.get("fixes_made") or ["no reason given"]

    title = (check.get("title") or draft["title"]).strip().strip('"')[:70]
    if n > 1:
        title = f"{title} (Part {i + 1}/{n})"
    s = {
        "title": title,
        "description": check.get("description") or draft["description"],
        "tags": draft.get("tags", []),
        "beats": check["beats"],
        "claims": check.get("claims") or draft.get("claims", []),
        "fact_check_notes": check.get("fixes_made", []),
        "part": i + 1,
        "parts_total": n,
        "series_title": plan.get("series_title", "") if n > 1 else "",
    }
    if n > 1 and i > 0:  # part 1 opens straight on its hook; the title already says "Part 1/N"
        s["beats"].insert(0, {"text": f"Part {NUM_WORDS[i]}.", "image_search": "", "intro": True})
    outro = config.OUTRO_LINE if i == n - 1 else config.NEXT_PART_LINE.format(next=NUM_WORDS[i + 1])
    s["beats"].append({"text": outro, "image_search": "", "outro": True})
    return s, None


class NoTopic(RuntimeError):
    def __init__(self, skipped):
        super().__init__("No topic passed the sourcing and fact-check rules this run. Try again later.")
        self.skipped = skipped


def make(used, forced=None, covered=None):
    """Try topics until one passes sourcing + fact-check.
    Returns (list_of_part_scripts, article, skipped_topics). A single Short is a list of one."""
    skipped = []

    def skip(art, srcs, reason, details):
        skipped.append({"title": art["title"], "url": art["url"], "reason": reason, "details": details,
                        "source_count": len(srcs), "source_mix": sources.summary(srcs),
                        "sources": [{"name": x["name"], "url": x["url"]} for x in srcs]})

    try:
        return _make(used, forced, covered, skipped, skip)
    except llm.AIUnavailable as e:  # the topic being worked on stays in the pool
        e.skipped = skipped
        raise


def _make(used, forced, covered, skipped, skip):
    for tries, art in enumerate(candidates(used, forced, covered)):
        if tries >= config.MAX_TOPIC_ATTEMPTS:
            break
        print(f"     trying: {art['title']}")
        srcs = sources.gather(art)
        print(f"     sources found: {len(srcs)}  ({sources.summary(srcs)})")
        if not sources.enough(srcs, config.MIN_SOURCES, config.MIN_INDEPENDENT_SOURCES):
            print("     -> not enough independent sources, skipping")
            if forced:
                print("     (forced topic: continuing anyway, but double-check this one)")
            else:
                skip(art, srcs, "Not enough sources",
                     [f"Found {len(srcs)} readable sources, {sources.independent_count(srcs)} independent "
                      f"(need {config.MIN_SOURCES}, incl. {config.MIN_INDEPENDENT_SOURCES} independent)."])
                continue
        plan = plan_series(srcs)
        n = len(plan["parts"])
        print(f"     plan: {n} part(s) — {plan.get('reason', '')}")
        parts, previous, failed = [], [], None
        for i in range(n):
            s, why = write_part(srcs, plan, i, previous)
            if not s:  # one retry per part
                s, why = write_part(srcs, plan, i, previous)
            if not s:
                failed = [f"Part {i + 1} of {n}: {w}" if n > 1 else w for w in why]
                break
            previous.append(" ".join(b["text"] for b in s["beats"] if not b.get("outro") and not b.get("intro")))
            parts.append(s)
        if failed is not None:
            print("     -> a part failed fact-check, skipping topic:", failed)
            skip(art, srcs, "Failed fact-check", failed)
            continue
        info = {"source_title": art["title"],
                "sources": [{"n": k + 1, "name": x["name"], "url": x["url"], "kind": x["kind"]}
                            for k, x in enumerate(srcs)],
                "source_mix": sources.summary(srcs)}
        for s in parts:
            s.update(info)
        return parts, art, skipped
    raise NoTopic(skipped)
