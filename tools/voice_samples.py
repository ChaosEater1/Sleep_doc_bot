"""
Record the same test line in many voices so you can pick one by ear.

    python tools/voice_samples.py

On GitHub: Actions -> "Voice samples" -> Run workflow. The clips arrive in Telegram
(and are attached to the run as a download). Then put the one you like in config.py -> KOKORO_VOICE (and KOKORO_SPEED).
"""
import asyncio
import os
import sys

import edge_tts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from bot.http import session  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import config  # noqa: E402
LINE = config.P["voice_line"]

# Gentle Microsoft voices: (voice, speed, pitch, description)
VOICES = [
    ("en-GB-ThomasNeural", "-10%", "-4Hz", "NATURE-DOC STYLE: mature, calm British male"),
    ("en-GB-ThomasNeural", "-14%", "-8Hz", "NATURE-DOC STYLE: mature British male, slower and deeper"),
    ("en-GB-RyanNeural", "-10%", "-6Hz", "NATURE-DOC STYLE: warm British male, a little deeper"),
    ("en-GB-SoniaNeural", "-12%", "-2Hz", "soft British female"),
    ("en-US-AvaMultilingualNeural", "-12%", "-2Hz", "warm US female"),
    ("en-US-AndrewMultilingualNeural", "-12%", "-4Hz", "warm US male"),
    ("en-GB-RyanNeural", "-12%", "-4Hz", "calm British male"),
]


# Soft Kokoro voices for sleep (voice, speed, pitch in semitones, description). The first group is the
# classic nature-documentary style: an older British man, warm and unhurried.
KOKORO_VOICES = [
    ("bm_george", 0.88, -1.0, "NATURE-DOC STYLE: older British storyteller, slightly deeper"),
    ("bm_george", 0.84, -2.0, "NATURE-DOC STYLE: same, slower and deeper"),
    ("bm_fable", 0.88, -1.5, "NATURE-DOC STYLE: softer British male, warm"),
    ("bm_george,bm_fable", 0.86, -1.5, "NATURE-DOC STYLE: BLEND george + fable (warm, breathy)"),
    ("bm_lewis", 0.88, -1.0, "NATURE-DOC STYLE: deeper British male"),
    ("bm_daniel", 0.88, -1.0, "NATURE-DOC STYLE: measured British male"),
    ("af_heart", 0.86, 0, "DEFAULT: warm, gentle US female (Kokoro's best-quality voice)"),
    ("af_nicole", 0.86, 0, "very soft, breathy US female (close to a whisper)"),
    ("af_bella", 0.86, 0, "smooth, warm US female"),
    ("af_heart,af_nicole", 0.86, 0, "BLEND: heart + nicole (warm and hushed)"),
    ("bf_emma", 0.86, 0, "gentle British female"),
    ("bf_isabella", 0.86, 0, "soft British female"),
    ("am_michael", 0.86, 0, "warm, steady US male"),
    ("bm_george", 0.86, 0, "classic British male storyteller"),
    ("bm_fable", 0.86, 0, "soft British male storyteller"),
    ("am_michael,bm_george", 0.86, 0, "BLEND: michael + george (deep, calm)"),
]


async def record(voice, rate, pitch, path):
    comm = edge_tts.Communicate(LINE, voice=voice, rate=rate, pitch=pitch)
    await comm.save(path)


def send_audio(path, caption, title):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        with open(path, "rb") as f:
            session.post(f"https://api.telegram.org/bot{token}/sendAudio",
                         data={"chat_id": chat, "caption": caption, "title": title},
                         files={"audio": (os.path.basename(path), f, "audio/mpeg")}, timeout=120)


def say(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if token and chat:
        session.post(f"https://api.telegram.org/bot{token}/sendMessage", data={"chat_id": chat, "text": text}, timeout=60)


def main():
    which = (sys.argv[1] if len(sys.argv) > 1 else "all").lower()
    out = os.path.join(ROOT, "out", "voice_samples")
    os.makedirs(out, exist_ok=True)
    n = 0
    if which in ("all", "kokoro"):
        try:
            from bot import voice  # noqa: E402
            say("🎙 KOKORO VOICE SAMPLES — same line in each voice. To use one, set in config.py:\n"
                "TTS_PROVIDER = \"kokoro\" and KOKORO_VOICE / KOKORO_SPEED as shown.")
            for v, speed, pitch, desc in KOKORO_VOICES:
                n += 1
                path = os.path.join(out, f"K{n:02d}_{v.replace(',', '+')}.mp3")
                try:
                    voice._kokoro_tts(LINE, path, voice=v, speed=speed, pitch=pitch)
                except Exception as e:
                    print(f"  ! Kokoro {v} failed: {e}")
                    continue
                cap = (f"K{n}. {desc}\nTTS_PROVIDER = \"kokoro\"\nKOKORO_VOICE = \"{v}\"\nKOKORO_SPEED = {speed}"
                       f"\nKOKORO_PITCH = {pitch}")
                print(cap.replace("\n", "  |  "))
                send_audio(path, cap, f"K{n}. {v}")
        except ImportError as e:
            print("Kokoro isn't installed here, skipping its samples:", e)
    if which in ("all", "edge"):
        say("🎙 MICROSOFT VOICE SAMPLES — same line. To use one, set TTS_PROVIDER = \"edge\" and copy its 3 lines.")
        for i, (v, rate, pitch, desc) in enumerate(VOICES, 1):
            path = os.path.join(out, f"M{i:02d}_{v}.mp3")
            try:
                asyncio.run(record(v, rate, pitch, path))
            except Exception as e:
                print(f"  ! {v} failed: {e}")
                continue
            cap = f"M{i}. {desc}\nTTS_PROVIDER = \"edge\"\nVOICE = \"{v}\"\nVOICE_RATE = \"{rate}\"\nVOICE_PITCH = \"{pitch}\""
            print(cap.replace("\n", "  |  "))
            send_audio(path, cap, f"M{i}. {v}")


if __name__ == "__main__":
    main()
