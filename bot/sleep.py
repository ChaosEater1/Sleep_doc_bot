"""
Write one long, calm documentary for sleep: either one STOP of a series (e.g. "The Long Way Out, Part 3:
Mars") or a stand-alone theme, made of 8-12 segments, each built from its own Wikipedia article and the
sources it cites, written in a slow, gentle style and fact-checked with the same rules as Historia Obscured.

RESUMABLE: `state` is a dict saved after every finished step (plan, each segment's sources, each
segment's writing). If the AI (or Wikipedia) can't answer or time runs out, llm.AIUnavailable is raised
with all work so far saved; the next run carries on from there. A topic is only ever rejected for its own
reasons (not enough sources, or it can't be told honestly), never because a service didn't answer.
"""
import json
import re

import requests

import config
from . import llm, script, sources, wiki


class NoTheme(Exception):
    def __init__(self, skipped):
        super().__init__("no theme passed the rules")
        self.skipped = skipped


class StopFailed(Exception):
    """A series stop can't be made honestly (not enough well-sourced segments). The series moves on."""
    def __init__(self, skipped):
        super().__init__("this stop can't be made")
        self.skipped = skipped


# Calm titles: curious, never clickbait.
CLICKBAIT = re.compile(r"break (your|the) brain|terrif|shock|insane|horrif|scar(y|iest|e you)|mind[- ]?blow|"
                       r"won'?t believe|nobody (knows|talks)|they don'?t want|secret|disturbing|creepy|"
                       r"unbelievable|crazy|destroy|doom|apocalyp|end of the world|!|\?\?|\.\.\.|…", re.I)
ACRONYMS = {"NASA", "ESA", "ESO", "JWST", "ISS", "LRO", "TESS", "ALMA", "SETI", "MESSENGER"}


def calm_title(title, fallback):
    t = re.sub(r"\s+", " ", (title or "").strip().strip('"'))
    loud = [w for w in re.findall(r"[A-Za-z]{4,}", t) if w.isupper() and w not in ACRONYMS]
    if not t or CLICKBAIT.search(t) or loud or len(t) > 70:
        return fallback
    return t


def _norm(t):
    return re.sub(r"[^a-z0-9]", "", str(t).lower())


def total_words():
    return config.TARGET_MINUTES * config.WORDS_PER_MINUTE


def progress_text(state):
    th = (state or {}).get("theme")
    if not th:
        return f"still choosing a theme ({len((state or {}).get('tried', []))} tried so far)"
    segs = state.get("segments", [])
    done = sum(1 for s in segs if s.get("status") == "done")
    active = sum(1 for s in segs if s.get("status") in ("done", "pending"))
    return f"\"{th['title']}\": {done} of {active} segments written and fact-checked"


# ---------------------------------------------------------------- theme
def _choose_theme(used_themes, tried):
    taken = ", ".join((used_themes + tried)[-200:]) or "none yet"
    for round_ in range(3):
        ideas = llm.ask_json(f"""
You plan videos for "{config.CHANNEL_NAME}", a YouTube channel of {config.NICHE}.
Each video is a {config.TARGET_MINUTES // 60}-hour calm compilation on ONE theme, made of segments.

Suggest 4 themes. A good theme is {config.P["theme_guide"]}
Themes already used (do NOT repeat): {taken}

For each theme give {config.SEGMENTS_MAX + 4} segments. Each segment MUST be the exact title of an
existing, well-referenced English Wikipedia article that covers one part of the theme
(e.g. for {config.P["example"]}).

Also give, per theme:
{SHARED_FIELDS}
- "intro": 60-90 words of welcome spoken at the start: calm, invites the listener to settle in, says
  what tonight's journey covers. No facts beyond what the segments will cover.
- "outro": 40-60 words of gentle goodbye, wishing restful sleep. No facts.

Return JSON: {{"themes": [{{"theme": "...", "title": "...", "thumbnail_text": "...", "description": "...",
"tags": ["..."], "intro": "...", "outro": "...", "segments": [{{"wikipedia_title": "...", "angle": "..."}}]}}]}}
""", temperature=1.0 + 0.1 * round_)
        llm.need(ideas, "themes")
        for th in ideas.get("themes", []):
            name = (th.get("theme") or th.get("title") or "").strip()
            if not name or _norm(name) in {_norm(t) for t in used_themes + tried}:
                continue
            tried.append(name)
            segs, seen = [], set()
            for s in th.get("segments", []):
                art = wiki.article((s.get("wikipedia_title") or "").strip())
                if not art or _norm(art["title"]) in seen or len(art["text"]) < 3000:
                    continue
                seen.add(_norm(art["title"]))
                segs.append({"wiki": art["title"], "url": art["url"], "angle": s.get("angle", ""),
                             "status": "spare"})
            print(f"     theme '{name}': {len(segs)} usable segment articles")
            if len(segs) >= config.SEGMENTS_MIN:
                for s in segs[: config.SEGMENTS_MAX]:
                    s["status"] = "pending"
                th["theme"] = name
                th["title"] = calm_title(th.get("title"), name)
                return th, segs
    return None, None


