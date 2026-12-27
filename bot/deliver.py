"""Send the finished Short to your phone via a Telegram bot (free)."""
import os

from .http import session


def _chunks(text, size=3900):
    """Telegram messages hold 4096 characters: long texts go in several messages, split at line ends."""
    out, cur = [], ""
    for line in text.split("\n"):
        while len(line) > size:
            out.append(line[:size])
            line = line[size:]
        if len(cur) + len(line) + 1 > size:
            out.append(cur)
            cur = ""
        cur += ("\n" if cur else "") + line
    return out + ([cur] if cur else [])


def telegram_text(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        for part in _chunks(text):
            session.post(f"https://api.telegram.org/bot{token}/sendMessage",
                         data={"chat_id": chat, "text": part, "disable_web_page_preview": "true"},
                         timeout=60)


def telegram(video_path, meta):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        print("  (Telegram not set up — skipping)")
        return False
    api = f"https://api.telegram.org/bot{token}"
    head = (f"🎬 PART {meta['part']} OF {meta['parts_total']}" if meta.get("parts_total", 1) > 1
            else "🎬 NEW SHORT READY FOR REVIEW")
    caption = f"{head}\n\n{meta['title']}"[:1000]
    with open(video_path, "rb") as f:
        r = session.post(f"{api}/sendVideo", data={"chat_id": chat, "caption": caption,
                                                   "supports_streaming": "true"},
                         files={"video": ("short.mp4", f, "video/mp4")}, timeout=300)
    r.raise_for_status()
    # Separate messages so title and description are each one tap to copy.
    for text in (meta["title"], meta["description"]):
        session.post(f"{api}/sendMessage", data={"chat_id": chat, "text": text[:4000]}, timeout=60)
    icon = {"confirmed": "✅", "attributed": "🟡", "disputed": "⚠️"}
    report = ["🔎 FACT CHECK  (✅ 2+ independent sources · 🟡 one source, attributed · ⚠️ disputed, said so)",
              f"📚 {len(meta.get('sources', []))} sources: {meta.get('source_mix', '')}"]
    for c in meta.get("claims", []):
        src = ",".join(map(str, c.get("sources", [])))
        report.append(f"{icon.get(c.get('status'), '❓')} {c['claim']} [{src}]" + (f" — {c['note']}" if c.get("note") else ""))
    if meta.get("fact_check_notes"):
        report.append("\nFixed by the checker:\n- " + "\n- ".join(meta["fact_check_notes"]))
    report.append("\nSources:\n" + "\n".join(f"[{x['n']}] {x['url']}" for x in meta.get("sources", [])))
    session.post(f"{api}/sendMessage", data={"chat_id": chat, "text": "\n".join(report)[:4000],
                                            "disable_web_page_preview": "true"}, timeout=60)
    print("  Sent to Telegram")
    return True


def skipped_report(skipped):
    """Telegram note listing topics that didn't make the cut, and why. For your curiosity only."""
    if not skipped:
        return
    msgs, cur = [], [f"🗂 DIDN'T MAKE THE CUT ({len(skipped)})\n"
                      "Topics this run looked at and rejected. Note: 'sources' means sources the bot "
                      "could read online for free — books, paywalled journals and archives aren't counted."]
    for k, t in enumerate(skipped, 1):
        block = [f"\n{k}) {t['title']}\n{t['url']}", f"❌ {t['reason']}"]
        block += [f"• {d}" for d in t["details"][:8]]
        block.append(f"📚 Checked {t['source_count']}: {t['source_mix']}")
        if t["reason"] == "Failed fact-check":
            block += [f"  [{i}] {x['name'][:60]}" for i, x in enumerate(t.get("sources", []), 1)]
        block = "\n".join(block)
        if sum(len(x) for x in cur) + len(block) > 3800:
            msgs.append("\n".join(cur))
            cur = []
        cur.append(block)
    msgs.append("\n".join(cur))
    for m in msgs:
        telegram_text(m)


def telegram_file(path, caption="", kind="photo"):
    """Send a picture (kind="photo") or a video (kind="video") with a caption."""
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    method = {"photo": "sendPhoto", "video": "sendVideo"}[kind]
    with open(path, "rb") as f:
        r = session.post(f"https://api.telegram.org/bot{token}/{method}",
                         data={"chat_id": chat, "caption": caption[:1000], "supports_streaming": "true"},
                         files={kind: (os.path.basename(path), f)}, timeout=300)
    r.raise_for_status()
    return True
