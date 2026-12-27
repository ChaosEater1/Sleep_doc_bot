"""
Weekly housekeeping (Sunday): delete GitHub Releases older than 30 days (the videos are big) and
send a Telegram summary of the week: videos made, pauses, failures and why.

    python tools/weekly.py
"""
import datetime as dt
import json
import os
import subprocess
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

import main_sleep  # noqa: E402
from bot import deliver, runlog  # noqa: E402

RELEASE_KEEP_DAYS = 30


def delete_old_releases():
    out = subprocess.run(["gh", "release", "list", "--limit", "300", "--json", "tagName,createdAt"],
                         capture_output=True, text=True, check=True).stdout
    cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=RELEASE_KEEP_DAYS)
    gone = 0
    for r in json.loads(out or "[]"):
        if dt.datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")) < cutoff:
            subprocess.run(["gh", "release", "delete", r["tagName"], "--yes", "--cleanup-tag"], check=True)
            gone += 1
    return gone


def summary(extra):
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    runs = [r for r in runlog.read().get("runs", []) if r.get("time", "") >= since and r.get("job") != "weekly"]
    made = [r for r in runs if r["outcome"] == "made"]
    paused = [r for r in runs if r["outcome"] == "paused"]
    failed = [r for r in runs if r["outcome"] == "failed"]
    lines = ["🌙 WEEKLY SUMMARY (sleep channel)", "", f"✅ Videos made: {len(made)}"]
    lines += [f"   • {r['title']} ({r.get('reason', '')})" for r in made]
    if paused:
        lines.append(f"⏸ Paused (resumed later): {len(paused)}×")
        lines += [f"   • {r['time'][:10]}: {r['reason'][:120]}" for r in paused[-5:]]
    if failed:
        lines.append(f"❌ Failed: {len(failed)}×")
        lines += [f"   • {r['time'][:10]}: {r['reason'][:140]}" for r in failed[-6:]]
    lines.append(f"🖼 Pictures used so far (never repeated): {len(main_sleep.read_json(main_sleep.USED_IMAGES, []))}")
    return "\n".join(lines + [""] + extra)


def main():
    extra = []
    try:
        extra.append(f"🔧 Old releases: {delete_old_releases()} deleted (older than {RELEASE_KEEP_DAYS} days)")
    except Exception as e:
        traceback.print_exc()
        extra.append(f"🔧 Old releases: failed ({str(e)[:120]})")
    text = summary(extra)
    print(text)
    deliver.telegram_text(text)
    runlog.log("weekly", "made")


if __name__ == "__main__":
    main_sleep.load_env()
    main()