SHARED_FIELDS = """- "title": the episode's title, max 55 characters: calm, plain and curious, like a good nature
  documentary. NEVER clickbait: no "will break your brain", "terrifying", "shocking", "secret", no
  exclamation marks, no ALL CAPS, no emojis.
- "thumbnail_text": 2-5 calm words for the thumbnail
- "description": 2 calm, inviting sentences for the YouTube description
- "tags": 10 search tags"""


def _plan_stop(ser, tried):
    """Plan one series episode. ser: {"name", "about", "part", "stop": {"name", "articles"}, "prev", "next"}."""
    stop = ser["stop"]
    prev = (f'The previous episode ended at "{ser["prev"]}". The welcome should gently pick up from there '
            f'("last time we drifted past ..., tonight we travel on to ...").' if ser.get("prev")
            else "This is the very first episode of the series: the welcome introduces the journey ahead.")
    nxt = (f'The next episode goes on to "{ser["next"]}": the goodbye may mention it softly, in one phrase.'
           if ser.get("next") else "This is the last episode of the series: the goodbye gently closes the whole journey.")
    for round_ in range(3):
        plan = llm.ask_json(f"""
You plan one episode of "{config.CHANNEL_NAME}", a YouTube channel of {config.NICHE}.
SERIES: "{ser['name']}": {ser['about']}.
THIS EPISODE: Part {ser['part']}, the stop "{stop['name']}". A {config.TARGET_MINUTES // 60}-hour calm documentary made of segments.
{prev}
{nxt}

Give {config.SEGMENTS_MAX + 4} segments, in a gentle order. Each segment MUST be the exact title of an existing,
well-referenced English Wikipedia article about one part of this stop. Start from these articles and add others:
{json.dumps(stop.get('articles', []), ensure_ascii=False)}

Also give:
{SHARED_FIELDS}
- "intro": 60-90 words of welcome spoken at the start: calm, invites the listener to settle in, says it is part
  {ser['part']} of {ser['name']}, and what tonight's stop covers. No facts beyond what the segments will cover.
- "outro": 40-60 words of gentle goodbye, wishing restful sleep. No facts.

Return JSON: {{"title": "...", "thumbnail_text": "...", "description": "...", "tags": ["..."], "intro": "...",
"outro": "...", "segments": [{{"wikipedia_title": "...", "angle": "..."}}]}}
""", temperature=0.8 + 0.1 * round_)
        llm.need(plan, "segments")
        segs, seen = [], set()
        for s in plan.get("segments", []) + [{"wikipedia_title": a, "angle": ""} for a in stop.get("articles", [])]:
            art = wiki.article((s.get("wikipedia_title") or "").strip())
            if not art or _norm(art["title"]) in seen or len(art["text"]) < 3000:
                continue
            seen.add(_norm(art["title"]))
            segs.append({"wiki": art["title"], "url": art["url"], "angle": s.get("angle", ""), "status": "spare"})
        print(f"     stop '{stop['name']}': {len(segs)} usable segment articles")
        tried.append(f"{ser['name']}: {stop['name']} (round {round_ + 1})")
        if len(segs) >= config.SEGMENTS_MIN:
            for s in segs[: config.SEGMENTS_MAX]:
                s["status"] = "pending"
            plan["theme"] = f"{ser['name']}: {stop['name']}"
            plan["title"] = calm_title(plan.get("title"), stop["name"])
            plan["intro"] = plan.get("intro") or f"Welcome to part {ser['part']} of {ser['name']}. Tonight: {stop['name']}."
            plan["outro"] = plan.get("outro") or "And so we rest here for tonight. Sleep well."
            return plan, segs
    return None, None


# ---------------------------------------------------------------- one segment
STYLE = """
STYLE (this video is for falling asleep):
- Gentle, slow, warm and unhurried. Soft sensory detail (light, sounds, smells, textures) drawn from
  what the sources describe. Occasionally invite the listener in ("imagine...", "you might...").
- Long flowing sentences, no exclamation marks, no questions to the viewer, no cliffhangers or
  suspense, no "like and subscribe". Never sensational.
- Hardships are described calmly and briefly. No graphic violence, gore or frightening detail.
- Write paragraphs of 60-130 words ("beats"), each one complete and calm.
"""


def _write_segment(theme, seg, words, previous):
    srcs_text = seg["src_text"]
    draft = llm.ask_json(f"""
You write one segment of a calm, slow documentary for falling asleep ({config.TAGLINE.lower()}).
VIDEO THEME: {theme['theme']}
THIS SEGMENT: {seg['wiki']} (angle: {seg.get('angle') or 'its place in the theme'})
Length: about {words} words, in paragraphs.
{"The previous segment ended with: " + previous if previous else "This is the first segment after the welcome."}
Begin with a gentle transition into this segment's subject.
{STYLE}
{script.FACT_RULES}
Use ONLY facts the SOURCES support.

{srcs_text}

Return JSON: {{"title": "short segment title, max 40 characters",
"beats": [{{"text": "one paragraph"}}],
"image_queries": ["6 short Wikimedia Commons search phrases for {config.P['image_hint']} that fit this segment"],
"generic_images": ["3-4 ordinary KINDS of thing this segment shows, 1-3 words each, for when no picture of the actual object exists (e.g. 'spiral galaxy', 'red dwarf star', 'radio telescope', 'lunar crater'). Never a named object"],
"generic_era": null,  (or [from, to] years, ONLY when the segment is about history, e.g. [1780, 1830] for William Herschel's telescopes)
"claims": [{{"claim": "...", "sources": [1, 3], "status": "confirmed|attributed|disputed", "note": "..."}}]}}
""", temperature=0.7)
    llm.need(draft, "beats")
    current, fixes, why = {"beats": draft["beats"], "claims": draft.get("claims", [])}, [], ["no reason given"]
    for round_ in range(1 + config.RECHECKS):
        again = ("This segment was ALREADY corrected once by a fact-checker. Verify the corrected version "
                 "with fresh eyes.\n" if round_ else "")
        check = llm.ask_json(f"""
You are a strict, independent fact-checker for a calm documentary channel ({config.TAGLINE.lower()}). Check this SEGMENT against
the numbered SOURCES, claim by claim. Do not trust the writer's claims list: verify it yourself.
{again}{script.FACT_RULES}
FIX every problem yourself: reword overstated claims, attribute single-source details ("according to
one account"), state disagreements between sources gently, and cut anything unsupported. Keep the calm,
slow style and the paragraph structure; keep good paragraphs exactly; similar length overall.

Then judge YOUR FIXED VERSION, not the original:
- "pass" if your fixed segment follows every rule. Problems you fixed are NOT reasons to fail.
- "fail" only if it cannot be told honestly even after fixing. Then fill "fail_reasons".

SEGMENT ("{seg['wiki']}"):
{json.dumps(current, ensure_ascii=False)}

{srcs_text}

Return JSON: {{"verdict": "pass", "fail_reasons": [], "fixes_made": ["..."], "beats": [{{"text": "..."}}],
"claims": [{{"claim": "...", "sources": [1, 3], "status": "confirmed|attributed|disputed", "note": "..."}}]}}
""", temperature=0.1)
        llm.need(check, "verdict")
        fixes += check.get("fixes_made") or []
        if check.get("verdict") == "pass" and check.get("beats"):
            beats = [{"text": b["text"].strip()} for b in check["beats"] if b.get("text", "").strip()]
            return {"title": (draft.get("title") or seg["wiki"])[:60], "beats": beats,
                    "image_queries": draft.get("image_queries") or [seg["wiki"]],
                    "generic_images": draft.get("generic_images") or [],
                    "generic_era": draft.get("generic_era"),
                    "claims": check.get("claims") or current["claims"], "fixes": fixes}, None
        why = check.get("fail_reasons") or check.get("fixes_made") or why
        if not check.get("beats"):
            break
        current = {"beats": check["beats"], "claims": check.get("claims", [])}
    return None, why


# ---------------------------------------------------------------- the whole video
def make(used_themes, state, save, ai="gemini"):
    """Returns the finished video plan (theme + written segments).
    Raises NoTheme / StopFailed (the topic's own fault) or llm.AIUnavailable (pause and resume later)."""
    try:
        return _make(used_themes, state, save, ai)
    except requests.exceptions.RequestException as e:  # Wikipedia or another site didn't answer: not the topic's fault
        save(state)
        raise llm.AIUnavailable(f"a website didn't respond ({str(e)[:120] or type(e).__name__}); trying again next run") from e


def _make(used_themes, state, save, ai):
    llm.PREFER = "gemini_only" if ai == "gemini" else "claude"
    st = state
    st.setdefault("tried", [])
    st.setdefault("skipped", [])

    while True:
        ser = st.get("series")
        if not st.get("theme"):
            if ser:
                th, segs = _plan_stop(ser, st["tried"])
                if not th:
                    raise StopFailed(st["skipped"] + [{"title": f"{ser['name']}: {ser['stop']['name']}",
                                                       "reason": "Not enough well-referenced Wikipedia articles",
                                                       "details": [], "url": "", "source_count": 0,
                                                       "source_mix": "", "sources": []}])
            else:
                if len(st["tried"]) >= config.MAX_THEME_ATTEMPTS * 4:
                    raise NoTheme(st["skipped"])
                th, segs = _choose_theme(used_themes, st["tried"])
                if not th:
                    raise NoTheme(st["skipped"])
            st["theme"], st["segments"] = th, segs
            save(st)
            print(f"     theme: {th['theme']} — {th.get('title')}")
        th, segs = st["theme"], st["segments"]
        words = int(total_words() / max(1, sum(1 for s in segs if s["status"] in ("pending", "done"))))

        for i, seg in enumerate(segs):
            if seg["status"] != "pending":
                continue
            if "src_text" not in seg:
                art = wiki.article(seg["wiki"])
                srcs = sources.gather(art) if art else []
                if art and len(srcs) <= 1:  # not one cited page could be read: a network problem, not the topic
                    save(st)
                    raise llm.AIUnavailable(f"couldn't reach any of the sources cited by '{seg['wiki']}' "
                                            "(network problem?)")
                if not sources.enough(srcs, config.SEGMENT_MIN_SOURCES, config.SEGMENT_MIN_INDEPENDENT):
                    print(f"       - {seg['wiki']}: only {sources.counted(srcs)} sources, "
                          f"{sources.independent_count(srcs)} not Wikipedia; segment dropped")
                    seg["status"] = "dropped"
                    seg["why"] = (f"only {sources.counted(srcs)} sources (all Wikipedias counted as one), "
                                 f"{sources.independent_count(srcs)} not Wikipedia")
                    _activate_spare(segs)
                    save(st)
                    continue
                seg["src_text"] = sources.as_prompt(srcs, budget=60000)
                seg["sources"] = [{"n": k + 1, "name": x["name"], "url": x["url"], "kind": x["kind"]}
                                  for k, x in enumerate(srcs)]
                seg["source_mix"] = sources.summary(srcs)
                save(st)
            prev = next((" ".join(b["text"] for b in s["result"]["beats"])[-500:]
                         for s in reversed(segs[:i]) if s["status"] == "done"), "")
            res, why = _write_segment(th, seg, words, prev)
            if not res:
                res, why = _write_segment(th, seg, words, prev)
            if not res:
                print(f"       - {seg['wiki']}: failed fact-check, segment dropped")
                seg["status"] = "dropped"
                seg["why"] = "; ".join(why)[:400]
                _activate_spare(segs)
            else:
                seg["status"] = "done"
                seg["result"] = res
                seg.pop("src_text", None)  # no longer needed: keeps the saved progress small
                print(f"       segment {i + 1}: {res['title']} ({sum(len(b['text'].split()) for b in res['beats'])} words)")
            save(st)

        done = [s for s in segs if s["status"] == "done"]
        if any(s["status"] == "pending" for s in segs):
            continue
        if len(done) >= config.SEGMENTS_MIN:
            return {"theme": th, "segments": done}
        # Not enough segments survived: this theme is rejected (it can be retried in 6 months).
        st["skipped"].append({"title": th["theme"], "url": "", "reason": "Not enough well-sourced segments",
                              "details": [f"{s['wiki']}: {s.get('why', '')}" for s in segs if s['status'] == 'dropped'],
                              "source_count": 0, "source_mix": "", "sources": []})
        st["theme"], st["segments"] = None, []
        save(st)
        if ser:
            raise StopFailed(st["skipped"])


def _activate_spare(segs):
    for s in segs:
        if s["status"] == "spare":
            s["status"] = "pending"
            return
